# StrikeLens

StrikeLens is a research platform for US stocks and listed options. It uses AI to help with
the research. It does market analysis, fundamental analysis and technical analysis. It also
tests algorithmic trading strategies on past data.

> **Status:** Specification phase. The project has no application code yet.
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

## Related project

[tradefx](https://github.com/quark-sri/tradefx) is the sister project for Indian markets
(NSE and BSE).

## License

MIT.
