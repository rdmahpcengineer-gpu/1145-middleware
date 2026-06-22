"""Mock STT (VP-1) — needs no SDK or key. Emits one final result per non-silent burst so the
pipeline, seam, and latency budget can run end-to-end in dev/tests without a vendor.
"""

from __future__ import annotations

from typing import AsyncIterator

from alchemist_middleware.voice_pipeline.stt.base import SttResult
from alchemist_middleware.telephony.gpu_edge import Frame


class MockStt:
    vendor = "mock"

    async def stream(self, frames: AsyncIterator[Frame]) -> AsyncIterator[SttResult]:
        count = 0
        async for _frame in frames:
            count += 1
            # Cheap deterministic stand-in: a partial every frame, a final every 5th.
            yield SttResult(text=f"[mock partial {count}]", is_final=False, confidence=0.9, lang="en-US")
            if count % 5 == 0:
                yield SttResult(
                    text=f"mock utterance {count // 5}", is_final=True, confidence=0.95, lang="en-US"
                )
