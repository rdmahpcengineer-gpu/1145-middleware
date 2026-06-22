"""HTTP edge — SE-2 signed Telnyx webhooks + health/metrics.

Responsibilities kept deliberately small:
  * ``POST /webhooks/telnyx`` — verify the Ed25519 signature on the RAW body (reject on mismatch),
    parse, and hand to the orchestrator. This is the ONLY ingress that mutates call state.
  * ``GET /healthz``  — liveness.
  * ``GET /readyz``   — readiness (and whether the windowed e2e p95 is within budget).
  * ``GET /metrics``  — latency budget snapshot (p50/p95, stage breakdown, human-route count).

There is no AppSync client mounted here or anywhere in the service (constitution hard boundary).
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from alchemist_middleware.config import get_settings
from alchemist_middleware.latency.budget import BudgetTracker
from alchemist_middleware.logging import configure, get_logger
from alchemist_middleware.orchestrator import CallOrchestrator
from alchemist_middleware.rooms.room import RoomManager
from alchemist_middleware.telephony.signature import SignatureError, TelnyxWebhookVerifier
from alchemist_middleware.telephony.tenant_map import TenantMap, UnknownNumberError
from alchemist_middleware.telephony.webhooks import ParsedWebhook

_log = get_logger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure(settings.log_level)

    rooms = RoomManager(recording_enabled=settings.recording_enabled)
    # DID<->tenant bindings are provisioned via Telnyx MCP + the control plane; empty at boot.
    tenant_map = TenantMap()
    orchestrator: CallOrchestrator | None = None
    budget = BudgetTracker(
        settings.budget,
        on_human_route=lambda r: orchestrator.on_budget_human_route(r) if orchestrator else None,
    )
    orchestrator = CallOrchestrator(
        settings=settings, tenant_map=tenant_map, rooms=rooms, budget=budget
    )

    # SE-2 verifier; fail-closed if no public key is configured (we won't trust any webhook).
    verifier: TelnyxWebhookVerifier | None = None
    import os

    pub = os.environ.get("TELNYX_PUBLIC_KEY", "")
    if pub:
        verifier = TelnyxWebhookVerifier(pub, tolerance_s=settings.webhook_tolerance_s)
    else:
        _log.warning("TELNYX_PUBLIC_KEY unset — webhook ingress will reject all requests (fail-closed)")

    app.state.settings = settings
    app.state.rooms = rooms
    app.state.tenant_map = tenant_map
    app.state.budget = budget
    app.state.orchestrator = orchestrator
    app.state.verifier = verifier
    yield


app = FastAPI(title="alchemist-middleware", version="0.0.0", lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    budget: BudgetTracker = request.app.state.budget
    within = budget.within_budget()
    return JSONResponse(
        {"status": "ready", "within_budget": within},
        status_code=200 if within else 200,  # over-budget is observable, not unready
    )


@app.get("/metrics")
async def metrics(request: Request) -> dict:
    budget: BudgetTracker = request.app.state.budget
    rooms: RoomManager = request.app.state.rooms
    snap = budget.snapshot()
    snap["open_rooms"] = rooms.open_count
    return snap


@app.post("/webhooks/telnyx")
async def telnyx_webhook(request: Request) -> Response:
    """SE-2: verify EVERY Telnyx webhook signature before acting. Reject on mismatch."""
    verifier: TelnyxWebhookVerifier | None = request.app.state.verifier
    orchestrator: CallOrchestrator = request.app.state.orchestrator

    raw = await request.body()
    if verifier is None:
        return JSONResponse({"error": "verifier_unconfigured"}, status_code=503)

    try:
        verifier.verify(
            raw_body=raw,
            signature_b64=request.headers.get("telnyx-signature-ed25519"),
            timestamp=request.headers.get("telnyx-timestamp"),
            now_s=time.time(),
        )
    except SignatureError as e:
        _log.warning("rejected webhook: %s", e)
        return JSONResponse({"error": "invalid_signature"}, status_code=401)

    import json

    try:
        body = json.loads(raw or b"{}")
    except ValueError:
        return JSONResponse({"error": "bad_json"}, status_code=400)

    wh = ParsedWebhook.from_telnyx(body)
    try:
        event = await orchestrator.handle_webhook(wh)
    except UnknownNumberError:
        # DID not bound to a tenant — never serve an un-scoped call.
        return JSONResponse({"error": "unknown_did"}, status_code=404)

    return JSONResponse({"accepted": True, "event": _event_name(event)})


def _event_name(event) -> str | None:
    if event is None:
        return None
    from alchemist_contracts import se1

    return se1.CallEventType.Name(event.type)
