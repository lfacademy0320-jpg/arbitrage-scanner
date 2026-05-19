"""Fuzzy title matching and cross-platform spread calculation."""

import re
from difflib import SequenceMatcher

# Common prefix patterns to strip for cleaner matching
_TITLE_STRIP_PATTERNS = [
    re.compile(r"^Will\s+", re.IGNORECASE),
    re.compile(r"^Is\s+", re.IGNORECASE),
    re.compile(r"^Are\s+", re.IGNORECASE),
    re.compile(r"^Does\s+", re.IGNORECASE),
    re.compile(r"^Do\s+", re.IGNORECASE),
    re.compile(r"^Has\s+", re.IGNORECASE),
    re.compile(r"^Can\s+", re.IGNORECASE),
    re.compile(r"^Should\s+", re.IGNORECASE),
    re.compile(r"^The\s+", re.IGNORECASE),
    re.compile(r"^A\s+", re.IGNORECASE),
]

_PUNCTUATION = re.compile(r"[^\w\s]")


def normalize_title(title: str) -> str:
    """Normalize a market title for fuzzy matching.

    Strips common prefix words, punctuation, and extra whitespace,
    then lowercases. This makes the SequenceMatcher comparison
    focus on core topic words rather than boilerplate prefixes.
    """
    t = title.strip()
    for pattern in _TITLE_STRIP_PATTERNS:
        t = pattern.sub("", t)
    t = _PUNCTUATION.sub("", t)
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t


def similarity(a: str, b: str) -> float:
    """Return SequenceMatcher ratio between two normalized titles."""
    return SequenceMatcher(None, normalize_title(a), normalize_title(b)).ratio()


def match_events(
    pm_markets: list[dict],
    kalshi_markets: list[dict],
    threshold: float = 0.55,
) -> list[dict]:
    """Pair Polymarket and Kalshi markets by fuzzy title matching.

    Each Polymarket market is compared to every Kalshi market.
    The best match above *threshold* is kept.  Returns a list of
    dicts with keys ``pm``, ``kalshi``, and ``similarity``.
    """
    # Extract title fields — Polymarket uses "question", Kalshi uses "title"
    kalshi_pool = list(kalshi_markets)
    used_kalshi: set[int] = set()
    pairs: list[dict] = []

    for pm in pm_markets:
        pm_title = pm.get("question") or pm.get("title", "")
        if not pm_title:
            continue

        best_score = 0.0
        best_kalshi: dict | None = None
        best_idx = -1

        for i, ks in enumerate(kalshi_pool):
            if i in used_kalshi:
                continue
            ks_title = ks.get("title", "")
            if not ks_title:
                continue
            score = similarity(pm_title, ks_title)
            if score > best_score:
                best_score = score
                best_kalshi = ks
                best_idx = i

        if best_score >= threshold and best_kalshi is not None:
            used_kalshi.add(best_idx)
            pairs.append({
                "pm": pm,
                "kalshi": best_kalshi,
                "similarity": round(best_score, 4),
            })

    return pairs


def calculate_spread(
    pm_price: float,
    kalshi_price: float,
    min_spread_pct: float = 0.0,
) -> dict | None:
    """Calculate the spread between two platform prices.

    Returns a dict with ``spread_pct``, ``direction``, and
    ``actionable``, or ``None`` if the spread is below the minimum.
    ``direction`` is "Buy Kalshi / Sell Polymarket" when Polymarket
    is higher, and the reverse when Kalshi is higher.
    """
    if pm_price <= 0 or kalshi_price <= 0:
        return None
    if pm_price >= 1 or kalshi_price >= 1:
        return None

    higher = max(pm_price, kalshi_price)
    lower = min(pm_price, kalshi_price)
    spread_pct = round((higher - lower) / lower * 100, 2)

    if spread_pct < min_spread_pct:
        return None

    if pm_price > kalshi_price:
        direction = "Buy Kalshi / Sell Polymarket"
    else:
        direction = "Buy Polymarket / Sell Kalshi"

    return {
        "pm_price": round(pm_price, 4),
        "kalshi_price": round(kalshi_price, 4),
        "spread_pct": spread_pct,
        "direction": direction,
        "actionable": spread_pct >= 1.0,
    }


def best_price_from_order_book(book: dict, side: str = "buy") -> float | None:
    """Extract best price from a CLOB-style order book dict.

    *side*: "buy" to get the best bid (what you get selling),
            "sell" to get the best ask (what you pay buying).
    """
    bids_key = "bids" if side == "buy" else "asks"
    levels = book.get(bids_key) or book.get("orderbook", {}).get(bids_key)
    if levels and isinstance(levels, list) and len(levels) > 0:
        first = levels[0]
        if isinstance(first, dict):
            return float(first.get("price", first.get("px", 0)))
        if isinstance(first, (list, tuple)) and len(first) >= 2:
            return float(first[0])
    return None
