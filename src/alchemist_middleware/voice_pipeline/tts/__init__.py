"""VP-3 TTS adapters. Vendor-pluggable behind ``TtsAdapter``; swapping a vendor must not touch
call logic (livekit-voice-pipeline skill)."""

from alchemist_middleware.voice_pipeline.tts.base import TtsAdapter, TtsChunk, make_tts

__all__ = ["TtsAdapter", "TtsChunk", "make_tts"]
