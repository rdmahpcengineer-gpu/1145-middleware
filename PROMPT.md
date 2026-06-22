# Build prompt — alchemist-middleware

Fork `aws-samples/sample-voice-agent-on-aws`. Read `CLAUDE.md`, `ARCHITECTURE.md`; use the three skills.
Import SE-1 types from `alchemist_contracts` (Py).

1. **TX edge** (telnyx-telephony skill): Call Control answer/routing (TX-1), GPU-edge denoise+VAD (TX-3),
   SIP→LiveKit bridge (TX-4). Provision + webhooks via Telnyx MCP; verify signatures (SE-2).
2. **LK pipeline** (livekit-voice-pipeline skill): per-tenant room (LK-2), turn-taking agent (LK-3),
   pluggable STT/TTS adapters (VP-1/VP-3) behind the thin bridge client (VP-2).
3. **SE-1 bridge** (se1-session-bridge skill): stream utterances→AWS, receive reply-text→TTS, SE-3 STS
   federation. Stub the AWS peer with a local echo server until backend CP exists.
4. Instrument the latency budget end-to-end; surface p95; trip the >1200ms human-route path.

Do **not** add any AppSync client. Live updates are emitted by the backend from SE-1 input.
