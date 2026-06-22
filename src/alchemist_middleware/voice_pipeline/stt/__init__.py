"""VP-1 STT adapters. Vendor-pluggable behind ``SttAdapter``; swapping a vendor must not touch
call logic (livekit-voice-pipeline skill)."""

from alchemist_middleware.voice_pipeline.stt.base import SttAdapter, SttResult, make_stt

__all__ = ["SttAdapter", "SttResult", "make_stt"]
