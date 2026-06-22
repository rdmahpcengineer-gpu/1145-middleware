"""LK-2 — SFU room lifecycle: exactly one room per call, per tenant. No shared rooms.

Forked from sample-voice-agent-on-aws LiveKit room management.
"""

from alchemist_middleware.rooms.room import Room, RoomManager, room_name_for

__all__ = ["Room", "RoomManager", "room_name_for"]
