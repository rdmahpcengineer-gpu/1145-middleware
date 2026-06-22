"""Cartesia TTS adapter (VP-3). Requires the ``cartesia`` extra + CARTESIA_API_KEY.

Cartesia Sonic streams low-latency PCM, well-suited to the ~200ms TTS budget.
"""

from __future__ import annotations

import os
from typing import AsyncIterator

from alchemist_middleware.voice_pipeline.tts.base import TtsChunk


class CartesiaTts:
    vendor = "cartesia"

    def __init__(self, api_key: str | None = None, default_voice: str = "sonic-english") -> None:
        self._api_key = api_key or os.environ.get("CARTESIA_API_KEY")
        if not self._api_key:
            raise RuntimeError("CARTESIA_API_KEY not set")
        from cartesia import Cartesia  # noqa: F401  (validates the extra is installed)

        self._default_voice = default_voice

    async def synthesize(self, text: str, *, voice: str | None = None) -> AsyncIterator[TtsChunk]:  # pragma: no cover
        raise NotImplementedError("Cartesia streaming wired at deploy time")
        if False:  # noqa
            yield TtsChunk(pcm=b"")
