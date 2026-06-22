"""SE-1 session bridge + VP-2 bridge client, driven by an in-process fake stub (no network).

Proves the seam carries utterances up and reply-text down, and that the thin client translates
STT->Utterance and ReplyText->TTS without any reasoning or AppSync.
"""

from __future__ import annotations

from typing import AsyncIterator


from alchemist_contracts import se1

from alchemist_middleware.config import LatencyBudget
from alchemist_middleware.latency.budget import BudgetTracker
from alchemist_middleware.voice_pipeline.bridge_client import BridgeClient
from alchemist_middleware.voice_pipeline.stt.base import SttResult
from alchemist_middleware.voice_pipeline.tts.mock import MockTts
from alchemist_middleware.seam.session_bridge import Se1SessionBridge


class FakeStub:
    """Mimics ``Se1BridgeStub``: echoes each FINAL utterance back as ReplyText; acks events."""

    def __init__(self) -> None:
        self.events: list[se1.CallEvent] = []
        self.utterances: list[se1.Utterance] = []

    def StreamUtterances(self, request_iter: AsyncIterator[se1.Utterance]):
        async def _gen():
            seq = 0
            async for utt in request_iter:
                self.utterances.append(utt)
                if not utt.is_final:
                    continue
                seq += 1
                yield se1.ReplyText(
                    tenant_id=utt.tenant_id,
                    call_id=utt.call_id,
                    seq=seq,
                    text=f"You said: {utt.text}",
                    end_of_turn=True,
                )

        return _gen()

    async def ReportCallEvent(self, event: se1.CallEvent) -> se1.CallEventAck:
        self.events.append(event)
        return se1.CallEventAck(call_id=event.call_id, accepted=True)


async def test_seam_round_trips_utterance_to_reply():
    stub = FakeStub()
    session = Se1SessionBridge(tenant_id="acme", call_id="c1", stub=stub)
    await session.open()

    await session.send_utterance(
        se1.Utterance(tenant_id="acme", call_id="c1", seq=1, text="hello", is_final=True)
    )
    await session.send_utterance(
        se1.Utterance(tenant_id="acme", call_id="c1", seq=2, text="world", is_final=True)
    )

    replies = []
    async for r in session.replies():
        replies.append(r)
        if len(replies) == 2:
            break
    assert [r.text for r in replies] == ["You said: hello", "You said: world"]


async def test_send_event_acked():
    stub = FakeStub()
    session = Se1SessionBridge(tenant_id="acme", call_id="c1", stub=stub)
    await session.open()
    ack = await session.send_event(
        se1.CallEvent(tenant_id="acme", call_id="c1", type=se1.CALL_EVENT_TYPE_STARTED)
    )
    assert ack.accepted and ack.call_id == "c1"
    assert stub.events[0].type == se1.CALL_EVENT_TYPE_STARTED


async def test_bridge_client_pumps_stt_and_replies():
    stub = FakeStub()
    session = Se1SessionBridge(tenant_id="acme", call_id="c1", stub=stub)
    await session.open()

    played: list[bytes] = []
    routed: list[str] = []

    async def play(chunk):
        played.append(chunk.pcm)

    async def signal_human_route(reason: str):
        routed.append(reason)

    client = BridgeClient(
        tenant_id="acme",
        call_id="c1",
        session=session,
        stt=MockTts(),  # unused here; pump_stt is fed explicitly
        tts=MockTts(),
        budget=BudgetTracker(LatencyBudget()),
        play_audio=play,
        signal_human_route=signal_human_route,
    )

    async def stt_results() -> AsyncIterator[SttResult]:
        yield SttResult(text="book a table", is_final=True, confidence=0.95, lang="en-US")

    await client.pump_stt(stt_results())

    # Draining a reply pulls the queued utterance through the (fake) stub stream.
    replies = session.replies()
    reply = await replies.__anext__()
    assert stub.utterances[0].text == "book a table"
    assert reply.text == "You said: book a table"
    assert routed == []  # confident ASR, within budget -> no handoff


async def test_low_confidence_triggers_human_route():
    stub = FakeStub()
    session = Se1SessionBridge(tenant_id="acme", call_id="c1", stub=stub)
    await session.open()
    routed: list[str] = []

    client = BridgeClient(
        tenant_id="acme",
        call_id="c1",
        session=session,
        stt=MockTts(),
        tts=MockTts(),
        budget=BudgetTracker(LatencyBudget()),
        play_audio=lambda c: _noop(),
        signal_human_route=lambda reason: _collect(routed, reason),
    )

    async def stt_results() -> AsyncIterator[SttResult]:
        yield SttResult(text="???", is_final=True, confidence=0.1)

    await client.pump_stt(stt_results())
    assert routed == ["low_asr_confidence"]


async def _noop():
    return None


async def _collect(bucket, value):
    bucket.append(value)
