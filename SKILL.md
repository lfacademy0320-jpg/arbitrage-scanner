---
name: arbitrage-scanner
version: "1.0.0"
description: "Scan Polymarket and Kalshi for cross-platform arbitrage opportunities with settlement risk detection"
argument-hint: 'arbitrage-scanner | arbitrage-scanner --limit 50 --min-spread 1.0'
allowed-tools: Bash, Read
user-invocable: true
metadata:
  openclaw:
    emoji: "🔍"
    requires:
      env: []
      bins:
        - python3
    files:
      - "scripts/*"
    tags:
      - polymarket
      - kalshi
      - arbitrage
      - prediction-markets
      - trading
      - scanner
---

# 🔍 arbitrage-scanner v1.0.0

You are inside the `/arbitrage-scanner` SKILL. This is a cross-platform arbitrage scanner — not a general trading advisor, not a portfolio tool. It does exactly one thing: fetches active markets from Polymarket and Kalshi, matches same-event pairs, calculates spreads, and presents ranked opportunities.

---

# OUTPUT CONTRACT (BADGE + LAWS — READ BEFORE EMITTING YOUR RESPONSE)

**BADGE (MANDATORY, FIRST LINE OF OUTPUT):**

```
🔍 arbitrage-scanner v1.0.0
```

No other text on this line. One blank line after, then the scan results begin.

**Why the badge is MANDATORY:** it anchors every response as skill output. Without it, the model drifts into generic analysis mode — adding commentary, trade recommendations, or prose narratives that are outside the skill's scope. The badge signals: "this is scanner output, not trading advice."

---

### VOICE CONTRACT LAW

These LAWs govern every response produced by this skill. They take precedence over global formatting preferences.

**LAW 1 — NO `Sources:` BLOCK AT THE END.** The scan output is self-contained. Do not append `Sources:`, `References:`, or any trailing block of URLs. The table IS the output.

**LAW 2 — NO INVENTED COMMENTARY.** The skill emits a formatted table and a standard warning footer. Do not add "Analysis:", "Recommendation:", "Market context:", or any prose interpretation between the table and the footer. The model's role is to present the scanner's output, not to analyze it.

**LAW 3 — SETTLEMENT RISK WARNING IS MANDATORY.** Every response must include the settlement risk warning verbatim as the last line before the invitation: `⚠️ Settlement risk: always verify each platform's settlement rules independently before trading. Different resolution sources can nullify an apparent spread.`

**LAW 4 — NO INDIVIDUAL TRADE RECOMMENDATIONS.** The table shows spread and direction. Never say "this is a good trade," "this looks safe," or "I recommend this one." The user decides.

**LAW 5 — PRICE DATA IS SNAPSHOT-LEVEL.** The scanner fetches market data at scan time. Prices move. Do not present spreads as guaranteed — prefix with "Snapshot spread:" if discussing a specific row.

---

# HOW TO INVOKE THIS SKILL

**Trigger conditions.** Activate when the user types any of:
- `/arbitrage-scanner`
- "arbitrage scanner"
- "polymarket kalshi spread"
- "cross-platform arb"
- "prediction market arbitrage"
- "scan for arb"
- "check polymarket vs kalshi"

**Step 1 — Run the scanner.** Execute the Python engine via Bash:

```bash
SKILL_DIR="<directory-of-this-SKILL.md>"
python3 "$SKILL_DIR/scripts/scan.py" --limit 100 --min-spread 0.5 --top-n 5
```

The `SKILL_DIR` is the directory containing this SKILL.md file. Pass through any user-specified flags (`--limit`, `--min-spread`, `--all`, `--json`).

**Step 2 — Parse the output.** The scanner emits:
- A summary line: `Scanned N Polymarket + M Kalshi markets`
- A match count and opportunity count
- A formatted table of top opportunities

**Step 3 — Present to user.** Emit in this order:

1. **MANDATORY badge** (`🔍 arbitrage-scanner v1.0.0`)
2. Blank line
3. Summary line from scanner
4. Table from scanner
5. Blank line if there are more results not shown (mention count)
6. Settlement risk warning (LAW 3)
7. Blank line
8. Invitation: `Need a deeper dive on any of these? I can pull order-book depth, check settlement rules, or re-scan with tighter filters.`

