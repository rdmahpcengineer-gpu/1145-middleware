"""Deepgram STT adapter (VP-1). Requires the ``deepgram`` extra + DEEPGRAM_API_KEY.

Streaming ASR over Deepgram's live websocket. Only the adapter surface is vendor-specific; the
bridge client consumes ``SttResult`` identically regardless of vendor.
"""

from __future__ import annotations

import os
from typing import AsyncIterator

from alchemist_middleware.voice_pipeline.stt.base import SttResult
from alchemist_middleware.telephony.gpu_edge import Frame


class DeepgramStt:
    vendor = "deepgram"

    def __init__(self, api_key: str | None = None, model: str = "nova-2-phonecall") -> None:
        self._api_key = api_key or os.environ.get("DEEPGRAM_API_KEY")
        if not self._api_key:
            raise RuntimeError("DEEPGRAM_API_KEY not set")
        # Import here so the SDK is only required when this vendor is actually selected.
        from deepgram import DeepgramClient  # noqa: F401  (validates the extra is installed)

        self._model = model

    async def stream(self, frames: AsyncIterator[Frame]) -> AsyncIterator[SttResult]:  # pragma: no cover
        # Real implementation: open a Deepgram live connection, push frame.pcm, and translate
        # interim/final transcript events into SttResult. Endpointing is tuned to the latency
        # budget (STT ~210ms). Kept as a thin sketch — wire to the live SDK in deployment.
        raise NotImplementedError("Deepgram live streaming wired at deploy time")
        if False:  # noqa
            yield SttResult(text="", is_final=True)
