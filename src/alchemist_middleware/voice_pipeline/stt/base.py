"""VP-1 STT adapter contract + factory.

An STT adapter consumes PCM frames and yields ``SttResult`` chunks (partials as it decodes, then a
final). Results map 1:1 onto SE-1 ``Utterance`` upstream — but the adapter itself knows nothing
about the seam; the bridge client (VP-2) does that translation. Keep this surface stable: a new
vendor (Deepgram, Whisper, ...) implements ``stream`` and nothing else changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import AsyncIterator, Protocol

from alchemist_middleware.telephony.gpu_edge import Frame


@dataclass
class SttResult:
    text: str
    is_final: bool
    confidence: float | None = None
    lang: str | None = None


class SttAdapter(Protocol):
    vendor: str

    def stream(self, frames: AsyncIterator[Frame]) -> AsyncIterator[SttResult]:
        """Consume audio frames, produce transcript chunks. Partials then a final per segment."""
        ...


def make_stt(vendor: str, **kwargs) -> SttAdapter:
    """Construct the configured STT adapter. Falls back to the mock when an SDK/key is absent —
    a missing vendor degrades to mock, it never breaks call logic."""
    vendor = (vendor or "mock").lower()
    if vendor == "deepgram":
        from alchemist_middleware.voice_pipeline.stt.deepgram import DeepgramStt

        try:
            return DeepgramStt(**kwargs)
        except Exception:  # noqa: BLE001 — SDK/key missing -> degrade
            pass
    if vendor == "whisper":
        from alchemist_middleware.voice_pipeline.stt.whisper import WhisperStt

        try:
            return WhisperStt(**kwargs)
        except Exception:  # noqa: BLE001
            pass
    from alchemist_middleware.voice_pipeline.stt.mock import MockStt

    return MockStt()
