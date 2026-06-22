# alchemist-middleware

The real-time voice edge for **Alchemist Business OS** — Telnyx telephony + LiveKit media +
pluggable STT/TTS + the **SE-1 seam** to AWS. **Latency is the product** (e2e p95 ≤ 740ms).

> Constitution (`CLAUDE.md`): no reasoning here · never call AppSync · tenant-scoped always ·
> import boundary types from `alchemist_contracts` · MCP-first for Telnyx · verify every webhook.

## What it does

```
PSTN ─► Telnyx Call Control (TX-1) ─► SIP→LiveKit bridge (TX-4) ─► per-tenant SFU room (LK-2)
              │  signed webhooks (SE-2)                                  │
              ▼                                                          ▼
        FastAPI edge ───────────────► CallOrchestrator ◄──── turn-taking + barge-in (LK-3)
                                            │                            │
       caller audio ─► GPU edge denoise+VAD (TX-3) ─► STT (VP-1) ─► se1.Utterance
                                            │                            │
                            ┌───────────────┴── SE-1 session bridge ─────┘   (one stream / call)
                            ▼                         ▲
                        AWS / AgentCore          se1.ReplyText ─► TTS (VP-3) ─► room audio
```

The middleware moves **media and bytes**. All reasoning is AWS's. Live-panel updates are produced by
the **backend** from this SE-1 stream — the middleware has **no AppSync client** (enforced by
`tests/test_no_appsync_boundary.py`).

## Component map (see `ARCHITECTURE.md`)

Directory layout follows the polyrepo **fork-source map** (`voice-agent/`, `voice-pipeline/`,
`rooms/`, `telephony/`, `seam/{session-bridge,federation}/`). SE-2 (the signed-webhook edge) lives
under `telephony/` with the rest of the Telnyx edge (per the `telnyx-telephony` skill).

| ID | Where | Forked from |
|----|-------|-------------|
| TX-1 Call Control | `telephony/call_control.py` (Telnyx MCP-first) | pipecat telnyx-chatbot / phone-chatbot |
| TX-3 GPU edge denoise+VAD | `telephony/gpu_edge.py` | — |
| TX-4 SIP→LiveKit bridge | `telephony/sip_bridge.py` | sample-voice-agent-on-aws |
| LK-2 per-tenant room | `rooms/room.py` | sample-voice-agent-on-aws room mgmt |
| LK-3 turn-taking / barge-in | `voice_agent/agent.py` | sample-voice-agent-on-aws LiveKit Agents |
| VP-1 STT adapters | `voice_pipeline/stt/` (Deepgram / Whisper / mock) | cascading STT→LLM→TTS samples |
| VP-2 thin bridge client | `voice_pipeline/bridge_client.py` | " |
| VP-3 TTS adapters | `voice_pipeline/tts/` (Cartesia / ElevenLabs / Polly / mock) | " |
| SE-2 signed webhooks | `telephony/signature.py` + `telephony/webhooks.py` + `app.py` | sample-voice-agent BotRunner webhook + pipecat telnyx sig |
| SE-1 session bridge | `seam/session_bridge/bridge.py` (gRPC, types from `alchemist_contracts`) | sample-voice-agent-on-aws AgentCore session client |
| SE-3 STS federation | `seam/federation/federation.py` | agentcore-samples Identity (Cognito/STS) |
| Latency budget | `latency/budget.py` (p95, warn>800ms, human-route>1200ms) | — (PROMPT step 4) |

## Run it locally

```bash
make deps          # editable-install ../1145-contract + this package ([dev] extras)
make echo          # terminal 1: local AWS-peer stub (SE-1 echo) on :50551
make run           # terminal 2: the HTTP edge on :8080
# or both in containers:
make dev           # docker compose: middleware + echo stub
```

The AWS peer is **stubbed** (`seam/session_bridge/echo_stub.py`) until the backend control plane exists; it echoes
each final utterance back as reply-text. Point `MW_SE1_TARGET` at the real backend to swap it out.

### Endpoints
- `POST /webhooks/telnyx` — verifies the Ed25519 signature on the **raw** body, rejects on mismatch.
- `GET /healthz` · `GET /readyz` — liveness / readiness (+ within-budget flag).
- `GET /metrics` — latency budget snapshot: e2e p50/p95, per-stage p95, warn/human-route counts.

## Config

Copy `.env.example` → `.env`. Latency budget defaults match the constitution. `TELNYX_PUBLIC_KEY`
is **required** to accept webhooks (fail-closed). Only short-lived scoped STS creds (SE-3) live in
the container — no long-lived keys.

## Vendors are pluggable

`MW_STT_VENDOR` / `MW_TTS_VENDOR` pick the adapter; `mock` needs no SDK/key. A missing vendor SDK
degrades to the mock — it never breaks call logic. Add a vendor by implementing `SttAdapter` /
`TtsAdapter`; nothing else changes.

## Test

```bash
make test
```
