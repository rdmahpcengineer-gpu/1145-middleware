# alchemist-middleware — Work Report

**Date:** 2026-06-22
**Repo:** `alchemist-middleware` (the 1145 real-time voice edge)
**Status:** initial build complete — 25/25 tests pass, lint clean, app boots, SE-1 seam verified
end-to-end over real gRPC.

---

## 1. Scope

Built the **real-time voice edge + the seam to AWS** for Alchemist Business OS, per `CLAUDE.md`
(constitution), `ARCHITECTURE.md`, `PROMPT.md`, and the three repo skills. Authored in Python
against the SE-1 wire contract from `alchemist_contracts`; the AWS peer is stubbed with a local
gRPC echo server until the backend control plane exists.

Directory layout follows the polyrepo **fork-source map** (`document_pdf-fork.pdf`).

## 2. What was built

### Telephony edge — TX-1/3/4 + SE-2 (`telephony/`)
- **TX-1 Call Control** (`call_control.py`) — MCP-first wrapper over the Telnyx MCP invoker
  (answer / hangup / transfer / record); no hand-rolled payloads.
- **TX-3 GPU edge** (`gpu_edge.py`) — denoise + early VAD interface; energy-gate passthrough
  fallback when no GPU runtime is present.
- **TX-4 SIP→LiveKit bridge** (`sip_bridge.py`) — computes the per-call bridge plan into a
  tenant-scoped room.
- **SE-2 signed webhooks** (`signature.py` + `webhooks.py`) — Ed25519 verification of **every**
  Telnyx webhook on the raw body (fail-closed; replay-window enforced), then maps Telnyx events
  onto SE-1 `CallEvent`.
- **DID↔tenant map** (`tenant_map.py`) — rejects any unmapped DID; never serve an un-scoped call.

### LiveKit pipeline — LK-2/3, VP-1/2/3 (`rooms/`, `voice_agent/`, `voice_pipeline/`)
- **LK-2 room** (`rooms/room.py`) — exactly one SFU room per call per tenant; tenant-scoped name
  (`t/<tenant>/c/<call>`) makes cross-tenant access a naming impossibility; idempotent open.
- **LK-3 turn-taking** (`voice_agent/agent.py`) — VAD-driven floor control: endpointing, barge-in
  (confidence-gated to avoid false interrupts).
- **VP-1 STT / VP-3 TTS** (`voice_pipeline/stt`, `voice_pipeline/tts`) — vendor-pluggable behind
  stable adapter interfaces (Deepgram/Whisper; Cartesia/ElevenLabs/Polly). A missing SDK degrades
  to a mock; it never breaks call logic.
- **VP-2 thin bridge client** (`voice_pipeline/bridge_client.py`) — translates STT→`Utterance` up
  and `ReplyText`→TTS down. Holds **no reasoning**. Signals human-route on low ASR confidence.

### The seam — SE-1/SE-3 (`seam/`)
- **SE-1 session bridge** (`seam/session_bridge/bridge.py`) — one bidirectional gRPC stream per
  call, correlated by `(tenant_id, call_id)`; wire types imported from `alchemist_contracts`.
- **Local AWS-peer stub** (`seam/session_bridge/echo_stub.py`) — implements `Se1BridgeServicer`,
  echoes each final utterance as reply-text; the only legitimate `ReplyText` producer until the
  backend exists.
- **SE-3 federation** (`seam/federation/federation.py`) — caches + refreshes short-lived scoped
  STS creds; no long-lived keys in the container.

### Latency budget — the product (`latency/budget.py`)
- Per-stage timing (STT / SEAM-LLM / TTS), sliding-window **e2e p95**, warn > 800 ms, and the
  **human-route trip at > 1200 ms** (callback fires the handoff). Surfaced at `GET /metrics`.

### App + ops
- **FastAPI edge** (`app.py`) — `POST /webhooks/telnyx` (the only state-mutating ingress),
  `/healthz`, `/readyz`, `/metrics`. `CallOrchestrator` ties webhook → room → SE-1 session and
  forwards lifecycle events up the seam.
- Packaging: `pyproject.toml` (depends on `alchemist-contracts`), `Dockerfile` (non-root,
  healthcheck), `docker-compose.yml` (edge + echo stub), `Makefile`, `.env.example`.

## 3. Constitution compliance

| Golden rule | How it's met |
|---|---|
| No reasoning in middleware | VP-2 + orchestrator only move bytes/text; reasoning is the stubbed AWS peer |
| **Never call AppSync** | No AppSync/GraphQL client anywhere — enforced by an AST guard test |
| Tenant-scoped always | DID→tenant resolution; tenant-scoped room names; one session per (tenant, call) |
| Import boundary types | SE-1 `Utterance`/`ReplyText`/`CallEvent` imported from `alchemist_contracts` |
| MCP-first (Telnyx) | Call Control wraps the Telnyx MCP invoker |
| Verify every webhook (SE-2) | Ed25519 verify on raw body, fail-closed, replay window |
| Secrets = scoped STS only | SE-3 federation; no long-lived keys; `.env` gitignored |
| Latency is the product | Full e2e budget instrumentation + human-route trip |

## 4. Verification

- **25/25 tests pass** (`pytest`): latency budget classification/p95/human-route, Ed25519
  signature (valid/tampered/stale/missing/fail-closed), tenant scoping + room idempotency,
  turn-taking endpoint/barge-in, SE-1 round-trip + bridge client, webhook→orchestrator flow, and
  the no-AppSync AST boundary guard.
- **Lint clean** (`ruff`).
- **App boots** via TestClient; `/metrics` reports the budget; webhook ingress fails closed with
  no key.
- **Real gRPC seam** verified: echo stub server + live `Se1SessionBridge` — STARTED acked,
  utterance streamed up, reply-text streamed back.

## 5. Post-build change

Per the fork-source map, then refined by review: directory layout aligned to
`voice_agent/`, `voice_pipeline/`, `rooms/`, `telephony/`, `seam/{session_bridge,federation}/`.
**SE-2 (signed-webhook edge) is kept under `telephony/`** with the rest of the Telnyx edge (per the
`telnyx-telephony` skill), not under `seam/`.

## 6. Open items / handoffs

- **Fork upstream not vendored:** `aws-samples/sample-voice-agent-on-aws` was not in the workspace;
  the edge is authored against the SE-1 contract with that structure. Vendor it to graft the real
  LiveKit Agents / room-mgmt internals into the mock-backed adapters.
- **Vendor wiring:** Deepgram/Whisper and Cartesia/ElevenLabs streaming bodies are sketched
  (`NotImplementedError`) behind the adapter surface — wire at deploy time. Polly is functional via
  boto3.
- **Swap the stub:** point `MW_SE1_TARGET` at the backend SE-1 endpoint to replace the echo stub.
