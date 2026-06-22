# alchemist-middleware — Architecture

Owns the non-AWS real-time plane + the seam.

| ID | Component | Role |
|---|---|---|
| TX-1 | Call Control / Voice API | answer dial-in, routing |
| TX-3 | GPU edge | denoise + early VAD before media leaves the edge |
| TX-4 | LiveKit SIP bridge | SIP → WebRTC into the media room |
| LK-2 | SFU Room | one room per call, per tenant |
| LK-3 | Agent | VAD + turn-taking + barge-in |
| VP-1 | STT | speech-to-text (Deepgram / Whisper) |
| VP-2 | Bridge client | thin media client, no reasoning |
| VP-3 | TTS | text-to-speech (Cartesia / ElevenLabs / Polly) |
| SE-1 | Session bridge | utterances → AWS, reply-text back (WebSocket/gRPC) |
| SE-2 | Webhook edge | receives signed Telnyx call-event webhooks |
| SE-3 | Federation | short-lived scoped STS creds to the edge |

## Flows
dial-in → TX-1 · SIP→WebRTC TX-4→LK-2 · audio LK ↔ VP-1/VP-3 · utterances edge→AWS via SE-1 →
AC-1 · reply-text AWS→SE-1→TTS · call webhook TX-1→SE-2 · scoped creds SE-3→edge · recording LK→S3 (DM-4).

## Hard boundary
Middleware **publishes nothing to AppSync**. The only outbound to AWS is SE-1 (utterances/events) and
SE-2 webhooks. Live-panel updates are the backend's job (it owns the CP-3 publishers).
