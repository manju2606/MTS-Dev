"""Minimal JSON-RPC client for NSE's hosted MCP servers (MCP streamable HTTP transport).

The browser cannot call these servers directly (their CORS policy only allows
nseindia.com origins), so the backend proxies every call.
"""

from __future__ import annotations

import asyncio
import itertools
import json
from typing import Any

import httpx
import structlog

log = structlog.get_logger()

BHAVCOPY_MCP_URL = "https://mcp.nseindia.in/bhavcopy/cm/mcp"
CMMKT_MCP_URL = "https://mcp.nseindia.in/cmmkt/mcp"

_PROTOCOL_VERSION = "2025-03-26"


class NseMcpError(RuntimeError):
    """Raised when an NSE MCP server is unreachable or returns a tool error."""


class NseMcpClient:
    def __init__(self, url: str, timeout: float = 20.0) -> None:
        self._url = url
        self._http = httpx.AsyncClient(timeout=timeout)
        self._session_id: str | None = None
        self._session_lock = asyncio.Lock()
        self._ids = itertools.count(1)

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            headers["mcp-session-id"] = self._session_id
        return headers

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        res = await self._http.post(self._url, headers=self._headers(), json=payload)
        res.raise_for_status()
        sid = res.headers.get("mcp-session-id")
        if sid:
            self._session_id = sid
        if not res.content:
            return None
        if "text/event-stream" in res.headers.get("content-type", ""):
            data = "".join(
                line[5:].strip() for line in res.text.splitlines() if line.startswith("data:")
            )
            return json.loads(data) if data else None
        return res.json()

    async def _ensure_session(self) -> None:
        if self._session_id:
            return
        async with self._session_lock:
            if self._session_id:
                return
            init = await self._post(
                {
                    "jsonrpc": "2.0",
                    "id": next(self._ids),
                    "method": "initialize",
                    "params": {
                        "protocolVersion": _PROTOCOL_VERSION,
                        "capabilities": {},
                        "clientInfo": {"name": "mts-dashboard", "version": "1.0"},
                    },
                }
            )
            if not init or "error" in init:
                raise NseMcpError(f"initialize failed: {init}")
            await self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    async def _call_once(self, name: str, arguments: dict[str, Any]) -> Any:
        await self._ensure_session()
        resp = await self._post(
            {
                "jsonrpc": "2.0",
                "id": next(self._ids),
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }
        )
        if not resp:
            raise NseMcpError(f"{name}: empty response")
        if "error" in resp:
            raise NseMcpError(f"{name}: {resp['error']}")
        result = resp.get("result", {})
        text = "\n".join(
            c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"
        )
        if result.get("isError"):
            raise NseMcpError(f"{name}: {text[:300]}")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise NseMcpError(f"{name}: non-JSON payload: {text[:200]}") from exc
        if isinstance(data, dict) and data.get("error"):
            raise NseMcpError(f"{name}: {data['error']}")
        return data

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        """Call an MCP tool and return its JSON payload.

        Retries once with a fresh session if the server rejects a stale session id.
        """
        try:
            return await self._call_once(name, arguments)
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            if code in (403, 429):
                # NSE throttles bursts of requests: back off and retry before giving up.
                for wait in (3, 8):
                    await asyncio.sleep(wait)
                    try:
                        return await self._call_once(name, arguments)
                    except httpx.HTTPStatusError as again:
                        if again.response.status_code not in (403, 429):
                            raise NseMcpError(
                                f"{name}: HTTP {again.response.status_code}"
                            ) from again
                raise NseMcpError(f"{name}: HTTP {code} (rate-limited after retries)") from exc
            if code not in (400, 404):
                raise NseMcpError(f"{name}: HTTP {code}") from exc
            self._session_id = None
            return await self._call_once(name, arguments)
        except httpx.HTTPError as exc:
            raise NseMcpError(f"{name}: transport error: {exc}") from exc


bhavcopy_client = NseMcpClient(BHAVCOPY_MCP_URL)
cmmkt_client = NseMcpClient(CMMKT_MCP_URL)
