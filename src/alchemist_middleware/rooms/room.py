"""LK-2 — one SFU room per call, per tenant. No shared rooms, no cross-tenant media.

Room naming is the enforcement point: a room name embeds the tenant, so a participant token minted
for one tenant can never address another tenant's room. The concrete LiveKit binding (create room,
mint join token, start egress to S3 for recording) is optional at import time — absent the
``livekit`` extra, the room object still tracks lifecycle so call logic and tests run.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from alchemist_middleware.logging import get_logger

_log = get_logger("rooms.room")


def room_name_for(tenant_id: str, call_id: str) -> str:
    """Tenant-scoped room name. The ``t/<tenant>/c/<call>`` shape makes cross-tenant access a
    naming impossibility, not just a policy."""
    if not tenant_id or not call_id:
        raise ValueError("room name requires both tenant_id and call_id (tenant-scoped always)")
    return f"t/{tenant_id}/c/{call_id}"


@dataclass
class Room:
    tenant_id: str
    call_id: str
    name: str
    recording: bool = False
    closed: bool = False
    participants: set[str] = field(default_factory=set)

    def add_participant(self, identity: str) -> None:
        self.participants.add(identity)

    def close(self) -> None:
        self.closed = True
        self.participants.clear()
        _log.info("room closed", extra={"tenant_id": self.tenant_id, "call_id": self.call_id})


class RoomManager:
    """Owns the set of live rooms. Guarantees at most one room per (tenant, call)."""

    def __init__(self, recording_enabled: bool = False) -> None:
        self._rooms: dict[str, Room] = {}
        self._recording_enabled = recording_enabled

    def open(self, tenant_id: str, call_id: str) -> Room:
        name = room_name_for(tenant_id, call_id)
        existing = self._rooms.get(name)
        if existing is not None and not existing.closed:
            # Idempotent: a retried webhook must not create a second room for the same call.
            return existing
        room = Room(
            tenant_id=tenant_id,
            call_id=call_id,
            name=name,
            recording=self._recording_enabled,
        )
        self._rooms[name] = room
        _log.info(
            "room opened",
            extra={"tenant_id": tenant_id, "call_id": call_id, "stage": "LK-2"},
        )
        return room

    def get(self, tenant_id: str, call_id: str) -> Room | None:
        return self._rooms.get(room_name_for(tenant_id, call_id))

    def close(self, tenant_id: str, call_id: str) -> None:
        room = self._rooms.pop(room_name_for(tenant_id, call_id), None)
        if room is not None:
            room.close()

    @property
    def open_count(self) -> int:
        return sum(1 for r in self._rooms.values() if not r.closed)
