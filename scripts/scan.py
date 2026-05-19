#!/usr/bin/env python3
"""Cross-platform arbitrage scanner — Polymarket vs Kalshi.

Usage:
    python scripts/scan.py                          # top 5, human-readable
    python scripts/scan.py --json                   # full JSON output
    python scripts/scan.py --limit 20 --min-spread 1.5
"""

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass
from typing import Optional

from lib.polymarket import PolymarketClient
from lib.kalshi import KalshiClient
from lib.comparator import (
    match_events,
    calculate_spread,
    best_price_from_order_book,
    normalize_title,
)


@dataclass
class ArbOpportunity:
    pm_title: str
    kalshi_title: str
    similarity: float
    pm_price: float
    kalshi_price: float
    pm_token_id: str = ""
    kalshi_ticker: str = ""
    spread_pct: float = 0.0
    direction: str = ""
    actionable: bool = False
    pm_volume_24h: float = 0.0
    kalshi_volume_24h: float = 0.0
    settlement_risk: str = "unknown"


async def fetch_prices(
    pm_client: PolymarketClient,
    kalshi_client: KalshiClient,
    pairs: list[dict],
    use_order_books: bool = False,
) -> list[ArbOpportunity]:
    """Enrich matched pairs with live prices from both platforms."""
    opportunities: list[ArbOpportunity] = []

    for pair in pairs:
        pm = pair["pm"]
        ks = pair["kalshi"]

        # Extract base prices from market metadata
        pm_price: Optional[float] = None
        kalshi_price: Optional[float] = None

        # Polymarket: use outcomePrices if available (JSON-encoded string)
        raw_outcomes = pm.get("outcomes") or pm.get("outcomePrices")
        if isinstance(raw_outcomes, str):
            try:
                raw_outcomes = json.loads(raw_outcomes)
            except (json.JSONDecodeError, TypeError):
                raw_outcomes = None
        if isinstance(raw_outcomes, list) and len(raw_outcomes) >= 2:
            pm_price = float(raw_outcomes[0])

        # Also try token prices from clobTokenIds
        if pm_price is None:
            tokens = pm.get("clobTokenIds") or pm.get("tokens", [])
            if isinstance(tokens, list) and len(tokens) >= 2:
                try:
                    pm_price = float(tokens[0].get("price", 0)) if isinstance(tokens[0], dict) else None
                except Exception:
                    pm_price = None

        # Kalshi: yes_ask / yes_bid
        if isinstance(ks.get("yes_ask"), (int, float)):
            kalshi_price = float(ks["yes_ask"])
        elif isinstance(ks.get("yes_bid"), (int, float)):
            kalshi_price = float(ks["yes_bid"])
        elif isinstance(ks.get("last_price"), (int, float)):
            kalshi_price = float(ks["last_price"])

        if pm_price is None or kalshi_price is None:
            continue

        result = calculate_spread(pm_price, kalshi_price)
        if result is None:
            continue

        opportunities.append(ArbOpportunity(
            pm_title=pm.get("question") or pm.get("title", ""),
            kalshi_title=ks.get("title", ""),
            similarity=pair["similarity"],
            pm_price=result["pm_price"],
            kalshi_price=result["kalshi_price"],
            pm_token_id=str(pm.get("clobTokenIds", [""])[0] if pm.get("clobTokenIds") else pm.get("id", "")),
            kalshi_ticker=ks.get("ticker", ""),
            spread_pct=result["spread_pct"],
            direction=result["direction"],
            actionable=result["actionable"],
            pm_volume_24h=float(pm.get("volume24hr", pm.get("volume", 0)) or 0),
            kalshi_volume_24h=float(ks.get("volume", 0) or 0),
            settlement_risk="unverified — check settlement rules before trading",
        ))

    return opportunities


