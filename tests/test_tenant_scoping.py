"""Tenant scoping — DID->tenant resolution + tenant-scoped room naming (LK-2)."""

from __future__ import annotations

import pytest

from alchemist_middleware.rooms.room import RoomManager, room_name_for
from alchemist_middleware.telephony.tenant_map import (
    TenantBinding,
    TenantMap,
    UnknownNumberError,
)


def test_resolve_known_did():
    tm = TenantMap([TenantBinding(tenant_id="acme", did="+15551230000")])
    assert tm.tenant_for("+15551230000") == "acme"
    # Whitespace tolerated (Telnyx may surface spaced numbers).
    assert tm.tenant_for("  +1 555 123 0000  ") == tm.tenant_for("+15551230000")


def test_unknown_did_rejected():
    tm = TenantMap()
    with pytest.raises(UnknownNumberError):
        tm.tenant_for("+15559999999")


def test_room_name_is_tenant_scoped():
    assert room_name_for("acme", "call-1") == "t/acme/c/call-1"
    with pytest.raises(ValueError):
        room_name_for("", "call-1")


def test_one_room_per_call_is_idempotent():
    rm = RoomManager()
    r1 = rm.open("acme", "c1")
    r2 = rm.open("acme", "c1")  # retried webhook must not double-open
    assert r1 is r2
    assert rm.open_count == 1
    # A different tenant with the same call id is a different room — no cross-tenant collision.
    rm.open("other", "c1")
    assert rm.open_count == 2
    rm.close("acme", "c1")
    assert rm.open_count == 1