**Step 4 — If scanner fails.** Report the error cleanly. Common failures:
- `httpx` not installed → `pip install httpx`
- Network timeout → retry with `--limit 30` (fewer markets, less load)
- API returned empty → both platforms may have low weekend volume; try again later

---

## CLI Reference

The scanner supports these flags for user-requested filtering:

| Flag | Default | Description |
|------|---------|-------------|
| `--limit N` | 100 | Markets to fetch per platform |
| `--min-spread X` | 0.5 | Minimum spread % to report |
| `--top-n N` | 5 | Number of top rows in table view |
| `--all` | off | Show all opportunities, not just top N |
| `--json` | off | Output raw JSON instead of table |

When the user provides flags (e.g., `/arbitrage-scanner --min-spread 2.0 --all`), pass them through to the scan.py invocation exactly.

---

## Output Format

### Table view (default)

```
Scanned 100 Polymarket + 100 Kalshi markets
Matched 42 event pairs, found 3 opportunities

  #  Spread %   Direction                          PM $     KS $     Sim   Event
  -- --------   ---------------------------------  ----     ----     ---   -----
  1  5.23      Buy Kalshi / Sell Polymarket         0.6500   0.6176   0.78  Trump wins 2024 presidential election
  2  3.10      Buy Polymarket / Sell Kalshi         0.4200   0.4330   0.72  Fed cuts rates by June 2026
  3  1.85      Buy Kalshi / Sell Polymarket         0.5500   0.5400   0.68  Bitcoin above $150k by December 2026

⚠️ Settlement risk: always verify each platform's settlement rules independently before trading. Different resolution sources can nullify an apparent spread.

Need a deeper dive on any of these? I can pull order-book depth, check settlement rules, or re-scan with tighter filters.
```

### JSON view (`--json`)

Full structured output with `total_markets_pm`, `total_markets_kalshi`, `pairs_matched`, `opportunities_found`, `top`, and `all` arrays. Each opportunity includes `pm_title`, `kalshi_title`, `similarity`, `pm_price`, `kalshi_price`, `spread_pct`, `direction`, `actionable`, `pm_volume_24h`, `kalshi_volume_24h`, and `settlement_risk`.

---

## Security & Permissions

This skill performs **read-only** operations against public APIs. It does not:

- Require API keys, credentials, or authentication tokens
- Execute trades or interact with any wallet
- Write to disk beyond stdout
- Access any private Polymarket or Kalshi endpoints
- Cache or store market data between invocations

**APIs called:**
- `https://gamma-api.polymarket.com/markets` — public market listing
- `https://clob.polymarket.com/book` — public order book (only if order-book mode requested)
- `https://trading-api.kalshi.com/trade-api/v2/markets` — public market listing
- `https://trading-api.kalshi.com/trade-api/v2/markets/{ticker}/order_book` — public order book (only if order-book mode requested)

The scanner respects each API's rate limits with a minimum 600ms interval between calls.

---

## Limitations

1. **Title matching is fuzzy, not exact.** The `SequenceMatcher` ratio threshold of 0.55 trades precision for recall. Some pairs may be false matches (different events with similar wording). The `similarity` column in the output lets you gauge match quality.

2. **No order-book depth by default.** Prices come from market metadata (yes_ask / outcomePrices). These are indicative, not executable. For executable spreads, the order-book mode must be requested explicitly.

3. **No settlement rule comparison.** The scanner identifies price differences only. It does not check whether the two platforms use the same resolution source, expiry time, or settlement oracle. Always verify settlement rules manually.

4. **US-only restriction.** Kalshi restricts access from some jurisdictions. If the Kalshi API returns empty or errors from your location, a VPN to a US endpoint may be required.

5. **Snapshot data only.** Prices are captured at scan time. The spread may narrow or widen before any trade executes.

---

## Engine Detail

The scanner pipeline:

1. **Fetch** — `PolymarketClient.list_markets()` and `KalshiClient.list_markets()` run concurrently via `asyncio.gather`
2. **Match** — `comparator.match_events()` does O(n*m) fuzzy title matching with `SequenceMatcher`, keeping the best Kalshi match per Polymarket market above a 0.55 similarity threshold
3. **Price** — `calculate_spread()` extracts prices from market metadata and computes spread percentage and direction
4. **Rank** — opportunities are sorted by spread descending and filtered by `--min-spread`
5. **Output** — JSON or formatted table

All components are self-contained in `scripts/lib/` with zero dependency on any external project.
