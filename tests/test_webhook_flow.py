"""SE-2 -> orchestrator: a verified webhook drives tenant resolution, room open, and the SE-1
STARTED event up the seam. Uses a fake session so no network/grpc is needed."""

from __future__ import annotations

from alchemist_contracts import se1

from alchemist_middleware.config import LatencyBudget, Settings
from alchemist_middleware.latency.budget import BudgetTracker
from alchemist_middleware.orchestrator import CallOrchestrator
from alchemist_middleware.rooms.room import RoomManager
from alchemist_middleware.telephony.tenant_map import TenantBinding, TenantMap
from alchemist_middleware.telephony.webhooks import ParsedWebhook


class FakeSession:
    def __init__(self, tenant_id: str, call_id: str) -> None:
        self.tenant_id = tenant_id
        self.call_id = call_id
        self.events: list[se1.CallEvent] = []
        self.opened = False
        self.closed = False

    async def open(self):
        self.opened = True

    async def send_event(self, event):
        self.events.append(event)
        return se1.CallEventAck(call_id=self.call_id, accepted=True)

    async def close(self):
        self.closed = True


def _orchestrator(sessions: dict):
    tm = TenantMap([TenantBinding(tenant_id="acme", did="+15551230000")])

    def factory(tenant_id, call_id):
        s = FakeSession(tenant_id, call_id)
        sessions[call_id] = s
        return s

    return CallOrchestrator(
        settings=Settings(),
        tenant_map=tm,
        rooms=RoomManager(),
        budget=BudgetTracker(LatencyBudget()),
        session_factory=factory,
    )


def _wh(event_type: str, *, to="+15551230000", ccid="ctl-1") -> ParsedWebhook:
    return ParsedWebhook.from_telnyx(
        {"data": {"event_type": event_type, "payload": {
            "call_control_id": ccid, "from": "+15557654321", "to": to}}}
    )


async def test_started_opens_room_and_emits_started():
    sessions: dict = {}
    orch = _orchestrator(sessions)
    event = await orch.handle_webhook(_wh("call.initiated"))
    assert event is not None and event.type == se1.CALL_EVENT_TYPE_STARTED
    assert event.tenant_id == "acme"
    sess = sessions["ctl-1"]
    assert sess.opened
    assert sess.events[0].type == se1.CALL_EVENT_TYPE_STARTED


async def test_ended_closes_session():
    sessions: dict = {}
    orch = _orchestrator(sessions)
    await orch.handle_webhook(_wh("call.initiated"))
    await orch.handle_webhook(_wh("call.hangup"))
    sess = sessions["ctl-1"]
    assert sess.closed
    assert sess.events[-1].type == se1.CALL_EVENT_TYPE_ENDED


async def test_route_to_human_emits_escalation():
    sessions: dict = {}
    orch = _orchestrator(sessions)
    await orch.handle_webhook(_wh("call.initiated"))
    await orch.route_to_human("ctl-1", reason="e2e_over_budget")
    sess = sessions["ctl-1"]
    assert sess.events[-1].type == se1.CALL_EVENT_TYPE_ESCALATION
    assert sess.events[-1].metadata["reason"] == "e2e_over_budget"
