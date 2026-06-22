"""Latency budget — the product. Verifies classification, p95, and the human-route trip."""

from __future__ import annotations

from alchemist_middleware.config import LatencyBudget
from alchemist_middleware.latency.budget import BudgetTracker, Stage, Verdict


class FakeClock:
    """Deterministic monotonic clock advanced explicitly by the test."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance_ms(self, ms: float) -> None:
        self.t += ms / 1000.0


def _budget() -> LatencyBudget:
    return LatencyBudget()  # constitution defaults: warn 800, human-route 1200, e2e 740


def test_turn_within_budget_is_ok():
    clk = FakeClock()
    tracker = BudgetTracker(_budget(), clock=clk)
    timer = tracker.start_turn("t1", "c1", 1)
    with timer.stage(Stage.STT):
        clk.advance_ms(200)
    with timer.stage(Stage.SEAM):
        clk.advance_ms(300)
    with timer.stage(Stage.TTS):
        clk.advance_ms(150)
    result = timer.finish()
    assert result.verdict is Verdict.OK
    assert 640 <= result.e2e_ms <= 660


def test_warn_threshold():
    clk = FakeClock()
    tracker = BudgetTracker(_budget(), clock=clk)
    timer = tracker.start_turn("t1", "c1", 1)
    with timer.stage(Stage.STT):
        clk.advance_ms(400)
    with timer.stage(Stage.SEAM):
        clk.advance_ms(450)
    result = timer.finish()
    assert result.verdict is Verdict.WARN
    assert not result.should_route_human


def test_human_route_trip_invokes_callback():
    clk = FakeClock()
    routed = []
    tracker = BudgetTracker(_budget(), clock=clk, on_human_route=routed.append)
    timer = tracker.start_turn("t1", "c1", 7)
    with timer.stage(Stage.STT):
        clk.advance_ms(500)
    with timer.stage(Stage.SEAM):
        clk.advance_ms(500)
    with timer.stage(Stage.TTS):
        clk.advance_ms(400)  # 1400ms total > 1200
    result = timer.finish()
    assert result.verdict is Verdict.HUMAN_ROUTE
    assert result.should_route_human
    assert len(routed) == 1 and routed[0].call_id == "c1"


def test_over_budget_stages_attribution():
    clk = FakeClock()
    tracker = BudgetTracker(_budget(), clock=clk)
    timer = tracker.start_turn("t1", "c1", 1)
    with timer.stage(Stage.STT):
        clk.advance_ms(900)  # STT budget is 210 -> over
    with timer.stage(Stage.TTS):
        clk.advance_ms(50)
    result = timer.finish()
    over = result.over_budget_stages(_budget())
    assert Stage.STT in over and Stage.TTS not in over


def test_p95_and_within_budget():
    clk = FakeClock()
    tracker = BudgetTracker(_budget(), clock=clk)
    # 18 fast turns + 2 slow; nearest-rank p95 of 20 (rank 19) lands on a slow one.
    for i in range(18):
        timer = tracker.start_turn("t1", "c1", i)
        with timer.stage(Stage.STT):
            clk.advance_ms(500)
        timer.finish()
    for i in range(2):
        timer = tracker.start_turn("t1", "c1", 90 + i)
        with timer.stage(Stage.STT):
            clk.advance_ms(900)
        timer.finish()

    snap = tracker.snapshot()
    assert snap["turns"] == 20
    assert snap["e2e_p95_ms"] >= snap["e2e_p50_ms"]
    # p95 ~900 > 740 ceiling.
    assert tracker.within_budget() is False
