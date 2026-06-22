"""SE-2 webhook edge — map verified Telnyx call-event webhooks onto SE-1 ``CallEvent`` and drive
the call (answer -> bridge -> seam).

Signature verification happens at the HTTP layer (``app.py`` via ``TelnyxWebhookVerifier``) BEFORE
anything here runs; this module assumes an authentic payload. It then:
  1. resolves the inbound DID to a tenant (reject if unknown — tenant-scoped always),
  2. translates the Telnyx event into a typed SE-1 ``CallEvent`` (imported, never hand-declared),
  3. hands the event to the seam so the backend can produce the AppSync live-feed updates.

We map Telnyx event names -> ``se1.CallEventType``. Anything unmapped is ignored (logged), not guessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Boundary shapes come from the contracts package — never hand-declared (constitution).
from alchemist_contracts import se1

from alchemist_middleware.logging import get_logger
from alchemist_middleware.telephony.tenant_map import TenantMap, UnknownNumberError

_log = get_logger("telephony.webhooks")

# Telnyx Call Control event_type -> SE-1 CallEventType.
_EVENT_MAP: dict[str, "se1.CallEventType.ValueType"] = {
    "call.initiated": se1.CALL_EVENT_TYPE_STARTED,
    "call.answered": se1.CALL_EVENT_TYPE_ANSWERED,
    "call.hangup": se1.CALL_EVENT_TYPE_ENDED,
    "call.dtmf.received": se1.CALL_EVENT_TYPE_DTMF,
    # Barge-in / escalation / handoff originate inside the pipeline + seam, not Telnyx webhooks.
}


@dataclass
class ParsedWebhook:
    """The slice of a Telnyx webhook the edge acts on."""

    event_type: str
    call_control_id: str
    from_number: str | None
    to_number: str | None
    dtmf: str | None
    hangup_cause: str | None
    raw: dict[str, Any]

    @classmethod
    def from_telnyx(cls, body: dict[str, Any]) -> "ParsedWebhook":
        data = (body or {}).get("data", {})
        payload = data.get("payload", {})
        return cls(
            event_type=data.get("event_type", ""),
            call_control_id=payload.get("call_control_id", ""),
            from_number=payload.get("from"),
            to_number=payload.get("to"),
            dtmf=payload.get("digit") or payload.get("digits"),
            hangup_cause=payload.get("hangup_cause"),
            raw=body,
        )


class WebhookEventMapper:
    """Pure translation Telnyx webhook -> ``se1.CallEvent``. Tenant resolution lives here so an
    un-mappable DID short-circuits before any media is created."""

    def __init__(self, tenant_map: TenantMap) -> None:
        self._tenants = tenant_map

    def to_call_event(self, wh: ParsedWebhook) -> se1.CallEvent | None:
        ev_type = _EVENT_MAP.get(wh.event_type)
        if ev_type is None:
            _log.info("ignoring unmapped Telnyx event", extra={"stage": wh.event_type})
            return None

        # The DID (to_number) determines the tenant. On STARTED we must have it.
        tenant_id = ""
        if wh.to_number:
            try:
                tenant_id = self._tenants.tenant_for(wh.to_number)
            except UnknownNumberError:
                _log.error("inbound DID not mapped to a tenant; rejecting", extra={"stage": wh.to_number})
                raise

        # call_id correlates the seam session; we key it on the Telnyx call_control_id.
        event = se1.CallEvent(
            tenant_id=tenant_id,
            call_id=wh.call_control_id,
            type=ev_type,
        )
        if wh.from_number:
            event.from_number = wh.from_number
        if wh.to_number:
            event.to_number = wh.to_number
        if ev_type == se1.CALL_EVENT_TYPE_DTMF and wh.dtmf:
            event.dtmf = wh.dtmf
        if ev_type == se1.CALL_EVENT_TYPE_ENDED and wh.hangup_cause:
            event.hangup_cause = wh.hangup_cause
        event.metadata["call_control_id"] = wh.call_control_id
        return event
