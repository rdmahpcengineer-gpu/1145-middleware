"""SE-1 — the session bridge. One bidirectional gRPC stream per call, correlated by
(tenant_id, call_id).

Up:    caller ``Utterance`` chunks stream to AWS (AgentCore) over ``StreamUtterances``.
Down:  agent ``ReplyText`` chunks stream back and are iterated by the pipeline (VP-2 -> TTS).
Aside: ``CallEvent`` lifecycle/control events go over the unary ``ReportCallEvent``.

This object implements the ``Se1Session`` surface VP-2 depends on. It speaks ONLY the SE-1 wire —
there is deliberately no AppSync client here or anywhere in this package (one-way rule).

The gRPC ``Se1BridgeStub`` is injectable so tests (and the local echo stub) can drive the session
without a network. The wire shapes come from ``alchemist_contracts`` — never hand-declared.
"""

from __future__ import annotations

import asyncio
from typing import AsyncIterator

from alchemist_contracts import se1

from alchemist_middleware.logging import get_logger

_log = get_logger("seam.session_bridge")

# Sentinel to close the outbound request stream cleanly.
_CLOSE = object()


class Se1SessionBridge:
    def __init__(
        self,
        *,
        tenant_id: str,
        call_id: str,
        target: str = "localhost:50551",
        tls: bool = False,
        stub=None,
        channel=None,
    ) -> None:
        if not tenant_id or not call_id:
            raise ValueError("SE-1 session requires tenant_id + call_id (correlation keys)")
        self.tenant_id = tenant_id
        self.call_id = call_id
        self._target = target
        self._tls = tls
        self._stub = stub
        self._channel = channel
        self._out: asyncio.Queue = asyncio.Queue()
        self._call = None
        self._open = False

    async def open(self) -> None:
        """Open the channel (if not injected) and start the bidirectional utterance stream."""
        if self._open:
            return
        if self._stub is None:
            import grpc  # imported lazily so non-seam code/tests don't need grpc
            from alchemist_contracts import se1_grpc

            if se1_grpc is None:  # pragma: no cover
                raise RuntimeError("grpcio not installed: cannot open SE-1 session")
            if self._channel is None:
                if self._tls:
                    self._channel = grpc.aio.secure_channel(
                        self._target, grpc.ssl_channel_credentials()
                    )
                else:
                    self._channel = grpc.aio.insecure_channel(self._target)
            self._stub = se1_grpc.Se1BridgeStub(self._channel)

        self._call = self._stub.StreamUtterances(self._request_iter())
        self._open = True
        _log.info(
            "SE-1 session opened",
            extra={"tenant_id": self.tenant_id, "call_id": self.call_id, "stage": "SE-1"},
        )

    async def _request_iter(self) -> AsyncIterator[se1.Utterance]:
        while True:
            item = await self._out.get()
            if item is _CLOSE:
                return
            yield item

    # ── Se1Session surface ─────────────────────────────────────────────────────

    async def send_utterance(self, utt: se1.Utterance) -> None:
        if not self._open:
            await self.open()
        await self._out.put(utt)

    async def send_event(self, event: se1.CallEvent) -> se1.CallEventAck:
        """Report a lifecycle/control event up the seam (unary). Used for STARTED/ANSWERED/ENDED/
        BARGE_IN/ESCALATION so the backend can drive the live feed."""
        if self._stub is None:
            await self.open()
        ack = await self._stub.ReportCallEvent(event)
        return ack

    async def replies(self) -> AsyncIterator[se1.ReplyText]:
        """Iterate agent reply-text streaming down from AWS. Hand each chunk straight to TTS."""
        if not self._open:
            await self.open()
        async for reply in self._call:  # type: ignore[union-attr]
            yield reply

    async def close(self) -> None:
        if not self._open:
            return
        await self._out.put(_CLOSE)
        self._open = False
        if self._channel is not None:
            try:
                await self._channel.close()
            except Exception:  # noqa: BLE001
                pass
        _log.info(
            "SE-1 session closed",
            extra={"tenant_id": self.tenant_id, "call_id": self.call_id},
        )
