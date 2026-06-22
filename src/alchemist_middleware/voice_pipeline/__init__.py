"""VP-1/2/3 — the cascading STT -> (seam) -> TTS voice pipeline and the thin bridge client.

VP-1 STT and VP-3 TTS are vendor-pluggable behind stable adapter interfaces; VP-2 is the thin
bridge client that moves audio + text and holds no reasoning. Forked from sample-voice-agent-on-aws
cascading STT->LLM->TTS samples (Transcribe/Deepgram, Polly/Cartesia/ElevenLabs).
"""

from alchemist_middleware.voice_pipeline.bridge_client import BridgeClient, Se1Session

__all__ = ["BridgeClient", "Se1Session"]
