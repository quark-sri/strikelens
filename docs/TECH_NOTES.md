# Technology Notes (input for `/speckit-plan`)

> Specifications do not name technologies. This file gives the owner's technology
> **preferences and constraints** for the planning step. `/speckit-plan` can propose other
> choices in `research.md`. It must give the reason for each change.

## Baseline (the same as tradefx)

- Python 3.12+, `uv` for environments and lockfile, `src/strikelens/` single namespaced package
- `pydantic` / `pydantic-settings` + YAML config + generated JSON Schemas
- `structlog` JSON logging; `typer` CLI (`strikelens ...`)
- `pytest`, `pytest-mock`, `respx`, `freezegun`, `hypothesis`; `ruff`; `mypy --strict` on `src/`
- BDD: `pytest-bdd` (decided 2026-12-15) runs the `@api` and `@ui` Gherkin scenarios from
  `specs/NNN/features/`. Not `behave`: one runner, one fixture system, one coverage setup.

## Data

| Need | Candidate sources |
|------|-------------------|
| Daily/intraday bars, news | Alpaca Market Data (free IEX; SIP paid), yfinance (fallback only) |
| Full-history consolidated bars, options history | Polygon/Massive, ThetaData, ORATS (paid — decision D1) |
| Filings & fundamentals | SEC EDGAR XBRL companyfacts + full-text (free; user-agent required) |
| Macro | FRED |
| Earnings calendar, estimates | Finnhub / FMP (free tier; paid for revisions — decision D6) |
| Exchange calendar | `exchange_calendars` (XNYS) |
| Index membership (point-in-time) | Historical constituent snapshots; flag survivorship when missing |

## Storage & compute

- Market/analytics data: Parquet + DuckDB (columnar, local, fast scans of 10+ yrs × 1,000+ symbols)
- Operational data (orders, fills, audit, runs): SQLAlchemy 2 + Alembic, SQLite → Postgres
- Dataframes: pandas for compatibility; Polars where scans are hot
- Parallelism: process pool for per-symbol work

## Analysis & quant

- Indicators: `pandas-ta-classic` or TA-Lib; custom pattern detectors
- Options math: `py_vollib` (Black-Scholes-Merton greeks, IV)
- Backtesting: `vectorbt` (fast parameter sweeps) + an event-driven engine for realistic fills,
  options and portfolio-level tests
- Statistics: `statsmodels` (cointegration), `scipy`, `arch` (volatility)
- ML: `scikit-learn`, `lightgbm`; purged/embargoed cross-validation
- Portfolio construction: `riskfolio-lib` or `PyPortfolioOpt` (HRP, risk parity)
- Reporting: `quantstats` tearsheets; experiment tracking with MLflow (local)

## AI

- Anthropic Claude via `anthropic` SDK: Sonnet 5.5 default for briefs, Haiku 5.5 for bulk
  classification, Opus 5.5 for deep filing analysis on demand
- Structured outputs, prompt caching, versioned prompt files, golden-set evals, daily budget cap

## Execution & UX

- Broker: Alpaca (paper first); Interactive Brokers later
- Dashboard: Streamlit + Plotly (or a FastAPI + web front-end if interaction needs outgrow it)
- Alerts: Slack, email, Telegram
- Scheduling: APScheduler, exchange-calendar aware
- Packaging: Docker; CI on GitHub Actions
