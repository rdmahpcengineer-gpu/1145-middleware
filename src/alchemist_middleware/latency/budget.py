"""The latency budget, instrumented.

One *turn* = caller-final-utterance -> agent-first-audio. The budget breaks down as
STT (~210) -> SEAM/LLM (~330, the SE-1 round trip to AgentCore) -> TTS (~200), e2e p95 <= 740ms.

This module measures each stage with a monotonic clock, classifies each turn against the budget,
keeps a sliding window for p95, and trips the human-route path when a turn blows past
``human_route_ms`` (default 1200) — *rather than guessing* (se1-session-bridge skill).

It holds no vendor or transport logic; the pipeline feeds it stage marks and reads back verdicts.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Iterable

from alchemist_middleware.config import LatencyBudget
from alchemist_middleware.logging import get_logger

_log = get_logger("latency.budget")

# Injectable monotonic clock (seconds, float). Tests pass a fake; prod uses perf_counter.
Clock = Callable[[], float]


class Stage(str, Enum):
    """A measured stage within one conversational turn."""

    STT = "stt"      # VP-1: audio -> final transcript
    SEAM = "seam"    # SE-1 round trip: utterance up -> first reply-text down (covers LLM)
    TTS = "tts"      # VP-3: reply-text -> first synthesized audio frame

    @property
    def budget_attr(self) -> str:
        # SEAM is charged against the LLM line of the budget.
        return {"stt": "stt_ms", "seam": "llm_ms", "tts": "tts_ms"}[self.value]


class Verdict(str, Enum):
    OK = "ok"              # within e2e_p95 target
    WARN = "warn"          # over warn_ms — log loudly, keep serving
    HUMAN_ROUTE = "human"  # over human_route_ms — trip the handoff


@dataclass
class TurnResult:
    tenant_id: str
    call_id: str
    seq: int
    e2e_ms: float
    stages_ms: dict[Stage, float]
    verdict: Verdict

    @property
    def should_route_human(self) -> bool:
        return self.verdict is Verdict.HUMAN_ROUTE

    def over_budget_stages(self, budget: LatencyBudget) -> list[Stage]:
        """Stages that individually exceeded their slice — useful for attributing a slow turn."""
        out = []
        for stage, ms in self.stages_ms.items():
            if ms > getattr(budget, stage.budget_attr):
                out.append(stage)
        return out


class TurnTimer:
    """Times the stages of a single turn. Not thread-safe; one per (call, turn).

    Usage::

        timer = tracker.start_turn(tenant_id, call_id, seq)
        with timer.stage(Stage.STT):
            ...
        with timer.stage(Stage.SEAM):
            ...
        with timer.stage(Stage.TTS):
            ...
        result = timer.finish()   # also records into the tracker
    """

    def __init__(
        self,
        tracker: "BudgetTracker",
        tenant_id: str,
        call_id: str,
        seq: int,
        clock: Clock,
    ) -> None:
        self._tracker = tracker
        self.tenant_id = tenant_id
        self.call_id = call_id
        self.seq = seq
        self._clock = clock
        self._stages: dict[Stage, float] = {}
        self._first_start: float | None = None
        self._last_stop: float | None = None

    def mark(self, stage: Stage, duration_ms: float) -> None:
        """Record a pre-measured stage duration (when the caller times it externally)."""
        now = self._clock()
        if self._first_start is None:
            self._first_start = now - duration_ms / 1000.0
        self._last_stop = now
        self._stages[stage] = duration_ms

    def stage(self, stage: Stage) -> "_StageSpan":
        return _StageSpan(self, stage)

    def _record_span(self, stage: Stage, start: float, stop: float) -> None:
        if self._first_start is None:
            self._first_start = start
        self._last_stop = stop
        self._stages[stage] = (stop - start) * 1000.0

    def finish(self) -> TurnResult:
        if self._first_start is None or self._last_stop is None:
            e2e_ms = 0.0
        else:
            e2e_ms = (self._last_stop - self._first_start) * 1000.0
        result = self._tracker._classify(self, e2e_ms)
        self._tracker._record(result)
        return result


class _StageSpan:
    def __init__(self, timer: TurnTimer, stage: Stage) -> None:
        self._timer = timer
        self._stage = stage
        self._start = 0.0

    def __enter__(self) -> "_StageSpan":
        self._start = self._timer._clock()
        return self

    def __exit__(self, *exc) -> None:
        self._timer._record_span(self._stage, self._start, self._timer._clock())


class BudgetTracker:
    """Aggregates turn timings into a sliding-window p95 and trips the human-route path.

    ``on_human_route`` is invoked (best-effort, exceptions swallowed) for any turn over
    ``human_route_ms`` so the seam/pipeline can signal a handoff. The tracker never *performs*
    the handoff — it only raises the flag.
    """

    def __init__(
        self,
        budget: LatencyBudget,
        window: int = 200,
        clock: Clock = time.perf_counter,
        on_human_route: Callable[[TurnResult], None] | None = None,
    ) -> None:
        self._budget = budget
        self._clock = clock
        self._on_human_route = on_human_route
        self._e2e: deque[float] = deque(maxlen=window)
        self._stage_samples: dict[Stage, deque[float]] = {
            s: deque(maxlen=window) for s in Stage
        }
        self._turns = 0
        self._warns = 0
        self._human_routes = 0

    @property
    def budget(self) -> LatencyBudget:
        return self._budget

    def start_turn(self, tenant_id: str, call_id: str, seq: int) -> TurnTimer:
        return TurnTimer(self, tenant_id, call_id, seq, self._clock)

    def _classify(self, timer: TurnTimer, e2e_ms: float) -> TurnResult:
        if e2e_ms > self._budget.human_route_ms:
            verdict = Verdict.HUMAN_ROUTE
        elif e2e_ms > self._budget.warn_ms:
            verdict = Verdict.WARN
        else:
            verdict = Verdict.OK
        return TurnResult(
            tenant_id=timer.tenant_id,
            call_id=timer.call_id,
            seq=timer.seq,
            e2e_ms=e2e_ms,
            stages_ms=dict(timer._stages),
            verdict=verdict,
        )

    def _record(self, result: TurnResult) -> None:
        self._turns += 1
        self._e2e.append(result.e2e_ms)
        for stage, ms in result.stages_ms.items():
            self._stage_samples[stage].append(ms)

        log_kw = {
            "tenant_id": result.tenant_id,
            "call_id": result.call_id,
            "seq": result.seq,
            "latency_ms": round(result.e2e_ms, 1),
        }
        if result.verdict is Verdict.HUMAN_ROUTE:
            self._human_routes += 1
            slow = ",".join(s.value for s in result.over_budget_stages(self._budget))
            _log.error("turn over human-route threshold; tripping handoff (slow=%s)", slow, extra=log_kw)
            if self._on_human_route is not None:
                try:
                    self._on_human_route(result)
                except Exception:  # noqa: BLE001 — never let a metrics callback break the call
                    _log.exception("on_human_route callback failed", extra=log_kw)
        elif result.verdict is Verdict.WARN:
            self._warns += 1
            _log.warning("turn over warn threshold", extra=log_kw)
        else:
            _log.info("turn within budget", extra=log_kw)

    # ── readouts (surfaced by /metrics) ────────────────────────────────────────

    def p95_ms(self) -> float:
        return _percentile(self._e2e, 95)

    def p50_ms(self) -> float:
        return _percentile(self._e2e, 50)

    def stage_p95_ms(self, stage: Stage) -> float:
        return _percentile(self._stage_samples[stage], 95)

    def within_budget(self) -> bool:
        """True when the windowed e2e p95 is at/under the constitutional ceiling."""
        return self.p95_ms() <= self._budget.e2e_p95_ms

    def snapshot(self) -> dict:
        return {
            "turns": self._turns,
            "warns": self._warns,
            "human_routes": self._human_routes,
            "e2e_p50_ms": round(self.p50_ms(), 1),
            "e2e_p95_ms": round(self.p95_ms(), 1),
            "e2e_p95_target_ms": self._budget.e2e_p95_ms,
            "within_budget": self.within_budget(),
            "stage_p95_ms": {s.value: round(self.stage_p95_ms(s), 1) for s in Stage},
        }


def _percentile(samples: Iterable[float], pct: int) -> float:
    data = sorted(samples)
    if not data:
        return 0.0
    if len(data) == 1:
        return data[0]
    # Nearest-rank.
    rank = max(1, (pct * len(data) + 99) // 100)  # ceil(pct/100 * n)
    return data[min(rank, len(data)) - 1]
