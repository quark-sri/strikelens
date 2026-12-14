# Implementation Plan: Market Data Platform

**Branch**: `001-market-data-platform` | **Date**: 2026-12-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/001-market-data-platform/spec.md`

## Summary

Build the data foundation of StrikeLens. It loads 10 years of raw daily bars for about 1,100
US stocks and ETFs from a free primary source (Alpaca, SIP feed), with a free fallback and
cross-check source (Tiingo). It stores raw bars, corporate actions, index membership, quality
findings and run records in one local DuckDB file. It computes adjusted prices on read, with
no default adjustment. It uses the XNYS calendar from `exchange_calendars`. Quality checks put
bad data in quarantine. A large move is checked against the fallback source before it goes to
quarantine. Other features read data through one typed read API. Each answer carries notices
(stale data, quarantine gaps, survivorship bias). The owner uses `strikelens data ...`
commands for backfill, refresh, status and quarantine review.

## Technical Context

**Language/Version**: Python 3.12+

**Primary Dependencies**: `httpx`, `duckdb`, `exchange_calendars` (brings `pandas`),
`pydantic` and `pydantic-settings`, `PyYAML`, `structlog`, `typer`, `python-ulid`

**Storage**: One local DuckDB file, `data/marketdata.duckdb` (ignored by git). See
[research.md R8](./research.md).

**Testing**: `pytest`, `pytest-bdd` (the `@api` scenarios in `features/`), `pytest-cov`, `respx` (recorded HTTP), `freezegun`, `hypothesis`
(adjustment math and OHLC rules); `ruff`; `mypy --strict`

**Target Platform**: The owner's local computer (macOS; Linux works too) (D5)

**Project Type**: Python library with a command-line tool (single package `src/strikelens/`)

**Performance Goals**: Daily refresh of about 1,100 symbols in 30 minutes or less (SC-004).
Symbol status in less than 2 seconds (SC-007). Full backfill in one evening (about 3 hours or
less, limited by vendor rate limits).

**Constraints**: Free sources only (Q1). Alpaca SIP history only for requests that end 15
minutes or more ago. Tiingo free limits are small, so the fallback is used only for gaps, the
cross-check sample and large moves. No real vendor calls in tests.

**Scale/Scope**: About 2.8 million daily bars, about 350,000 intraday bars (50 symbols × 90
days), about 30,000 corporate actions, 3 indexes.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|-----------|-------|--------|
| I. Spec-driven | Spec exists. 5 clarifications recorded. No `[NEEDS CLARIFICATION]` markers. | PASS |
| II. Safety before execution | This feature places no orders and has no order path. AI is not used. | PASS (not applicable) |
| III. Configuration over code | Universe, ETF list, watchlist, sources, rate limits, quality limits and window length are in `config/marketdata.yaml`. The system checks it at start-up and stops with file, field and reason. Keys come from the environment. | PASS |
| IV. Test-first, isolated tests | Tests are written first. HTTP is faked with `respx` and recorded fixtures. Time is frozen. Calendar and adjustment have edge-case tests (holidays, early closes, DST, splits, reverse splits, special dividends). Coverage gate is 80%. | PASS |
| V. Data integrity | Exact `DECIMAL` prices, UTC `TIMESTAMPTZ`, provenance on each row, as-of reads, quarantine with reason, survivorship warning. Prices use `DECIMAL(18,4)` and not whole cents: see Complexity Tracking. | PASS with a justified deviation |
| VI. Explainable and auditable | Each run records run ID, config version (hash), times, result and counts. Each answer states adjustment, last complete session and notices. | PASS |
| VII. Pluggable boundaries, simplicity | One port for each external source; vendor types stay in adapters. One store (DuckDB) instead of two. Key-value logs with `structlog`; no `print` in the package (CLI output goes through `typer.echo`). | PASS |
| VIII. STE | All documents of this feature are in STE. | PASS |
| US market rules | XNYS calendar with DST and early closes; vendor terms and rate limits obeyed; "Not investment advice." on each report. PDT, wash sale and options rules do not apply to this feature. | PASS |

**Post-design re-check (after Phase 1)**: PASS. The data model, the contracts and the
quickstart add no new layer or service. The only deviation is in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/001-market-data-platform/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── read-api.md      # Interface for other features
│   ├── cli.md           # Owner commands
│   ├── config.md        # Configuration file and validation
│   └── vendor-ports.md  # Ports and adapters
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
pyproject.toml
config/
├── marketdata.example.yaml
└── schema/marketdata.schema.json        # generated
src/strikelens/
├── __init__.py
├── config/
│   └── marketdata.py                    # pydantic model, load and validate, config hash
├── core/
│   ├── clock.py                         # injectable UTC clock
│   ├── logging.py                       # structlog set-up
│   └── timeutil.py                      # UTC / Eastern conversion, aware-datetime guard
├── calendar/
│   └── xnys.py                          # TradingCalendar adapter (exchange_calendars)
├── marketdata/
│   ├── api.py                           # read API (contracts/read-api.md)
│   ├── domain.py                        # Bar, Notice, Adjustment, RawBar, RawAction ...
│   ├── adjustment.py                    # factor math (research R4)
│   ├── ports.py                         # Protocols (contracts/vendor-ports.md)
│   ├── adapters/
│   │   ├── alpaca.py
│   │   ├── tiingo.py
│   │   ├── membership_change_list.py
│   │   ├── membership_etf_holdings.py
│   │   └── ratelimit.py
│   ├── store/
│   │   ├── schema.sql                   # tables in data-model.md
│   │   ├── db.py                        # connection, lock file, migrations by version
│   │   └── repositories.py
│   ├── ingest/
│   │   ├── backfill.py                  # resumable (checkpoint)
│   │   ├── refresh.py                   # idempotent, revisions
│   │   ├── fallback.py                  # primary → fallback, cross-check
│   │   ├── intraday.py                  # 1-hour bars built from 5-minute bars (FR-009a)
│   │   └── membership.py
│   ├── quality/
│   │   ├── checks.py                    # one function for each check
│   │   └── quarantine.py                # items, owner decisions
│   └── status.py                        # symbol status, universe summary
└── cli/
    ├── main.py
    └── data.py                          # `strikelens data ...`
scripts/
├── check_traceability.py                # each TC in features/ has exactly one test
└── lint_*.py                            # lint cases (vendor imports, session times, package rules)
tests/
├── conftest.py                          # frozen clock, HTTP block, pytest-bdd tag hook
├── fakes.py                             # fakes typed against the ports
├── builders.py                          # store builder with named states
├── fixtures/                            # recorded vendor JSON, calendar tables, membership files
├── unit/
├── integration/                         # service + DuckDB in a temp folder + fake adapters
└── contract/                            # pytest-bdd: read API and CLI scenarios
    └── steps/                           # step definitions, one file for each area
```

