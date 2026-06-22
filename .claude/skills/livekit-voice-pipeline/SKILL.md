# Skill: livekit-voice-pipeline (LK-2/3, VP-1/2/3)

LiveKit rooms + agents and the pluggable speech adapters.

- **LK-2 room:** exactly one SFU room per call, per tenant. No shared rooms.
- **LK-3 agent:** VAD, turn-taking, barge-in. Tune for the latency budget.
- **VP-1 STT / VP-3 TTS:** vendor-pluggable behind a stable adapter interface (Deepgram/Whisper;
  Cartesia/ElevenLabs/Polly). Swapping a vendor must not touch call logic.
- **VP-2 bridge client:** thin — moves audio + text, holds no reasoning. Reasoning is AWS.
- **Recording:** stream to S3 (DM-4) with per-jurisdiction consent captured on the call.
