"""VP-3 TTS adapter contract + factory.

A TTS adapter consumes reply-text chunks (from SE-1 ``ReplyText``) and yields audio chunks to play
into the room. It begins synthesizing per chunk so audio starts before the agent's full turn
arrives (protects the ~200ms TTS budget and enables low-latency barge-in). Vendor-agnostic surface.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import AsyncIterator, Protocol


@dataclass
class TtsChunk:
    pcm: bytes
    sample_rate: int = 16000
    end_of_turn: bool = False


class TtsAdapter(Protocol):
    vendor: str

    def synthesize(self, text: str, *, voice: str | None = None) -> AsyncIterator[TtsChunk]:
        """Stream audio for a chunk of reply text."""
        ...


def make_tts(vendor: str, **kwargs) -> TtsAdapter:
    """Construct the configured TTS adapter. Missing SDK/key degrades to mock — never breaks calls."""
    vendor = (vendor or "mock").lower()
    if vendor == "cartesia":
        from alchemist_middleware.voice_pipeline.tts.cartesia import CartesiaTts

        try:
            return CartesiaTts(**kwargs)
        except Exception:  # noqa: BLE001
            pass
    if vendor == "elevenlabs":
        from alchemist_middleware.voice_pipeline.tts.elevenlabs import ElevenLabsTts

        try:
            return ElevenLabsTts(**kwargs)
        except Exception:  # noqa: BLE001
            pass
    if vendor == "polly":
        from alchemist_middleware.voice_pipeline.tts.polly import PollyTts

        try:
            return PollyTts(**kwargs)
        except Exception:  # noqa: BLE001
            pass
    from alchemist_middleware.voice_pipeline.tts.mock import MockTts

    return MockTts()
