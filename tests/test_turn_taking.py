"""LK-3 — floor control: endpointing and barge-in."""

from __future__ import annotations

from alchemist_middleware.voice_agent.agent import Floor, TurnTaker


def test_endpoint_closes_caller_turn_after_silence():
    tt = TurnTaker(endpoint_silence_ms=300, frame_ms=20)
    # Caller speaks for a few frames.
    for _ in range(5):
        d = tt.on_vad(is_speech=True)
        assert not d.end_of_caller_turn
    assert tt.floor is Floor.CALLER
    # Then 300ms of silence (15 frames) endpoints the turn — exactly once.
    ends = [tt.on_vad(is_speech=False).end_of_caller_turn for _ in range(15)]
    assert ends.count(True) == 1
    assert tt.floor is Floor.IDLE


def test_barge_in_while_agent_speaks():
    tt = TurnTaker()
    tt.agent_started_speaking()
    assert tt.floor is Floor.AGENT
    d = tt.on_vad(is_speech=True, speech_prob=0.9)
    assert d.barge_in
    assert tt.floor is Floor.CALLER


def test_low_confidence_speech_does_not_barge_in():
    tt = TurnTaker()
    tt.agent_started_speaking()
    d = tt.on_vad(is_speech=True, speech_prob=0.3)  # echo/noise, not confident speech
    assert not d.barge_in
    assert tt.floor is Floor.AGENT
