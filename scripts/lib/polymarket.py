"""Minimal Polymarket Gamma API client — async, read-only."""

import asyncio
import time
from typing import Optional

import httpx

GAMMA_BASE = "https://gamma-api.polymarket.com"
CLOB_BASE = "https://clob.polymarket.com"


class PolymarketClient:
    """Async client for Polymarket Gamma API (markets) and CLOB (order books)."""

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_keepalive_connections=5),
        )
        self._last_call = 0.0
        self._min_interval = 0.60

    async def _rate_limit(self) -> None:
        now = time.monotonic()
        wait = self._last_call + self._min_interval - now
        if wait > 0:
            await asyncio.sleep(wait)
        self._last_call = time.monotonic()

    async def close(self) -> None:
        await self._client.aclose()

    async def list_markets(
        self,
        limit: int = 100,
        tag_id: Optional[int] = None,
        volume_num_min: Optional[float] = None,
    ) -> list[dict]:
        """List active markets sorted by 24h volume."""
        params: dict = {
            "limit": limit,
            "closed": "false",
            "order": "volume24hr",
            "ascending": "false",
        }
        if tag_id is not None:
            params["tag_id"] = tag_id
        if volume_num_min is not None:
            params["volume_num_min"] = volume_num_min

        await self._rate_limit()
        resp = await self._client.get(f"{GAMMA_BASE}/markets", params=params)
        resp.raise_for_status()
        return resp.json()

    async def get_order_book(self, token_id: str) -> dict:
        """Get order book for a specific outcome token."""
        await self._rate_limit()
        resp = await self._client.get(f"{CLOB_BASE}/book", params={"token_id": token_id})
        resp.raise_for_status()
        return resp.json()
