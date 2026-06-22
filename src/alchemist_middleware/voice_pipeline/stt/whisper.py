"""Whisper STT adapter (VP-1). Self-hosted faster-whisper / whisper.cpp behind the GPU edge.

Batch-ish endpointed decoding: buffer a speech segment (gated by TX-3 VAD), decode, emit a final.
Same ``SttResult`` surface as every other vendor.
"""

from __future__ import annotations

from typing import AsyncIterator

from alchemist_middleware.voice_pipeline.stt.base import SttResult
from alchemist_middleware.telephony.gpu_edge import Frame


class WhisperStt:
    vendor = "whisper"

    def __init__(self, model_size: str = "small.en") -> None:
        # Import here so the runtime is only required when this vendor is selected.
        try:
            import faster_whisper  # noqa: F401
        except ImportError as e:
            raise RuntimeError("faster-whisper not installed") from e
        self._model_size = model_size

    async def stream(self, frames: AsyncIterator[Frame]) -> AsyncIterator[SttResult]:  # pragma: no cover
        raise NotImplementedError("Whisper decoding wired at deploy time")
        if False:  # noqa
            yield SttResult(text="", is_final=True)
