# arbitrage-scanner

Cross-platform arbitrage scanner for Polymarket and Kalshi prediction markets. Fetches active markets from both platforms, fuzzy-matches same-event pairs, calculates spreads, and flags opportunities with settlement risk awareness.

## Install

```bash
npx skills add <repo-url>
```

Or clone manually and point your agent harness at the SKILL.md entrypoint.

## Usage

```
/arbitrage-scanner
```

Triggers: any mention of "arbitrage scanner", "polymarket kalshi spread", "cross-platform arb", or "prediction market arbitrage".

The skill runs `python scripts/scan.py` to produce a scan, parses the JSON, and presents a formatted table.

CLI flags available for direct use:

```bash
python scripts/scan.py                          # top 5, default 0.5% min spread
python scripts/scan.py --limit 50               # fewer markets, faster scan
python scripts/scan.py --min-spread 1.5         # only spreads >= 1.5%
python scripts/scan.py --all                    # all opportunities
python scripts/scan.py --json                   # machine-readable output
python scripts/scan.py --top-n 10               # display top 10
```

## Requirements

- Python 3.10+
- [httpx](https://pypi.org/project/httpx/) (`pip install httpx`)

## Output

A formatted table with the top 5 opportunities showing:

- **Spread %** — percentage difference between platform prices
- **Direction** — which side to buy and which to sell
- **PM $ / KS $** — Polymarket and Kalshi prices
- **Sim** — title similarity score (fuzzy match confidence)
- **Event** — truncated market title

## Security

Read-only access to public API data. No API keys, no authentication, no write operations. The scanner calls:

- `https://gamma-api.polymarket.com/markets` (public)
- `https://trading-api.kalshi.com/trade-api/v2/markets` (public)

No credentials are required. No data leaves your machine beyond these public API calls.

## Directory structure

```
arbitrage-scanner/
  SKILL.md                  # Skill contract — the entrypoint
  README.md                 # This file
  scripts/
    __init__.py
    scan.py                 # Main CLI — fetch, match, rank
    lib/
      __init__.py
      polymarket.py         # Polymarket Gamma API client
      kalshi.py             # Kalshi public API client
      comparator.py         # Fuzzy matching + spread calculation
  agents/
    openai.yaml             # OpenAI-compatible agent definition
```