**Structure Decision**: One package `src/strikelens/`, as `docs/HANDOFF.md` and TECH_NOTES
require. `calendar/` and `core/` are outside `marketdata/` because later specs use them too.
Tests use three levels: unit, integration (with a real temporary DuckDB file and fake vendor
adapters) and contract (public read API and CLI, bound with pytest-bdd from `features/`).
Static checks (`@lint` cases) run as CI scripts. See test-cases.md Conventions.

## Key Design Points

1. **Raw store, adjust on read** (research R4). Raw bars never change for a corporate action.
   Vendor corrections write a `bar_revision` row (FR-020).
2. **Idempotent writes**. Bars are keyed by (`sid`, `session_date`) or (`sid`, `interval`,
   `start_utc`). A write with the same values changes nothing (FR-018, SC-005). A write with
   different values is a revision.
3. **Fallback flow** (FR-021b, FR-025a). Primary fails or has a gap → fallback fills it with
   `source = tiingo`. Large move → fallback check → `confirmed_large_move` or quarantine.
4. **Two meanings of "stale" are kept apart.** The quality check for an unchanged price is
   `stale_price` (user story 3). The read notice for out-of-date data is `STALE_DATA` (FR-032b).
5. **Lock file** stops two ingest jobs at the same time (exit code 4).
6. **As-of reads** filter on `retrieved_at`, `changed_at` and `known_at` (FR-033).

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|------------|--------------------------------------|
| Raw prices are `DECIMAL(18,4)`, not whole cents (constitution V: "store money as whole cents"). | US stocks under $1.00 quote in $0.0001 units. Vendor bars can have 4 decimal places. | Whole cents lose precision and change the data. `DECIMAL` is an exact decimal type, which constitution V allows for quantities. A constitution PATCH can make this explicit for prices. |
| Storage differs from TECH_NOTES: one DuckDB file, no SQLAlchemy + SQLite in this feature. | This feature has no orders or fills. | Two stores add a dependency and a layer with no need now. Spec 011 adds the operational store. |
| `pandas` is a dependency. | `exchange_calendars` needs it. | Our own calendar table is more work and more risk. `pandas` stays inside `calendar/xnys.py`. |
