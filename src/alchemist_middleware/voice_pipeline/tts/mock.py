"""Mock TTS (VP-3) — needs no SDK or key. Emits silent PCM sized to the text so timing/latency
behave realistically in dev/tests without a vendor.
"""

from __future__ import annotations

from typing import AsyncIterator

from alchemist_middleware.voice_pipeline.tts.base import TtsChunk


class MockTts:
    vendor = "mock"

    async def synthesize(self, text: str, *, voice: str | None = None) -> AsyncIterator[TtsChunk]:
        # ~ one 20ms frame (16kHz mono, 16-bit => 640 bytes) per 3 characters of text.
        frames = max(1, len(text) // 3)
        for i in range(frames):
            yield TtsChunk(pcm=b"\x00" * 640, sample_rate=16000, end_of_turn=(i == frames - 1))
