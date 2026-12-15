# StrikeLens

StrikeLens is a research platform for US stocks and listed options. It uses AI to help with
the research. It does market analysis, fundamental analysis and technical analysis. It also
tests algorithmic trading strategies on past data.

> **Status:** Spec 001 (market data platform) is implemented on branch `001-market-data-platform`. The other specs are not started.
>
> **Not investment advice.** This project is for personal research and education. Trading
> can cause loss of money.

## What it does

- **Market analysis:** market regime, breadth, sector rotation, macro data and sentiment.
- **Fundamental analysis:** 10 years of financial statements, quality scores, valuation
  (DCF and peer multiples), estimate revisions and ownership.
- **Technical analysis:** more than 60 indicators, multiple time frames, chart patterns,
  support and resistance, and relative strength.
- **Options analysis (no orders):** implied volatility rank, skew, expected move, greeks and
  unusual activity.
- **AI research analyst:** research briefs that cite their sources.
- **Strategy library and research lab:** more than 20 strategies with published evidence,
  and honest backtests.
- **Risk and paper trading:** position size, exposure limits and simulated stock trading.

## How we build it

We use Spec-Driven Development with [GitHub Spec Kit](https://github.com/github/spec-kit).
Each feature starts as a specification. Code comes after the specification and the plan.

| Document | Purpose |
|----------|---------|
| [Constitution](.specify/memory/constitution.md) | Rules that all work must obey |
| [Roadmap](docs/ROADMAP.md) | Vision, the 12 specifications, phases and milestones |
| [Technology notes](docs/TECH_NOTES.md) | Technology preferences for the planning step |
| `specs/NNN-name/` | One folder for each feature: spec, plan, tasks |

### Spec Kit commands (in Claude Code)

1. `/speckit-specify` — write a feature specification (creates a feature branch).
2. `/speckit-clarify` — close open questions.
3. `/speckit-plan` — write the technical plan.
4. `/speckit-tasks` — write the task list.
5. `/speckit-analyze` — check that the files agree.
6. `/speckit-implement` — build the feature, tests first.

## Market data (spec 001)

The `strikelens data` commands load and check the market data that later features use. The
data is for analysis and backtests only. It never places an order.

### Set-up

```bash
uv sync
cp config/marketdata.example.yaml config/marketdata.yaml   # then edit the universe and paths
cp .env.example .env                                       # then add your keys; never commit .env
```

`.env` keys (free accounts):

| Key | Source |
|-----|--------|
| `ALPACA_API_KEY_ID`, `ALPACA_API_SECRET_KEY` | Alpaca market data (primary daily and 5-minute bars, corporate actions, assets) |
| `TIINGO_API_TOKEN` | Tiingo (fallback daily bars and the cross-check) |

### Commands

| Command | What it does |
|---------|--------------|
| `strikelens data membership refresh` | Loads the S&P 500 and Nasdaq 100 change lists and a Russell 1000 snapshot. Run it first: the universe comes from it. |
| `strikelens data backfill [--symbols A,B] [--from DATE] [--resume]` | Loads the daily history window (10 years by default). `--resume` continues a stopped run. |
| `strikelens data refresh [--intraday]` | Adds the new sessions after the close. `--intraday` refreshes the 5-minute and 1-hour bars of the watchlist. |
| `strikelens data check [--symbols A,B]` | Runs the quality checks again on stored data. |
| `strikelens data quarantine list [--open]`, `accept ID --note TEXT`, `replace ID --file F --note TEXT` | Shows the quality items and records the owner decisions. |
| `strikelens data status SYMBOL` | Shows the data status of one symbol. |
| `strikelens data summary` | Shows the counts of current, stale and flagged symbols and the last runs. |
| `strikelens data calendar [--from DATE] [--to DATE]` | Shows the NYSE sessions with open and close times in ET and UTC. |

Each command except `quarantine accept` and `quarantine replace` has `--json`. Exit codes: 0 done, 1 partial (quarantine or gaps), 2 failed,
3 configuration error, 4 store locked, 64 usage error.

### Limits of the free sources

- The free Alpaca plan has a rate limit and a 15-minute delay on recent data. The refresh waits
  until 15 minutes after the close.
- Tiingo free has a limit for each hour and each day. It is used only as a fallback and for a
  small cross-check sample.
- Index membership comes from public change lists and an ETF holdings file, not from the index
  owners. The Russell 1000 history starts at the first snapshot. Before the full history of an
  index, reads give a `SURVIVORSHIP_BIAS` notice.
- Delisted symbols often have no free history. Reads then give `HISTORY_NOT_AVAILABLE`.

## Related project

[tradefx](https://github.com/quark-sri/tradefx) is the sister project for Indian markets
(NSE and BSE).

## License

MIT.
