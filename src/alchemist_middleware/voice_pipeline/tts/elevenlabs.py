"""ElevenLabs TTS adapter (VP-3). Requires the ``elevenlabs`` extra + ELEVENLABS_API_KEY."""

from __future__ import annotations

import os
from typing import AsyncIterator

from alchemist_middleware.voice_pipeline.tts.base import TtsChunk


class ElevenLabsTts:
    vendor = "elevenlabs"

    def __init__(self, api_key: str | None = None, default_voice: str = "Rachel") -> None:
        self._api_key = api_key or os.environ.get("ELEVENLABS_API_KEY")
        if not self._api_key:
            raise RuntimeError("ELEVENLABS_API_KEY not set")
        from elevenlabs.client import ElevenLabs  # noqa: F401

        self._default_voice = default_voice

    async def synthesize(self, text: str, *, voice: str | None = None) -> AsyncIterator[TtsChunk]:  # pragma: no cover
        raise NotImplementedError("ElevenLabs streaming wired at deploy time")
        if False:  # noqa
            yield TtsChunk(pcm=b"")
