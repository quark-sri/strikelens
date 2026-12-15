# Handoff — StrikeLens

> **Date:** 2026-12-15 · **Branch:** `develop` (working branch; `main` is protected; spec 001 merged in PR #1) · **Repo:** https://github.com/quark-sri/strikelens (public)
> **Writing standard:** Simplified Technical English (STE)

Use this document to start a new Claude Code session. Read it from top to bottom.

---

## 1. How to start the new session

1. Open a terminal.
2. Go to the project folder:

   ```bash
   cd /Users/srinivas/Documents/repos/strikelens
   ```

3. Start Claude Code in this folder (`claude`). The `/speckit-*` skills load only when the
   session starts in this folder.
4. Paste this prompt:

   ```text
   Read docs/HANDOFF.md, CLAUDE.md, .specify/memory/constitution.md and docs/ROADMAP.md.
   Use Simplified Technical English for all documents and replies.
   Then run /speckit-specify for spec 001 with the description in HANDOFF section 6.
   ```

---

## 2. Project summary

StrikeLens is a research platform for US stocks and listed options. It uses AI to help with
the research. It is the US sister project of `tradefx` (NSE and BSE).

It has these parts:

- Market analysis.
- Fundamental analysis.
- Technical analysis.
- Options analysis (no orders).
- An AI research analyst.
- A library of algo strategies, with a backtesting lab.
- Risk management and paper trading for stocks.

Spec 001 (market data platform) is implemented. See section 6 for its status. Specs 002 to 012 are not started.

---

## 3. Decisions made

| # | Decision | Reason |
|---|----------|--------|
| 1 | The name is **strikelens** (not `tradeus`). | The scope includes stocks and options. |
| 2 | Options are **analysis only** in v1. Options strategies can be backtested. No options orders. | Safety. Only a constitution amendment can change this rule. |
| 3 | The scope is wide: market intelligence, deep fundamental and technical analysis, and a strategy library. | The owner asked for a more ambitious plan. |
| 4 | Development uses **GitHub Spec Kit** (spec-driven development). | Specs come first. Code comes after the spec and the plan. |
| 5 | All documents and chat use **STE**. | The owner's writing standard. |
| 6 | The repo is **public**. | The owner's choice. Do not commit secrets. |
| 7 | One git branch for each spec (Spec Kit git extension). | The constitution requires a branch for each feature. |

---

## 4. What exists

| Path | Content |
|------|---------|
| `.specify/memory/constitution.md` | Constitution v1.0.0. It has 8 principles, the US market rules and the quality gates. |
| `docs/ROADMAP.md` | Vision, the 12 specs, the dependencies, 8 phases, the strategy catalogue and the open decisions. |
| `docs/TECH_NOTES.md` | Technology preferences for `/speckit-plan`. |
| `docs/HANDOFF.md` | This document. |
| `CLAUDE.md` | Guidance for Claude Code in this repo. |
| `README.md` | Public overview. |
| `.claude/skills/speckit-*` | Spec Kit skills (core and git extension). |
| `.specify/` | Templates, scripts, the git extension and its hooks (`extensions.yml`). |

**Commits on `main`:**

- `531fb04` initialize Spec Kit
- `8f98c5e` constitution, roadmap, tech notes and the git extension
- (this handoff commit)

---

## 5. Spec Kit facts

- Spec Kit version: `1.5.1.dev0`. The integration is `claude`. Specs are numbered in sequence
  (`001`, `002`, ...).
- No `specify` command is installed. Run the CLI through `uvx`:

  ```bash
  uvx --from git+https://github.com/github/spec-kit.git specify check
  ```

- The git extension hooks (in `.specify/extensions.yml`):
  - `before_specify` creates the feature branch. It is mandatory.
  - `before_clarify`, `before_plan`, `before_tasks` and `before_implement` can make an
    automatic commit. They are optional.
- `/speckit-specify` also writes `.specify/feature.json`. The later commands use this file to
  find the active spec folder.
- The order of steps for each spec:
  1. `/speckit-specify`
  2. `/speckit-clarify`
  3. `/speckit-plan`
  4. `/speckit-tasks`
  5. `/speckit-analyze` (it must show no CRITICAL issues)
  6. `/speckit-implement`

---

## 6. Next steps

### Status of spec 001 (market data platform)

- Merged into `main` with PR #1. All phases of `specs/001-market-data-platform/tasks.md` are implemented test-first, one
  commit for each user story: setup and foundation, US1 backfill and read API, US2 calendar,
  US3 quality checks and quarantine, US4 daily refresh, US5 index membership, US6 status and
  summary, US7 intraday bars, then the polish phase.
- The test design (`test-cases.md`, `features/*.feature`) has 152 cases. Each automated case has
  one test. The suite runs with no network.
- Decisions and open questions: `specs/001-market-data-platform/decisions.md`. Open for the
  owner:
  - **T008**: record real vendor responses and the real membership files. Then TC-069 runs, and
    the parsers and fixtures of Q40 are fixed.
  - **TC-140, TC-141, TC-142**: manual checks with the real sources (quickstart.md Part B).
  - **Constitution MINOR change** (exact 4-decimal prices): decide on
    `docs/proposals/constitution-exact-decimal-prices.md`.
- `/speckit-implement` uses two project subagents: `implementer` (Sonnet) and `reviewer`
  (Opus). See `CLAUDE.md`.

### Next step

Spec 002 (market intelligence) starts with `/speckit-specify` and the description in the list
below. Run it on `develop`, so that the feature branch starts from `develop` (see the branch
rule in `CLAUDE.md`). It reads its data through the spec 001 read API. GitHub deletes the branch of each
pull request after the merge.

### Earlier notes

**Agreed approach (recommended):** write one spec at a time. The owner reviews each spec and
runs `/speckit-clarify` before the next spec starts.

**Status:** The owner did not yet choose between "one spec at a time" and "all 12 specs at
once". Ask the owner at the start of the session.

### Ready-to-use descriptions for `/speckit-specify`

Use each description below as the text after `/speckit-specify`.

**001 market-data-platform**

> A market data foundation for US stocks and ETFs. It keeps 10 years of daily price history
> (and intraday bars for watchlist stocks) for the Russell 1000, the S&P 500, the Nasdaq 100
> and the main sector and asset ETFs. It applies splits and dividends. It uses the official
> NYSE trading calendar, including holidays, early closes and daylight saving time. It keeps
> point-in-time index membership to reduce survivorship bias. A daily refresh adds only new
> data. Each data point records its source and retrieval time. Quality checks find gaps,
> stale prices and bad values, and put bad data in quarantine with a reason. The owner can
> see the data status for any symbol.

**002 market-intelligence**

> A daily view of the whole US market. It classifies the market regime (trend and
> volatility), measures breadth (advance-decline, percent of stocks above key moving
> averages, new highs and new lows), ranks sector and industry rotation by relative strength,
> and tracks macro data (rates, yield curve, inflation, Fed dates) and cross-asset signals
> (dollar, bonds, gold, oil). It also tracks sentiment (VIX term structure, put/call ratio).
> It makes a daily market brief before the market opens.

**003 technical-analysis-engine**

> Technical analysis for each stock in the universe. It has more than 60 indicators (trend,
> momentum, volatility and volume) on daily, weekly and intraday time frames. It finds chart
> patterns (cup and handle, flags, head and shoulders, double bottom, volatility contraction),
> candlestick patterns, support and resistance levels, and anchored VWAP. It gives a
> relative strength rating against the market, and a trend-template check. Each stock gets a
> technical score with the reasons for it.

**004 fundamental-analysis-engine**

> Fundamental analysis from official company filings. It keeps 10 years of income, balance
> sheet and cash flow data. It calculates growth, margins, returns on capital and debt
> ratios. It gives quality scores (Piotroski F-score, Altman Z-score, Beneish M-score),
> valuation (DCF, reverse DCF, multiples against peers and against the company's own
> history), estimate revisions, and insider and institutional ownership changes. It
> compares each company with its peers.

**005 multi-factor-screener**

> A screener that combines factor scores (value, quality, growth, momentum, low volatility,
> estimate revisions, technical setup) into one rank with weights from configuration. The
> owner can save screens, compare screens and get ranked watchlists inside the sectors that
> lead the market. Each rank shows the score of each factor.

**006 options-analytics**

> Options analysis only (no orders). For each symbol it shows the option chain, implied
> volatility, IV rank and IV percentile, term structure, skew, the expected move to the
> next expiration and to earnings, greeks, unusual options activity, open-interest levels
> and dealer gamma exposure. It shows the payoff and risk of common strategies (covered
> call, cash-secured put, spreads, iron condor) before any decision.

**007 ai-research-analyst**

> An AI research analyst. For each top-ranked idea it writes a research brief that cites its
> sources: news sentiment, changes in the latest 10-K, 10-Q and 8-K filings, earnings call
> highlights, a bull case, a bear case and the main risks. It states its confidence. The
> owner can ask questions in plain English about the data. A daily cost budget limits AI use.
> AI output is advice only.

**008 algo-strategy-library**

> A library of more than 20 systematic strategies with published evidence. It includes trend
> following, cross-sectional and time-series momentum, growth momentum breakouts, short-term
> mean reversion, pairs trading, post-earnings drift, factor portfolios, sector rotation,
> volatility targeting, options income strategies (simulation only), machine learning
> ranking and a regime-aware ensemble. Each strategy documents its rules, its evidence, the
> regime where it works and how it fails. All parameters come from configuration.

**009 backtesting-research-lab**

> A research lab that tests strategies honestly. It simulates costs, slippage and realistic
> fills. It runs walk-forward tests, Monte Carlo tests and parameter-sensitivity tests. It
> reports the deflated Sharpe ratio and the results for each regime. It compares each
> strategy against a benchmark. It records each experiment so that it can be repeated. A
> strategy must pass an out-of-sample gate before paper trading.

**010 portfolio-risk-management**

> Risk management for the portfolio. It calculates position size (fixed fraction, ATR-based
> and volatility-target). It builds portfolios (equal risk, risk parity, hierarchical risk
> parity). It enforces limits on position, sector, correlation and cash. It calculates
> drawdown controls, VaR and CVaR, and stress tests. It applies the pattern-day-trader rule
> and flags wash sales.

**011 paper-trading-execution**

> Paper trading for stocks. It turns approved signals into orders on a paper account. It
> saves each order before it sends it. It tracks the order life cycle, compares broker
> positions with the system records each day, and measures execution quality. A stop command
> halts all new orders. Live trading stays off. Live trading needs a separate approval
> after a 4-week paper review.

**012 dashboard-alerts-operations**

> A web dashboard and alerts. The dashboard shows the market brief, watchlists, research
> briefs, options views, strategy results, positions, profit and loss, and risk. Alerts go
> to Slack, email or Telegram. Scheduled jobs run before the open, during the session and
> after the close, by the NYSE calendar. Health checks show failed jobs and stale data.

---

## 7. Open decisions

Close these decisions with `/speckit-clarify` in the related spec. The defaults are in
`docs/ROADMAP.md` section 6.

| # | Decision | Default | Related spec |
|---|----------|---------|--------------|
| D1 | Paid or free market data and options history | Free first | 001, 006, 009 |
| D2 | Size of the universe | Russell 1000 and ETFs (about 1,100 symbols) | 001 |
| D3 | Intraday data | Daily first; intraday only for the watchlist | 001, 003 |
| D4 | Paper capital and PDT rule | $25,000, PDT guard on | 010, 011 |
| D5 | Hosting | Local first | 012 |
| D6 | Analyst estimates source | Optional paid source | 004 |

---

## 8. Important notes

- **Constitution rules to remember:** no code without an approved spec and plan; tests never
  call real services; money is stored as whole cents; AI never creates an order.
- **Public repo:** do not commit `.env`, API keys or personal data. The `.gitignore` already
  excludes `.env`, `data/`, `logs/` and `reports/`.
- **tradefx** (`../tradefx`) is a source of ideas: task format, config pattern and safety
  rules. Do not copy its code. Its packages install as top-level names (`ai`, `data`).
  StrikeLens uses one package, `src/strikelens/`.
- **Memory:** the owner's STE preference and the project decisions are saved in Claude Code
  memory.
