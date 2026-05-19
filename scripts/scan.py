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
)


# Settlement rule divergence patterns (mirrors cross-market-arb)
SETTLEMENT_PATTERNS: list[dict] = [
    {"keywords": ["government shutdown", "shutdown", "spending bill"], "risk": "high",
     "warning": "Platforms disagree on shutdown definition: PM uses 'OPM issues shutdown memo', Kalshi requires 'actual shutdown >24 hours'."},
    {"keywords": ["ceasefire", "peace deal", "peace agreement"], "risk": "high",
     "warning": "Temporary ceasefire vs permanent peace vs cessation of hostilities are different outcomes across platforms."},
    {"keywords": ["recession", "economic contraction", "gdp"], "risk": "medium",
     "warning": "NBER declaration timing vs technical definition (2Q GDP) can differ by months."},
    {"keywords": ["layoff", "layoffs", "job cuts"], "risk": "medium",
     "warning": "Counting methodology varies: announced vs executed, contractors vs full-time."},
    {"keywords": ["election", "primary", "nominee", "president"], "risk": "medium",
     "warning": "Resolution sources may differ (AP call vs certified results)."},
]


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
    settlement_risk: str = ""


def _check_settlement_risk(pm_title: str, kalshi_title: str) -> tuple[str, str]:
    """Check for known settlement rule divergence patterns."""
    combined = f"{pm_title} {kalshi_title}".lower()
    for pat in SETTLEMENT_PATTERNS:
        if any(kw in combined for kw in pat["keywords"]):
            return pat["risk"], pat["warning"]
    return "low", ""


def _parse_pm_price(market: dict) -> Optional[float]:
    """Extract Polymarket YES price from outcomePrices or outcome field."""
    raw = market.get("outcomePrices") or market.get("outcomes")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            raw = None
    if isinstance(raw, list) and len(raw) >= 1:
        try:
            price = float(raw[0])
            if 0 < price < 1:
                return price
        except (ValueError, TypeError):
            pass
    return None


def _parse_km_price(market: dict) -> Optional[float]:
    """Extract Kalshi YES price: order book fields first, then last_price_dollars."""
    yes_bid = market.get("yes_bid")
    yes_ask = market.get("yes_ask")
    bid = float(yes_bid) if yes_bid is not None else None
    ask = float(yes_ask) if yes_ask is not None else None
    if bid and ask and 0 < bid < 1 and 0 < ask < 1:
        return round((bid + ask) / 2, 4)
    if bid and 0 < bid < 1:
        return bid
    lpd = market.get("last_price_dollars")
    if lpd is not None:
        try:
            price = float(lpd)
            if 0 < price < 1:
                return price
        except (ValueError, TypeError):
            pass
    return None
    if ask and 0 < ask < 1:
        return ask
    return None


async def fetch_prices(pairs: list[dict]) -> list[ArbOpportunity]:
    """Enrich matched pairs with prices from market metadata."""
    opportunities: list[ArbOpportunity] = []
    for pair in pairs:
        pm = pair["pm"]
        ks = pair["kalshi"]

        pm_price = _parse_pm_price(pm)
        km_price = _parse_km_price(ks)

        if pm_price is None or km_price is None:
            continue

        result = calculate_spread(pm_price, km_price)
        if result is None:
            continue

        risk_level, risk_warning = _check_settlement_risk(
            pm.get("question", pm.get("title", "")),
            ks.get("title", ""),
        )
        risk_label = f"[{risk_level}] {risk_warning}" if risk_warning else "none detected"

        opportunities.append(ArbOpportunity(
            pm_title=pm.get("question") or pm.get("title", ""),
            kalshi_title=ks.get("title", ""),
            similarity=pair["similarity"],
            pm_price=result["pm_price"],
            kalshi_price=result["kalshi_price"],
            pm_token_id=str(pm.get("id", "")),
            kalshi_ticker=ks.get("ticker", ""),
            spread_pct=result["spread_pct"],
            direction=result["direction"],
            actionable=result["actionable"],
            pm_volume_24h=float(pm.get("volume24hr", pm.get("volume", 0)) or 0),
            kalshi_volume_24h=float(ks.get("volume", 0) or 0),
            settlement_risk=risk_label,
        ))
    return opportunities


async def run_scan(limit: int = 100, min_spread: float = 0.0, top_n: int = 5) -> dict:
    """Execute a full arbitrage scan and return structured results."""
    pm_client = PolymarketClient()
    kalshi_client = KalshiClient()

    try:
        pm_markets, kalshi_markets = await asyncio.gather(
            pm_client.list_markets(limit=limit, volume_num_min=5000),
            kalshi_client.list_markets(limit=limit),
        )
    finally:
        await asyncio.gather(pm_client.close(), kalshi_client.close())

    if isinstance(kalshi_markets, dict):
        kalshi_markets = kalshi_markets.get("markets", [])
    if not isinstance(kalshi_markets, list):
        kalshi_markets = []

    pairs = match_events(pm_markets, kalshi_markets, threshold=0.55)
    opportunities = await fetch_prices(pairs)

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
        pm_short = o["pm_title"][:57] + "..." if len(o["pm_title"]) > 60 else o["pm_title"]
        lines.append(
            f"{i:<3} {o['spread_pct']:<10.2f} {o['direction']:<35} "
            f"{o['pm_price']:<8.4f} {o['kalshi_price']:<8.4f} "
            f"{o['similarity']:<6.2f} {pm_short:<60}"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan Polymarket and Kalshi for cross-platform arbitrage opportunities."
    )
    parser.add_argument("--limit", type=int, default=100, help="Max markets to fetch per platform")
    parser.add_argument("--min-spread", type=float, default=0.5, help="Minimum spread %% to report")
    parser.add_argument("--top-n", type=int, default=5, help="Number of top opportunities to display")
    parser.add_argument("--json", action="store_true", help="Output full results as JSON")
    parser.add_argument("--all", action="store_true", dest="show_all", help="Show all opportunities")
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
