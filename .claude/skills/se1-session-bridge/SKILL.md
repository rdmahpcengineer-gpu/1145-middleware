# Skill: se1-session-bridge (SE-1, SE-3)

The versioned seam to AWS. Import all wire shapes from `alchemist_contracts`.

- **SE-1 bridge:** carry utterances edge→AWS and reply-text AWS→edge (WebSocket/gRPC). One session per
  call, correlated by `callId` + `tenantId`. Monitor seam latency as part of the e2e budget.
- **SE-3 federation:** obtain short-lived scoped STS creds for the edge; never embed long-lived keys.
- **One-way rule:** the bridge emits to AWS; it does **not** receive or push AppSync. Live-panel updates
  are produced by the backend from this SE-1 stream.
- On reply-text, hand straight to TTS (VP-3). On low ASR confidence or the >1200ms threshold, signal the
  human-route path rather than guessing.
