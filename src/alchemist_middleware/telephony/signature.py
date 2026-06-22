"""SE-2 — Telnyx webhook signature verification.

Telnyx signs every webhook with Ed25519. Two headers accompany the raw body:
  * ``telnyx-signature-ed25519`` — base64 signature
  * ``telnyx-timestamp``         — unix seconds the request was signed

The signed message is ``f"{timestamp}|{raw_body}"``. We verify against the account's Ed25519
public key (base64, from the Telnyx portal / Telnyx MCP) and reject on any mismatch or on a
timestamp outside the tolerance window (replay protection).

Verify EVERY webhook; reject on mismatch (telnyx-telephony skill / constitution SE-2).
"""

from __future__ import annotations

import base64

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


class SignatureError(Exception):
    """Raised when a webhook fails signature/timestamp verification. Caller -> HTTP 401/400."""


class TelnyxWebhookVerifier:
    def __init__(self, public_key_b64: str, tolerance_s: int = 300) -> None:
        if not public_key_b64:
            # Fail closed: with no key we cannot trust any webhook.
            raise ValueError("TELNYX_PUBLIC_KEY is required to verify webhooks (SE-2 fail-closed)")
        self._public_key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64))
        self._tolerance_s = tolerance_s

    def verify(
        self,
        *,
        raw_body: bytes,
        signature_b64: str | None,
        timestamp: str | None,
        now_s: float,
    ) -> None:
        """Raise SignatureError unless the body is authentic and fresh."""
        if not signature_b64 or not timestamp:
            raise SignatureError("missing telnyx-signature-ed25519 / telnyx-timestamp header")

        try:
            ts = int(timestamp)
        except ValueError as e:
            raise SignatureError("non-integer telnyx-timestamp") from e

        if abs(now_s - ts) > self._tolerance_s:
            raise SignatureError(
                f"timestamp outside tolerance ({abs(now_s - ts):.0f}s > {self._tolerance_s}s)"
            )

        signed = f"{timestamp}|".encode() + raw_body
        try:
            self._public_key.verify(base64.b64decode(signature_b64), signed)
        except (InvalidSignature, ValueError) as e:
            raise SignatureError("ed25519 signature mismatch") from e
