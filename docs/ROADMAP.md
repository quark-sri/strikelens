# StrikeLens — Product Roadmap

> **Version:** 0.2 · **Updated:** 2026-12-14
> **Method:** Spec-Driven Development with [Spec Kit](https://github.com/github/spec-kit)
> **Rules:** [`.specify/memory/constitution.md`](../.specify/memory/constitution.md)
> **Writing standard:** Simplified Technical English (STE)

---

## 1. Vision

StrikeLens is a personal research desk for US stocks and options. Each trading day, it gives
answers to four questions. Each answer shows its evidence.

1. **Market:** What is the market regime? Is the market risk-on or risk-off? Which sectors
   lead?
2. **Fundamentals:** Which companies have high quality and growth? Which have a fair or low
   price?
3. **Technicals:** Which of these stocks have a good setup now? On which time frame?
4. **Action:** Which systematic strategies work in this regime? How much money must you risk
   on each idea? What were the results of similar setups in the past?

The platform does the work of three people: an equity analyst, a quant researcher and a risk
manager. AI acts as a research analyst. The AI must cite its sources.

### What StrikeLens is not

StrikeLens does not make money automatically. No algorithm is the best in all market regimes.
An edge (an advantage that makes a profit) becomes smaller over time. Backtests usually show
better results than live trading.

StrikeLens measures these problems before any money is at risk, in paper or live trading.
It uses walk-forward tests, the deflated Sharpe ratio and results for each regime.

**Terms:**

- **Regime:** the current state of the market, for example "uptrend with low volatility".
- **Backtest:** a test of a strategy on past data.
- **Walk-forward test:** a backtest that tunes on one period and tests on the next period.
- **Deflated Sharpe ratio:** a risk-adjusted return that is corrected for the number of
  strategies that were tested.

---

## 2. Capability map and specifications

| # | Specification | Track | What it gives |
|---|---------------|-------|---------------|
| 001 | market-data-platform | Foundation | Price history, corporate actions, calendar, point-in-time universes, data quality |
| 002 | market-intelligence | Market analysis | Regime, breadth, sector rotation, macro, cross-asset view, sentiment, daily market brief |
| 003 | technical-analysis-engine | Technical | 60+ indicators, multiple time frames, chart and candle patterns, support and resistance, relative strength rating |
| 004 | fundamental-analysis-engine | Fundamental | 10 years of statements, quality scores, DCF and reverse DCF, peer valuation, estimate revisions, ownership |
| 005 | multi-factor-screener | Synthesis | Factor scores, combined rank, saved screens, ranked watchlists |
| 006 | options-analytics | Options (analysis only) | IV rank, term structure, skew, expected move, greeks, unusual activity, dealer gamma, payoff analysis |
| 007 | ai-research-analyst | AI | Research briefs with sources, filing changes, earnings-call analysis, bull and bear debate, questions in plain English |
| 008 | algo-strategy-library | Quant | 20+ strategies with published evidence: trend, momentum, mean reversion, pairs, events, factors, volatility, machine learning, options |
| 009 | backtesting-research-lab | Quant | Realistic simulation, walk-forward tests, Monte Carlo, controls against overfitting, a record of each experiment |
| 010 | portfolio-risk-management | Risk | Position size, portfolio construction, exposure limits, VaR and CVaR, stress tests, PDT rule, wash sales |
| 011 | paper-trading-execution | Execution | Paper trading for stocks, order life cycle, reconciliation, execution quality, stop command |
| 012 | dashboard-alerts-operations | Experience | Full web dashboard, job controls, alerts, schedules, reports, health monitoring. A read-only local view starts in spec 002 (US9); each later spec adds its page |

The specification for each row goes in `specs/NNN-name/spec.md`.

### Dependencies

```
001 data ─┬─► 002 market intel ──────────────┐
          ├─► 003 technical ─┐                │
          ├─► 004 fundamental┼─► 005 screener ┼─► 007 AI analyst ─┐
          └─► 006 options ───┘                │                    │
                    003+004+006 ─► 008 strategies ◄─► 009 lab      │
                                        │                          │
                                        ▼                          ▼
                                  010 risk ─► 011 paper ─► 012 dashboard/alerts
```

---

## 3. Phases and milestones

| Phase | Weeks | Specs | Milestone (gate) |
|-------|-------|-------|------------------|
| 1 Foundation | 1–3 | 001 | 10 years of clean daily history for the Russell 1000 and ETFs. Daily refresh adds only new data. |
| 2 Market and technical analysis | 4–6 | 002, 003 | Daily market brief. Technical setups for the full universe. |
| 3 Fundamental analysis | 7–9 | 004, 005 | Scores for quality, value and growth. A ranked multi-factor watchlist. |
| 4 Options analysis | 10–11 | 006 | Options view for each symbol. IV-rank screen. |
| 5 AI analyst | 12–13 | 007 | A research brief with sources for each top idea. |
| 6 Quant research | 14–18 | 008, 009 | 3 or more strategies pass the out-of-sample gate. A table of results for each regime. |
| 7 Risk and paper trading | 19–22 | 010, 011 | 20 trading days of paper trading with no human help. No orders that do not reconcile. |
| 8 Experience and operations | 23–25 | 012 | Dashboard, alerts and schedules. The 4-week paper review starts. |

**First usable product (MVP):** the P1 stories of specs 001, 002 and 003. The result is a
daily market brief and a technical watchlist by week 6.

---

## 4. How the analysis parts work together

```
          Market regime (002)  ──►  sets the risk budget and the active strategies
                 │
Universe (001) ──┼─► Fundamental score (004)   "Is this a good business to own?"
                 ├─► Technical score (003)     "Is now a good time to buy?"
                 ├─► Options signal (006)      "What does the options market expect?"
                 └─► Sentiment and events (007) "What changed? What can go wrong?"
                                 │
                     Combined rank (005) ──► Strategy signals (008) ──► Risk sizing (010)
```

The analysis goes from top to bottom. First, find the regime. Then find the sectors that
lead. Then find the best stocks in those sectors.

---

## 5. Strategy catalogue (summary)

Spec 008 gives the full details. Each strategy has published evidence from data that was not
used to design it. Each strategy works with daily data. The research lab (spec 009) tests each
strategy before the system uses it.

| Family | Strategies | Usual holding time | Source of the edge |
|--------|-----------|--------------------|--------------------|
| Trend following | Two moving averages, Donchian (Turtle) breakout, time-series momentum | Weeks to months | People react slowly to news. Gains during market crises. |
| Cross-sectional momentum | 12-1 month momentum, dual momentum (relative and absolute), industry momentum | 1 month | Momentum premium |
| Growth momentum | Trend template with volatility-contraction breakout, near 52-week high | Days to weeks | Large funds buy over many days |
| Mean reversion | RSI(2), Bollinger Band reversion, internal bar strength, gap fade (only in uptrends) | 2 to 7 days | Short-term overreaction |
| Statistical arbitrage | Cointegrated pairs, residual reversion against the sector ETF | Days to weeks | Prices of related stocks move apart for a short time |
| Event-driven | Post-earnings-announcement drift, estimate-revision momentum, index inclusion | Weeks | Information spreads slowly |
| Factor portfolios | Quality and value, low volatility, quality and momentum, shareholder yield | Monthly rebalance | Factor premiums |
| Rotation and allocation | Sector rotation by relative strength, asset allocation that changes with the regime | Monthly | Momentum and risk control |
| Volatility | Volatility targeting, volatility-regime filters, VIX term-structure filter | Overlay | Better timing of risk |
| Options (simulation only) | Covered call, cash-secured put, wheel, iron condor at high IV rank, earnings IV crush | Weeks | Volatility risk premium |
| Machine learning | Gradient-boosted ranking of stocks on technical and fundamental features | 1 to 4 weeks | Factors that interact |
| Ensemble | A meta-allocator that splits risk across strategies by regime | All the time | Diversification |

---

## 6. Open decisions

Use `/speckit-clarify` to close these decisions.

| # | Decision | Default in the specs |
|---|----------|----------------------|
| D1 | Paid or free market data (consolidated feed, options history) | Free sources first. Options backtests (specs 006 and 009) will probably need paid history. |
| D2 | Size of the universe | Russell 1000 and sector and asset ETFs (about 1,100 symbols). Russell 3000 later. |
| D3 | Intraday data | Daily data first. 5-minute and hourly bars only for watchlist stocks. |
| D4 | Paper capital and PDT rule | Paper account of $25,000. PDT guard is on. |
| D5 | Hosting | Local computer first. A small cloud server in phase 8. |
| D6 | Analyst estimates | Optional paid source. Revision features work with less data when it is not there. |

---

## 7. Spec Kit workflow for this repository

Do these steps for each specification, in this order:

1. `/speckit-specify <description>` — creates the branch and `specs/NNN-name/spec.md`. Then
   the BMAD Business Analyst and Product Manager give read-only advice
   (`reviews/spec-advice.md`). The owner decides on each finding.
2. `/speckit-clarify` — closes open questions in the specification, including the accepted
   advice.
3. `/speckit-plan` — writes `plan.md`, `research.md`, `data-model.md` and `contracts/`.
   Technology choices go here. Then the hooks run in this order:
   1. The BMAD System Architect gives read-only advice on the design
      (`reviews/architecture-advice.md`), and the UX Designer when the feature has a web UI.
   2. `/speckit-qe-testdesign` writes `test-cases.md` (test cases from the spec, each on a
      test pyramid layer: unit, integration, api or ui).
   3. `/speckit-qe-testreview` reviews them with independent qestack reviewers and writes
      `test-case-review.md`.
4. `/speckit-tasks` — writes `tasks.md`. It starts only when the test case review says ACCEPT
   and the test design is newer than the spec and the plan. Its test tasks cite the `TC-NNN`
   IDs. Then the BMAD Product Owner can review the task slicing (optional).
5. `/speckit-analyze` — checks that all files agree. It must show no CRITICAL issues.
6. `/speckit-implement` — builds the feature, tests first.

[TECH_NOTES.md](TECH_NOTES.md) gives the owner's technology preferences for step 3.
