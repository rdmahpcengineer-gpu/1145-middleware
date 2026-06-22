"""DID <-> tenant resolution. Numbers/trunks are tenant-scoped (telnyx-telephony skill); every
inbound call must resolve to exactly one tenant before any media/room is created. No tenant ->
reject the call (we never serve an un-scoped call — constitution: tenant-scoped always).

The authoritative mapping is provisioned via the Telnyx MCP + the backend control plane; this
in-memory map is the edge's read-through cache. Keys are E.164.
"""

from __future__ import annotations

from dataclasses import dataclass


class UnknownNumberError(Exception):
    """Inbound DID is not mapped to a tenant — the call must be rejected."""


@dataclass(frozen=True)
class TenantBinding:
    tenant_id: str
    did: str              # E.164 destination number (the business line)
    default_voice: str | None = None  # TTS voice override per tenant, if any


class TenantMap:
    def __init__(self, bindings: list[TenantBinding] | None = None) -> None:
        self._by_did: dict[str, TenantBinding] = {}
        for b in bindings or []:
            self.bind(b)

    def bind(self, binding: TenantBinding) -> None:
        self._by_did[_norm(binding.did)] = binding

    def resolve(self, did: str) -> TenantBinding:
        try:
            return self._by_did[_norm(did)]
        except KeyError as e:
            raise UnknownNumberError(f"no tenant bound to DID {did!r}") from e

    def tenant_for(self, did: str) -> str:
        return self.resolve(did).tenant_id


def _norm(did: str) -> str:
    return did.strip().replace(" ", "")
