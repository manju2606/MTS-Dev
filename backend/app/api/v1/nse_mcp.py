"""NSE MCP dashboard API — proxies NSE's hosted MCP servers and returns horizon trade screens."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser
from app.services import nse_mcp_service

router = APIRouter(prefix="/nse-mcp", tags=["nse-mcp"])

_SYMBOL_RE = re.compile(r"^[A-Z0-9&\-]{1,20}$")


@router.get("/dashboard")
async def get_dashboard(_: CurrentUser) -> dict:
    return await nse_mcp_service.get_dashboard_status()


@router.get("/stocks/{symbol}")
async def get_stock(symbol: str, _: CurrentUser) -> dict:
    sym = symbol.strip().upper()
    if not _SYMBOL_RE.match(sym):
        raise HTTPException(status_code=422, detail="Invalid NSE symbol")
    return await nse_mcp_service.stock_detail(sym)
