"""SE-2 — Telnyx Ed25519 webhook signature verification. Real keypair, no network."""

from __future__ import annotations

import base64

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from alchemist_middleware.telephony.signature import SignatureError, TelnyxWebhookVerifier


def _keypair() -> tuple[Ed25519PrivateKey, str]:
    priv = Ed25519PrivateKey.generate()
    pub_b64 = base64.b64encode(
        priv.public_key().public_bytes_raw()
    ).decode()
    return priv, pub_b64


def _sign(priv: Ed25519PrivateKey, timestamp: str, body: bytes) -> str:
    return base64.b64encode(priv.sign(f"{timestamp}|".encode() + body)).decode()


def test_valid_signature_passes():
    priv, pub = _keypair()
    verifier = TelnyxWebhookVerifier(pub, tolerance_s=300)
    body = b'{"data":{"event_type":"call.initiated"}}'
    ts = "1700000000"
    sig = _sign(priv, ts, body)
    verifier.verify(raw_body=body, signature_b64=sig, timestamp=ts, now_s=1700000000)


def test_tampered_body_rejected():
    priv, pub = _keypair()
    verifier = TelnyxWebhookVerifier(pub)
    ts = "1700000000"
    sig = _sign(priv, ts, b"original")
    with pytest.raises(SignatureError):
        verifier.verify(raw_body=b"tampered", signature_b64=sig, timestamp=ts, now_s=1700000000)


def test_stale_timestamp_rejected():
    priv, pub = _keypair()
    verifier = TelnyxWebhookVerifier(pub, tolerance_s=300)
    body = b"x"
    ts = "1700000000"
    sig = _sign(priv, ts, body)
    with pytest.raises(SignatureError):
        verifier.verify(raw_body=body, signature_b64=sig, timestamp=ts, now_s=1700001000)


def test_missing_headers_rejected():
    _, pub = _keypair()
    verifier = TelnyxWebhookVerifier(pub)
    with pytest.raises(SignatureError):
        verifier.verify(raw_body=b"x", signature_b64=None, timestamp=None, now_s=0)


def test_empty_public_key_fails_closed():
    with pytest.raises(ValueError):
        TelnyxWebhookVerifier("", tolerance_s=300)
