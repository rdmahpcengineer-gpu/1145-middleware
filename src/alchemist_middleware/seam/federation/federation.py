"""SE-3 — federation: short-lived scoped STS creds for the edge.

The container holds NO long-lived AWS keys (constitution: secrets). Instead it assumes a tightly
scoped role and receives temporary creds, refreshed before expiry. Those creds back the only AWS
calls the edge makes that aren't SE-1: Polly (VP-3) and S3 recording egress (DM-4).

This is intentionally minimal: assume-role with an optional per-tenant session name / external id
so the role's trust policy can constrain blast radius to one tenant.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from alchemist_middleware.logging import get_logger

_log = get_logger("seam.federation")


@dataclass
class ScopedCreds:
    access_key_id: str
    secret_access_key: str
    session_token: str
    expiration: datetime

    def expired(self, now: datetime, skew_s: int = 60) -> bool:
        return (self.expiration - now).total_seconds() <= skew_s


class Federation:
    """Caches + refreshes scoped STS creds. Thread-safe; cheap to call on the hot path."""

    def __init__(
        self,
        role_arn: str,
        *,
        region: str | None = None,
        duration_s: int = 900,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        sts_client=None,
    ) -> None:
        self._role_arn = role_arn
        self._duration_s = duration_s
        self._now = now
        self._lock = threading.Lock()
        self._cache: ScopedCreds | None = None
        if sts_client is not None:
            self._sts = sts_client
        else:  # pragma: no cover - real boto3 client at runtime
            import boto3

            self._sts = boto3.client("sts", region_name=region)

    def creds_for(self, tenant_id: str) -> ScopedCreds:
        """Return valid creds scoped to ``tenant_id`` (used as the STS session name), refreshing
        if the cached set is missing or near expiry."""
        with self._lock:
            now = self._now()
            if self._cache is not None and not self._cache.expired(now):
                return self._cache
            resp = self._sts.assume_role(
                RoleArn=self._role_arn,
                RoleSessionName=f"edge-{tenant_id}"[:64],
                DurationSeconds=self._duration_s,
            )
            c = resp["Credentials"]
            self._cache = ScopedCreds(
                access_key_id=c["AccessKeyId"],
                secret_access_key=c["SecretAccessKey"],
                session_token=c["SessionToken"],
                expiration=c["Expiration"],
            )
            _log.info("refreshed scoped STS creds", extra={"tenant_id": tenant_id})
            return self._cache