async def run_scan(
    limit: int = 100,
    min_spread: float = 0.0,
    top_n: int = 5,
) -> dict:
    """Execute a full arbitrage scan and return structured results."""
    pm_client = PolymarketClient()
    kalshi_client = KalshiClient()

    try:
        # Fetch markets from both platforms concurrently
        pm_markets, kalshi_markets = await asyncio.gather(
            pm_client.list_markets(limit=limit, volume_num_min=5000),
            kalshi_client.list_markets(limit=limit),
        )
    finally:
        await asyncio.gather(pm_client.close(), kalshi_client.close())

    # Handle Kalshi wrapper: the response may contain a "markets" key
    if isinstance(kalshi_markets, dict):
        kalshi_markets = kalshi_markets.get("markets", [])
    if not isinstance(kalshi_markets, list):
        kalshi_markets = []

    # Pair markets by fuzzy title matching
    pairs = match_events(pm_markets, kalshi_markets, threshold=0.55)

    # Enrich with prices (reuse clients for order books if needed)
    pm_client2 = PolymarketClient()
    kalshi_client2 = KalshiClient()
    try:
        opportunities = await fetch_prices(pm_client2, kalshi_client2, pairs)
    finally:
        await asyncio.gather(pm_client2.close(), kalshi_client2.close())

    # Filter and sort
    filtered = [o for o in opportunities if o.spread_pct >= min_spread]
    filtered.sort(key=lambda o: o.spread_pct, reverse=True)

    return {
        "total_markets_pm": len(pm_markets),
        "total_markets_kalshi": len(kalshi_markets),
        "pairs_matched": len(pairs),
        "opportunities_found": len(filtered),
        "top": [asdict_opportunity(o) for o in filtered[:top_n]],
        "all": [asdict_opportunity(o) for o in filtered],
    }


def asdict_opportunity(o: ArbOpportunity) -> dict:
    return {
        "pm_title": o.pm_title,
        "kalshi_title": o.kalshi_title,
        "similarity": o.similarity,
        "pm_price": o.pm_price,
        "kalshi_price": o.kalshi_price,
        "spread_pct": o.spread_pct,
        "direction": o.direction,
        "actionable": o.actionable,
        "pm_volume_24h": o.pm_volume_24h,
        "kalshi_volume_24h": o.kalshi_volume_24h,
        "settlement_risk": o.settlement_risk,
    }


def format_table(opportunities: list[dict]) -> str:
    """Render top opportunities as a readable table."""
    if not opportunities:
        return "No arbitrage opportunities found."

    lines = [
        "",
        f"{'#':<3} {'Spread %':<10} {'Direction':<35} {'PM $':<8} {'KS $':<8} {'Sim':<6} {'Event':<60}",
        f"{'--':<3} {'--------':<10} {'---------------------------------':<35} {'----':<8} {'----':<8} {'----':<6} {'-----':<60}",
    ]
    for i, o in enumerate(opportunities, 1):
        pm_title_short = o["pm_title"][:57] + "..." if len(o["pm_title"]) > 60 else o["pm_title"]
        lines.append(
            f"{i:<3} {o['spread_pct']:<10.2f} {o['direction']:<35} "
            f"{o['pm_price']:<8.4f} {o['kalshi_price']:<8.4f} "
            f"{o['similarity']:<6.2f} {pm_title_short:<60}"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan Polymarket and Kalshi for cross-platform arbitrage opportunities."
    )
    parser.add_argument(
        "--limit", type=int, default=100,
        help="Max markets to fetch from each platform (default: 100)",
    )
    parser.add_argument(
        "--min-spread", type=float, default=0.5,
        help="Minimum spread percentage to report (default: 0.5)",
    )
    parser.add_argument(
        "--top-n", type=int, default=5,
        help="Number of top opportunities to display (default: 5)",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output full results as JSON instead of human-readable table",
    )
    parser.add_argument(
        "--all", action="store_true", dest="show_all",
        help="Show all opportunities, not just top N",
    )
    args = parser.parse_args()

    try:
        results = asyncio.run(run_scan(
            limit=args.limit,
            min_spread=args.min_spread,
            top_n=args.top_n if not args.show_all else 999,
        ))
    except Exception as e:
        print(f"Scan failed: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(results, indent=2))
        return

    # Human-readable output
    print(f"\nScanned {results['total_markets_pm']} Polymarket + {results['total_markets_kalshi']} Kalshi markets")
    print(f"Matched {results['pairs_matched']} event pairs, found {results['opportunities_found']} opportunities")

    if args.show_all:
        print(format_table(results["all"]))
    else:
        print(format_table(results["top"]))
        if results["opportunities_found"] > args.top_n:
            print(f"  ... and {results['opportunities_found'] - args.top_n} more (use --all to see all)")

    print("\nSettlement risk warning: always verify each platform's settlement rules before trading.\n")


if __name__ == "__main__":
    main()
