"""TX-4 — SIP -> WebRTC bridge into the LiveKit media room (LK-2).

Telnyx delivers the PSTN leg over SIP; LiveKit's SIP service dials that leg into exactly one
per-tenant room. This module computes the bridge parameters (room name, SIP trunk, participant
identity) and asks LiveKit to ingest the call. It moves media only — no reasoning.

Provisioning of the inbound SIP trunk + LiveKit SIP dispatch rule is done via the Telnyx MCP and
the LiveKit server API; here we only describe a single call's bridge.
"""

from __future__ import annotations

from dataclasses import dataclass

from alchemist_middleware.rooms.room import room_name_for


@dataclass
class SipBridgeRequest:
    tenant_id: str
    call_id: str
    call_control_id: str   # Telnyx call leg id
    from_number: str
    to_number: str

    @property
    def room(self) -> str:
        # One room per call per tenant (LK-2). Name is fully tenant-scoped.
        return room_name_for(self.tenant_id, self.call_id)

    @property
    def participant_identity(self) -> str:
        # The PSTN caller's identity inside the room.
        return f"pstn:{self.from_number}"


class SipBridge:
    """Bridges a Telnyx SIP leg into a LiveKit room.

    The concrete LiveKit binding lives in :mod:`alchemist_middleware.rooms.room`; this keeps the
    Telnyx-side concern (which leg, which trunk) separate from media-room lifecycle.
    """

    def __init__(self, livekit_sip_uri: str | None = None) -> None:
        self._sip_uri = livekit_sip_uri

    def plan(self, req: SipBridgeRequest) -> dict:
        """Return the bridge plan (what we'd hand LiveKit SIP ingress). Pure + testable."""
        return {
            "room": req.room,
            "participant_identity": req.participant_identity,
            "sip_call_to": self._sip_uri,
            "metadata": {
                "tenant_id": req.tenant_id,
                "call_id": req.call_id,
                "call_control_id": req.call_control_id,
                "from": req.from_number,
                "to": req.to_number,
            },
        }
