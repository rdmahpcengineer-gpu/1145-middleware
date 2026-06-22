"""TX-3 — GPU edge: denoise + early VAD before media leaves the edge.

Doing noise suppression and a first-pass voice-activity gate at the edge protects the latency
budget two ways: (1) we don't ship silence/noise frames across the seam, and (2) endpointing
starts earlier so STT can finalize sooner. This is media plumbing only — no reasoning here.

The real implementation binds an RNNoise/DeepFilterNet-style denoiser + a Silero VAD on the GPU.
Absent that runtime, ``PassthroughEdge`` keeps call logic working (energy-gate VAD, no denoise).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class Frame:
    """A PCM audio frame (16-bit mono assumed). ``pcm`` is raw little-endian samples."""

    pcm: bytes
    sample_rate: int = 16000


@dataclass
class EdgeResult:
    frame: Frame
    is_speech: bool       # VAD decision for this frame
    speech_prob: float    # 0..1


class GpuEdge(Protocol):
    def process(self, frame: Frame) -> EdgeResult:
        """Denoise + VAD one frame. Cheap and synchronous; called on the media hot path."""
        ...


class PassthroughEdge:
    """No-GPU fallback: energy-threshold VAD, no denoise. Keeps the pipeline runnable in dev."""

    def __init__(self, speech_rms_threshold: float = 500.0) -> None:
        self._threshold = speech_rms_threshold

    def process(self, frame: Frame) -> EdgeResult:
        rms = _rms16(frame.pcm)
        prob = min(1.0, rms / (self._threshold * 2))
        return EdgeResult(frame=frame, is_speech=rms >= self._threshold, speech_prob=prob)


def _rms16(pcm: bytes) -> float:
    if not pcm:
        return 0.0
    n = len(pcm) // 2
    if n == 0:
        return 0.0
    total = 0
    for i in range(0, n * 2, 2):
        s = int.from_bytes(pcm[i : i + 2], "little", signed=True)
        total += s * s
    return (total / n) ** 0.5
