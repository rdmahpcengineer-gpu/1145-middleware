"""Local AWS-peer stub for SE-1 — used until the backend control plane exists (PROMPT step 3).

Implements ``Se1BridgeServicer``: for each FINAL caller utterance it streams back a canned
``ReplyText`` (echoing the text), and it acks every ``CallEvent``. This lets the whole edge —
Telnyx -> LiveKit -> STT -> SE-1 -> TTS -> latency budget — run end-to-end with no AWS.

It is a *stand-in for AgentCore*, so it is the one place that legitimately produces ReplyText. The
middleware itself never reasons; swap this target for the real backend by changing MW_SE1_TARGET.
"""

from __future__ import annotations

import asyncio
import os
from typing import AsyncIterator

from alchemist_contracts import se1, se1_grpc

from alchemist_middleware.logging import configure, get_logger

_log = get_logger("seam.session_bridge.echo_stub")


class EchoSe1Bridge(se1_grpc.Se1BridgeServicer):
    async def StreamUtterances(
        self, request_iterator: AsyncIterator[se1.Utterance], context
    ) -> AsyncIterator[se1.ReplyText]:
        seq = 0
        async for utt in request_iterator:
            if not utt.is_final:
                continue  # the agent acts on stable segments only
            seq += 1
            _log.info(
                "echo: utterance -> reply",
                extra={"tenant_id": utt.tenant_id, "call_id": utt.call_id, "seq": utt.seq},
            )
            yield se1.ReplyText(
                tenant_id=utt.tenant_id,
                call_id=utt.call_id,
                seq=seq,
                text=f"You said: {utt.text}",
                end_of_turn=True,
                barge_in_ok=True,
            )

    async def ReportCallEvent(self, request: se1.CallEvent, context) -> se1.CallEventAck:
        _log.info(
            "echo: call event",
            extra={"tenant_id": request.tenant_id, "call_id": request.call_id, "stage": int(request.type)},
        )
        return se1.CallEventAck(call_id=request.call_id, accepted=True)


async def serve(port: int) -> None:
    import grpc

    server = grpc.aio.server()
    se1_grpc.add_Se1BridgeServicer_to_server(EchoSe1Bridge(), server)
    server.add_insecure_port(f"[::]:{port}")
    await server.start()
    _log.info("SE-1 echo stub listening", extra={"stage": f"port {port}"})
    await server.wait_for_termination()


def main() -> None:
    configure(os.environ.get("MW_LOG_LEVEL", "INFO"))
    port = int(os.environ.get("MW_SE1_ECHO_PORT", "50551"))
    asyncio.run(serve(port))


if __name__ == "__main__":
    main()
