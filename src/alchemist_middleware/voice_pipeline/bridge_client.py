"""VP-2 — the thin bridge client. Moves audio + text; holds NO reasoning (constitution).

It is the join between the media pipeline and the SE-1 session:

    caller audio --(TX-3 edge)--> STT(VP-1) --> se1.Utterance --[SE-1 up]--> AWS
    AWS --[SE-1 down]--> se1.ReplyText --> TTS(VP-3) --> room audio

Every turn is timed against the latency budget. On low ASR confidence or a turn that blows the
human-route threshold, it raises the handoff flag rather than guessing (se1-session-bridge skill).
The reasoning — what to say — is entirely AWS's; this client only carries bytes and text.
"""

from __future__ import annotations

from typing import AsyncIterator, Awaitable, Callable, Protocol

from alchemist_contracts import se1

from alchemist_middleware.latency.budget import BudgetTracker, Stage
from alchemist_middleware.logging import get_logger
from alchemist_middleware.voice_pipeline.stt.base import SttAdapter, SttResult
from alchemist_middleware.voice_pipeline.tts.base import TtsAdapter, TtsChunk

_log = get_logger("voice_pipeline.bridge_client")

# Confidence below this is treated as "don't guess" -> signal human-route.
MIN_ASR_CONFIDENCE = 0.4


class Se1Session(Protocol):
    """The SE-1 session surface VP-2 depends on (implemented in seam.session_bridge).

    Thin and one-way-per-direction: push utterances/events up, async-iterate reply-text down.
    No AppSync, by construction — the session only speaks the SE-1 wire.
    """

    async def send_utterance(self, utt: se1.Utterance) -> None: ...
    async def send_event(self, event: se1.CallEvent) -> None: ...
    def replies(self) -> AsyncIterator[se1.ReplyText]: ...


class BridgeClient:
    def __init__(
        self,
        *,
        tenant_id: str,
        call_id: str,
        session: Se1Session,
        stt: SttAdapter,
        tts: TtsAdapter,
        budget: BudgetTracker,
        play_audio: Callable[[TtsChunk], Awaitable[None]],
        signal_human_route: Callable[[str], Awaitable[None]],
        default_voice: str | None = None,
    ) -> None:
        self.tenant_id = tenant_id
        self.call_id = call_id
        self._session = session
        self._stt = stt
        self._tts = tts
        self._budget = budget
        self._play_audio = play_audio
        self._signal_human_route = signal_human_route
        self._default_voice = default_voice
        self._utt_seq = 0

    # ── upstream: STT results -> SE-1 utterances ───────────────────────────────

    async def pump_stt(self, results: AsyncIterator[SttResult]) -> None:
        """Translate STT chunks into SE-1 ``Utterance`` and stream them up the seam."""
        async for r in results:
            self._utt_seq += 1
            utt = se1.Utterance(
                tenant_id=self.tenant_id,
                call_id=self.call_id,
                seq=self._utt_seq,
                text=r.text,
                is_final=r.is_final,
            )
            if r.confidence is not None:
                utt.confidence = r.confidence
            if r.lang:
                utt.lang = r.lang
            await self._session.send_utterance(utt)

            # Low-confidence final -> don't guess; raise the handoff path.
            if r.is_final and r.confidence is not None and r.confidence < MIN_ASR_CONFIDENCE:
                _log.warning(
                    "low ASR confidence; signalling human route",
                    extra={"tenant_id": self.tenant_id, "call_id": self.call_id},
                )
                await self._signal_human_route("low_asr_confidence")

    # ── downstream: SE-1 reply-text -> TTS -> room audio ───────────────────────

    async def pump_replies(self) -> None:
        """Consume reply-text from the seam, synthesize, and play into the room. Times the TTS leg
        and the per-turn e2e against the budget; trips human-route on a blown turn."""
        async for reply in self._session.replies():
            timer = self._budget.start_turn(self.tenant_id, self.call_id, reply.seq)
            voice = reply.voice or self._default_voice
            with timer.stage(Stage.TTS):
                async for chunk in self._tts.synthesize(reply.text, voice=voice):
                    await self._play_audio(chunk)
            if reply.end_of_turn:
                result = timer.finish()
                if result.should_route_human:
                    await self._signal_human_route("e2e_over_budget")
