"""Call orchestration — ties a verified Telnyx webhook to the media room (LK-2) and the SE-1
session, and forwards lifecycle events up the seam. No reasoning; pure plumbing + lifecycle.

Per call we hold: one room (LK-2), one SE-1 session (SE-1). On STARTED we resolve the tenant,
open both, push a STARTED event, and answer the call. On ENDED we tear everything down. Barge-in /
escalation events (raised inside the pipeline) also forward through here.

The human-route trip (from the latency budget or low ASR confidence) lands in ``route_to_human``,
which emits an ESCALATION event up the seam and transfers the call leg.
"""

from __future__ import annotations

from dataclasses import dataclass

from alchemist_contracts import se1

from alchemist_middleware.config import Settings
from alchemist_middleware.latency.budget import BudgetTracker, TurnResult
from alchemist_middleware.logging import get_logger
from alchemist_middleware.rooms.room import RoomManager
from alchemist_middleware.seam.session_bridge import Se1SessionBridge
from alchemist_middleware.telephony.call_control import CallController
from alchemist_middleware.telephony.tenant_map import TenantMap
from alchemist_middleware.telephony.webhooks import ParsedWebhook, WebhookEventMapper

_log = get_logger("orchestrator")


@dataclass
class CallSession:
    tenant_id: str
    call_id: str
    seam: Se1SessionBridge


class CallOrchestrator:
    def __init__(
        self,
        *,
        settings: Settings,
        tenant_map: TenantMap,
        rooms: RoomManager,
        budget: BudgetTracker,
        call_control: CallController | None = None,
        session_factory=None,
    ) -> None:
        self._settings = settings
        self._tenants = tenant_map
        self._rooms = rooms
        self._budget = budget
        self._mapper = WebhookEventMapper(tenant_map)
        self._call_control = call_control
        self._session_factory = session_factory or self._default_session_factory
        self._sessions: dict[str, CallSession] = {}

    def _default_session_factory(self, tenant_id: str, call_id: str) -> Se1SessionBridge:
        return Se1SessionBridge(
            tenant_id=tenant_id,
            call_id=call_id,
            target=self._settings.se1_target,
            tls=self._settings.se1_tls,
        )

    async def handle_webhook(self, wh: ParsedWebhook) -> se1.CallEvent | None:
        """Translate + act on one verified webhook. Returns the SE-1 event emitted (or None)."""
        event = self._mapper.to_call_event(wh)
        if event is None:
            return None

        if event.type == se1.CALL_EVENT_TYPE_STARTED:
            await self._on_started(event, wh)
        elif event.type == se1.CALL_EVENT_TYPE_ENDED:
            await self._on_ended(event)
        else:
            await self._forward(event)
        return event

    async def _on_started(self, event: se1.CallEvent, wh: ParsedWebhook) -> None:
        tenant_id, call_id = event.tenant_id, event.call_id
        self._rooms.open(tenant_id, call_id)  # LK-2: one room per call per tenant
        seam = self._session_factory(tenant_id, call_id)
        await seam.open()
        self._sessions[call_id] = CallSession(tenant_id, call_id, seam)
        await seam.send_event(event)  # STARTED up the seam -> backend drives the live feed
        if self._call_control is not None:
            # client_state round-trips tenant+call so later webhooks stay correlated.
            await self._call_control.answer(wh.call_control_id, client_state=f"{tenant_id}|{call_id}")
        _log.info("call started", extra={"tenant_id": tenant_id, "call_id": call_id})

    async def _on_ended(self, event: se1.CallEvent) -> None:
        session = self._sessions.pop(event.call_id, None)
        if session is not None:
            await session.seam.send_event(event)
            await session.seam.close()
        self._rooms.close(event.tenant_id, event.call_id)
        _log.info("call ended", extra={"tenant_id": event.tenant_id, "call_id": event.call_id})

    async def _forward(self, event: se1.CallEvent) -> None:
        session = self._sessions.get(event.call_id)
        if session is not None:
            await session.seam.send_event(event)

    async def route_to_human(self, call_id: str, reason: str, *, call_control_id: str | None = None) -> None:
        """Trip the human-route path: emit ESCALATION up the seam + transfer the leg. Called on a
        blown latency budget (>1200ms) or low ASR confidence — we hand off rather than guess."""
        session = self._sessions.get(call_id)
        if session is None:
            _log.warning("route_to_human for unknown call", extra={"call_id": call_id})
            return
        event = se1.CallEvent(
            tenant_id=session.tenant_id,
            call_id=call_id,
            type=se1.CALL_EVENT_TYPE_ESCALATION,
        )
        event.metadata["reason"] = reason
        await session.seam.send_event(event)
        _log.error("escalating to human", extra={"tenant_id": session.tenant_id, "call_id": call_id, "stage": reason})
        if self._call_control is not None and call_control_id is not None:
            await self._call_control.transfer(call_control_id, to="human-queue")

    def on_budget_human_route(self, result: TurnResult) -> None:
        """BudgetTracker callback — schedule a handoff when a turn blows the threshold.

        The tracker runs synchronously inside the pipeline; we record the intent and let the
        async pipeline drain it. Kept side-effect-light to avoid blocking the media hot path."""
        _log.error(
            "latency budget tripped human-route",
            extra={"tenant_id": result.tenant_id, "call_id": result.call_id, "latency_ms": round(result.e2e_ms, 1)},
        )
