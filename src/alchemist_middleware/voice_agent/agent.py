"""LK-3 — turn-taking + barge-in. VAD-driven floor control, no reasoning.

The agent owns *who holds the floor*, not *what is said*. It consumes VAD decisions (from the TX-3
edge) and the TTS playback state, and decides: caller is speaking -> capture; caller went silent
past the endpoint -> close the turn and let STT finalize; caller speaks while the agent is talking
-> barge-in (stop TTS, yield the floor, emit a BARGE_IN seam event).

Tuned to the latency budget: a short endpoint silence keeps turns snappy; barge-in is immediate.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from alchemist_contracts import se1

from alchemist_middleware.logging import get_logger

_log = get_logger("voice_agent.agent")


class Floor(str, Enum):
    CALLER = "caller"   # capturing caller audio
    AGENT = "agent"     # agent speaking (TTS playing)
    IDLE = "idle"


@dataclass
class TurnDecision:
    end_of_caller_turn: bool = False   # endpoint reached -> finalize STT / send utterance up
    barge_in: bool = False             # caller interrupted agent -> stop TTS, yield floor


class TurnTaker:
    """Floor-control state machine. One per call.

    ``endpoint_silence_ms`` is how long of a VAD-silence closes the caller's turn. ``barge_in_rms``
    requires confident speech to interrupt the agent (avoids false barge-in on echo/noise).
    """

    def __init__(self, endpoint_silence_ms: int = 300, frame_ms: int = 20) -> None:
        self._endpoint_silence_ms = endpoint_silence_ms
        self._frame_ms = frame_ms
        self._floor = Floor.IDLE
        self._silence_ms = 0
        self._heard_speech = False

    @property
    def floor(self) -> Floor:
        return self._floor

    def agent_started_speaking(self) -> None:
        self._floor = Floor.AGENT

    def agent_finished_speaking(self) -> None:
        self._floor = Floor.IDLE
        self._silence_ms = 0
        self._heard_speech = False

    def on_vad(self, is_speech: bool, speech_prob: float = 1.0) -> TurnDecision:
        """Feed one frame's VAD decision; get a floor-control verdict."""
        # Caller speaks while the agent holds the floor -> barge-in.
        if self._floor is Floor.AGENT:
            if is_speech and speech_prob >= 0.6:
                _log.info("barge-in detected", extra={"stage": "LK-3"})
                self._floor = Floor.CALLER
                self._silence_ms = 0
                self._heard_speech = True
                return TurnDecision(barge_in=True)
            return TurnDecision()

        # Otherwise we're capturing the caller.
        if is_speech:
            self._floor = Floor.CALLER
            self._heard_speech = True
            self._silence_ms = 0
            return TurnDecision()

        # Silence: only meaningful once the caller has actually spoken this turn.
        if self._heard_speech:
            self._silence_ms += self._frame_ms
            if self._silence_ms >= self._endpoint_silence_ms:
                self._heard_speech = False
                self._silence_ms = 0
                self._floor = Floor.IDLE
                return TurnDecision(end_of_caller_turn=True)
        return TurnDecision()

    @staticmethod
    def barge_in_event(tenant_id: str, call_id: str) -> se1.CallEvent:
        """Build the SE-1 BARGE_IN event to report up the seam."""
        ev = se1.CallEvent(
            tenant_id=tenant_id, call_id=call_id, type=se1.CALL_EVENT_TYPE_BARGE_IN
        )
        return ev
