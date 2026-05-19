"""Minimal Kalshi public API client — async, read-only."""

import asyncio
import time
from typing import Optional

import httpx

KALSHI_BASE = "https://trading-api.kalshi.com/trade-api/v2"


class KalshiClient:
    """Async client for Kalshi public markets and order books."""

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
        status: str = "open",
    ) -> list[dict]:
        """List active markets from Kalshi public API."""
        params: dict = {
            "limit": limit,
            "status": status,
        }
        await self._rate_limit()
        resp = await self._client.get(f"{KALSHI_BASE}/markets", params=params)
        resp.raise_for_status()
        data = resp.json()
        return data.get("markets", data) if isinstance(data, dict) else data

    async def get_order_book(self, ticker: str) -> dict:
        """Get order book for a Kalshi market ticker."""
        await self._rate_limit()
        resp = await self._client.get(f"{KALSHI_BASE}/markets/{ticker}/order_book")
        resp.raise_for_status()
        return resp.json()
