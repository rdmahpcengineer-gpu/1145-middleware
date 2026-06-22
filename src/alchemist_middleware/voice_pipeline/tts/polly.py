"""Amazon Polly TTS adapter (VP-3). Uses boto3 (already a dep) with SE-3 scoped STS creds —
no long-lived keys. Neural voices stream PCM suitable for the room.
"""

from __future__ import annotations

from typing import AsyncIterator

from alchemist_middleware.voice_pipeline.tts.base import TtsChunk


class PollyTts:
    vendor = "polly"

    def __init__(self, region: str | None = None, default_voice: str = "Joanna") -> None:
        import boto3  # boto3 is a base dependency

        # Credentials resolve from the container's scoped STS creds (SE-3); never embedded keys.
        self._client = boto3.client("polly", region_name=region)
        self._default_voice = default_voice

    async def synthesize(self, text: str, *, voice: str | None = None) -> AsyncIterator[TtsChunk]:  # pragma: no cover
        resp = self._client.synthesize_speech(
            Text=text,
            VoiceId=voice or self._default_voice,
            OutputFormat="pcm",
            SampleRate="16000",
            Engine="neural",
        )
        stream = resp["AudioStream"].read()
        # Chunk into ~20ms frames so playback/barge-in stay responsive.
        frame = 640
        for i in range(0, len(stream), frame):
            yield TtsChunk(
                pcm=stream[i : i + frame],
                sample_rate=16000,
                end_of_turn=(i + frame >= len(stream)),
            )
