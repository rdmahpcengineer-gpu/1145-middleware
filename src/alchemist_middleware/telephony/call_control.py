"""TX-1 — Telnyx Call Control.

MCP-first: every provisioning / call-control action goes through the Telnyx MCP
(``list_api_endpoints`` -> ``get_api_endpoint_schema`` -> ``invoke_api_endpoint``), so we never
hand-roll API shapes (constitution + telnyx-telephony skill). This module is a thin typed wrapper
over an injected MCP invoker so call logic stays testable and transport-agnostic.

Commands here move the call (answer / hangup / transfer / gather DTMF / start recording). No
reasoning — the agent's decisions arrive as ReplyText over SE-1 and are realized as media.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Protocol

from alchemist_middleware.logging import get_logger

_log = get_logger("telephony.call_control")

# An MCP invoker: (endpoint_name, payload) -> response. In prod this wraps the Telnyx MCP tool
# `invoke_api_endpoint`. Async so it composes with the rest of the edge.
McpInvoker = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class CallController(Protocol):
    async def answer(self, call_control_id: str, *, client_state: str | None = None) -> None: ...
    async def hangup(self, call_control_id: str) -> None: ...
    async def transfer(self, call_control_id: str, *, to: str) -> None: ...
    async def start_recording(self, call_control_id: str, *, channels: str = "dual") -> None: ...


class TelnyxCallControl:
    """Call Control via the Telnyx MCP. Endpoint names match Telnyx Call Control v2 actions."""

    def __init__(self, invoke: McpInvoker) -> None:
        self._invoke = invoke

    async def answer(self, call_control_id: str, *, client_state: str | None = None) -> None:
        payload: dict[str, Any] = {"call_control_id": call_control_id}
        if client_state is not None:
            # client_state round-trips on subsequent webhooks; we use it to carry tenant+call ids.
            payload["client_state"] = client_state
        await self._invoke("call_control_answer", payload)
        _log.info("answered call", extra={"call_id": call_control_id})

    async def hangup(self, call_control_id: str) -> None:
        await self._invoke("call_control_hangup", {"call_control_id": call_control_id})

    async def transfer(self, call_control_id: str, *, to: str) -> None:
        # Human-route path: bridge the caller to a live agent / queue.
        await self._invoke("call_control_transfer", {"call_control_id": call_control_id, "to": to})
        _log.info("transferred call (human route)", extra={"call_id": call_control_id})

    async def start_recording(self, call_control_id: str, *, channels: str = "dual") -> None:
        await self._invoke(
            "call_control_record_start",
            {"call_control_id": call_control_id, "channels": channels, "format": "mp3"},
        )
