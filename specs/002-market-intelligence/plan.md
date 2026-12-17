# Implementation Plan: Market Intelligence

**Branch**: `002-market-intelligence` | **Date**: 2026-12-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/002-market-intelligence/spec.md`

## Summary

Build the daily market view of StrikeLens on top of the spec 001 read API. A new package
`strikelens.marketintel` reads split-adjusted daily bars, calendar sessions and point-in-time
index members only through `strikelens.marketdata.api`. It calculates the regime, breadth,
sector and industry rotation, cross-asset trends, the credit-stress ratio, sentiment and the
risk posture with fixed, explainable rules and the defaults of the spec table "Default
limits". It gets macro series, their vintages and release dates from FRED and ALFRED, the VIX
indexes from the Cboe daily history files, the put/call ratio from a file import, and the Fed
meeting dates from a calendar file that the owner keeps. It stores one market snapshot for
each data date and configuration version in its own DuckDB file. It writes a Markdown market
brief from fixed templates. A small calendar-aware schedule runs the jobs. Other features read
the results through one typed read API. The owner uses `strikelens intel ...` commands.

## Technical Context

**Language/Version**: Python 3.12+

**Primary Dependencies**: The spec 001 set (`httpx`, `duckdb`, `exchange_calendars` with
`pandas`, `pydantic`, `pydantic-settings`, `PyYAML`, `structlog`, `typer`, `python-ulid`).
`numpy` becomes a direct dependency (it is already present through `pandas`). The local view
(User Story 9) adds `streamlit` and `plotly` (docs/TECH_NOTES.md "Execution & UX"). No other
new dependency. See [research.md R3](./research.md).

**Storage**: One local DuckDB file `data/marketintel.duckdb` (ignored by git), separate from
the spec 001 file. Each job step opens a store and closes it at the end of the step (FR-060,
research R15). See [research.md R1](./research.md) and [data-model.md](./data-model.md).

**Spec 001 change needed**: one addition to the spec 001 read API, `open_reader()`, a context
manager that opens a read-only store and closes it on exit (research R15). It goes through a
spec 001 change (spec, contract, test) before the spec 002 tasks that use it.

**Testing**: `pytest`, `pytest-bdd` (the `@api` scenarios in `features/`), `pytest-cov`,
`respx` (recorded FRED and Cboe responses), `freezegun`, `hypothesis` (percentile, RS,
quadrant and vote rules); `ruff`; `mypy --strict`. Spec 001 data comes from a store builder or
the fake reader in `tests/marketintel/fakes.py`, typed against the read API.

**Target Platform**: The owner's local computer (macOS; Linux works too) (D5)

**Project Type**: Python library with a command-line tool and a local read-only web view (single package `src/strikelens/`)

**Performance Goals**: Daily analysis for the full universe in 10 minutes or less after the
spec 001 refresh ends (SC-008); expected about 1 minute. History build for 10 years in about 30
minutes or less. Brief in less than 10 seconds when the snapshot exists.

**Constraints**: Read spec 001 data only through its read API (FR-001). Free sources only
(D1). FRED key from the environment. No scraping of web pages (vendor terms, constitution US
market rules). No real vendor calls in tests. Frozen clock in all time tests.

**Scale/Scope**: About 2,500 sessions × (1 benchmark + about 600 breadth members + 11 sectors
+ about 25 industries + 6 cross-asset inputs); about 15 macro series with vintages; 4 VIX
series; 1 put/call series; one brief for each session day.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|-----------|-------|--------|
| I. Spec-driven | Spec exists. 5 clarifications and 20 accepted advice findings recorded. No `[NEEDS CLARIFICATION]` markers. | PASS |
| II. Safety before execution | No order path. Regime and posture are information only (FR-035b). No AI. | PASS (not applicable) |
| III. Configuration over code | Benchmark, indexes, sector and industry lists, cross-asset inputs, macro series and release times, all limits, windows, weights, votes and the brief time are in `config/marketintel.yaml`. Fed dates are in `config/fed_calendar.yaml`. Both are checked at start-up; a bad value stops the system with file, field and reason. The FRED key comes from the environment. | PASS |
| IV. Test-first, isolated tests | Tests come first. HTTP is faked with `respx` and recorded files. Time is frozen. Edge cases: holidays, early closes, DST, bond-market holidays, short history, missing VIX, revised CPI, boundary values of each limit. Coverage gate 80%. | PASS |
| V. Data integrity | Macro values are exact `DECIMAL`. Measures (MA, volatility, RS, percentiles) are floats, which the constitution allows for derived values. UTC time stamps. Source and retrieval time on each external value. Point in time: as-of reads of spec 001 and macro vintages. Survivorship warning on breadth. No money values in this feature. | PASS |
| VI. Explainable and auditable | Each result stores its inputs and reasons. Each run records run ID, config version (hash), data date, times and result. Each brief shows run ID, config version, data date and disclaimer. | PASS |
| VII. Pluggable boundaries, simplicity | One port for each external source (FRED, Cboe VIX, put/call file, Fed calendar file). Vendor types stay in adapters. Spec 001 is used only through its API (plus `open_reader()`) and its refresh job, which only the CLI layer calls. Own small scheduler instead of a scheduler library. A second DuckDB file: see Complexity Tracking. | PASS with a justified deviation |
| VIII. STE | All documents of this feature are in STE. | PASS |
| US market rules | Sessions and brief times come from the XNYS calendar (DST, early closes). FRED rate limit and Cboe terms obeyed. "Not investment advice." on each brief and report. PDT, wash sale and options rules do not apply. | PASS |

**Post-design re-check (after Phase 1)**: PASS. The design adds one package, one store file and
four adapters. The deviations are in Complexity Tracking. After the architecture advice
(`reviews/architecture-advice.md`, all accepted), the re-check is still PASS: the changes make
connections short, make the analysis a catch-up and add read functions. They add no layer.

## Project Structure

### Documentation (this feature)

```text
specs/002-market-intelligence/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── decisions.md         # Owner decisions and open questions
├── contracts/
│   ├── read-api.md      # Interface for other features
│   ├── cli.md           # Owner commands
│   ├── config.md        # Configuration files and validation
│   ├── source-ports.md  # Ports and adapters for external sources
│   └── brief.md         # Brief sections, rules and limits
├── reviews/
│   ├── spec-advice.md
│   └── architecture-advice.md
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
config/
├── marketintel.example.yaml
├── fed_calendar.example.yaml
└── schema/marketintel.schema.json        # generated
src/strikelens/
├── config/
│   └── marketintel.py                    # pydantic model, load and validate, config hash
└── marketintel/
    ├── __init__.py
    ├── api.py                            # read API (contracts/read-api.md)
    ├── domain.py                         # Regime, BreadthResult, RotationRank, Notice ...
    ├── ports.py                          # Protocols (contracts/source-ports.md)
    ├── series.py                         # load split-adjusted closes into float arrays (R2, R3)
    ├── measures/                         # pure functions, no I/O
    │   ├── stats.py                      # SMA, slope, realized volatility, percentile
    │   ├── regime.py                     # trend and volatility rules, confirmation state
    │   ├── breadth.py                    # counts, A-D line, % above MA, new highs and lows
    │   ├── rotation.py                   # RS, RS score, RS momentum, rank, quadrant
    │   ├── crossasset.py                 # trend and change, credit-stress ratio
    │   ├── sentiment.py                  # term structure, percentiles, flags
    │   ├── macro.py                      # spreads, inversion state, as-of value
    │   └── posture.py                    # votes and result
    ├── adapters/
    │   ├── fred.py                       # FRED and ALFRED (series, vintages, release dates)
    │   ├── cboe_vix.py                   # Cboe daily history CSV files
    │   ├── putcall_file.py               # CSV import (R9)
    │   └── fed_calendar_file.py          # owner YAML file
    ├── store/
    │   ├── schema.sql                    # tables in data-model.md
    │   ├── db.py                         # connection, lock, migrations by version
    │   └── repositories.py
    ├── jobs/
    │   ├── sources_refresh.py            # macro, VIX, put/call refresh, Fed file → macro_event
    │   ├── analysis.py                   # catch-up + daily analysis → snapshot revision
    │   ├── history.py                    # full-range reads by member interval, late-input notices
    │   └── brief.py                      # wait rule, render, store, write file
    ├── brief/
    │   ├── render.py                     # sections from snapshot, word and line limits
    │   └── templates.py                  # fixed text templates
    ├── schedule_plan.py                  # pure: due and missed jobs from calendar + clock (R11)
    └── runtime.py                        # real step runner and Sleeper (decisions Q18)
src/strikelens/view/                      # local read-only view (US9, contracts/view.md)
├── app.py                                # Streamlit entry point and page menu
├── data.py                               # reads through the read APIs, maps errors to messages
└── pages/                                # one module per page: pure build() + thin render()
src/strikelens/cli/
├── intel.py                              # `strikelens intel ...`
└── intel_schedule.py                     # loop, time-outs, after-close chain incl. spec 001 refresh
tests/
├── marketintel/
│   ├── fakes.py                          # fake sources, fake spec 001 reader, FakeSleeper, FakeStepRunner, FakeStoreLockHolder (mypy --strict)
│   ├── builders.py                       # named market states, spec 001 store helper, IntelStoreBuilder
│   ├── conftest.py                       # clock default, intel store, CLI fixture
│   └── fixtures/                         # recorded FRED JSON, Cboe CSV, put/call CSV, calendar
├── unit/marketintel/
├── integration/marketintel/              # jobs + DuckDB in a temp folder + fake adapters
└── contract/marketintel/                 # pytest-bdd: read API, CLI and brief scenarios
    └── steps/
```

**Structure Decision**: One new subpackage `marketintel/` in the existing package. All
calculations are pure functions in `measures/`, so most tests are fast unit tests. Jobs join the
measures, the spec 001 API, the adapters and the store. The CLI module plugs into the existing
`strikelens` command. The three test levels and the traceability script of spec 001 stay the
same.

## Key Design Points

1. **One way in for prices.** `series.py` asks the spec 001 API for `Adjustment.SPLITS` bars
   (FR-007a) and turns the closes into float arrays by session. It keeps the API notices
   (stale, quarantine, history not available) and passes them to each result (FR-006).
2. **Pure measures.** Each rule of the spec table "Default limits" is one function with its
   limits as arguments from the configuration. The functions return a value and its reasons.
3. **Snapshot key.** A snapshot is keyed by (`data_date`, `config_version`). A second run with
   the same key changes nothing (FR-007). A rebuild with a new configuration adds rows with the
   new version and keeps the old rows (FR-050).
4. **Point in time.** The daily run reads spec 001 with `as_of` = the analysis time. Macro
   values use the vintage that was public at the `as_of` time: the release date plus the
   configured release time in ET (FR-027, decisions Q6). The history build
   uses the same functions over the full series, and records late inputs as notices (research
   R2, FR-049a).
5. **Catch-up and replay.** The analysis first makes each missing snapshot of the configuration
   version, in date order (FR-050a). The regime is a replay of the confirmation rule over the
   benchmark series from the end of the warm-up (FR-010a), and the A-D line is the sum of the
   stored daily net counts. So the daily run and the history build use one code path and give
   the same result for the same inputs (SC-005).
5a. **Snapshot revisions.** The snapshot key is (`data_date`, `config_version`, `revision`). An
   input fingerprint decides if a re-run writes nothing (FR-007) or adds a revision (FR-007b).
5b. **Short connections.** Each job step opens the spec 001 reader with `open_reader()` and its
   own store, and closes both at the end of the step (FR-060, research R15).
6. **Brief is a view of the snapshot.** The brief reads only the stored snapshot, so each number
   in it matches the snapshot (SC-003). Its sections, limits and texts are in
   [contracts/brief.md](./contracts/brief.md).
7. **Schedule.** `schedule_plan.py` is pure: from the calendar, the clock and the job records,
   it gives the jobs that are due or missed (FR-055). The loop in `cli/intel_schedule.py` checks
   each 60 seconds, runs the after-close chain (spec 001 refresh → source refresh → analysis)
   and the brief job, with a time-out on each step (FR-058). A failed step gives notices and the
   chain continues (FR-056, FR-057). Tests drive 20 sessions with a frozen clock (SC-001).
   Two ports make time testable (decisions Q18): a **step runner** (runs a step with a
   time-out and a cancel token; the store-open helpers raise `StepCancelled` after the
   time-out) and a **Sleeper** (the real one sleeps; the fake one moves the `FakeClock`). The
   loop has a stop condition (`until` or `max_checks`). The CLI app context (the
   `cli/context.py` hook) holds the clock, the Sleeper, the step runner and the stop condition
   for each `intel` command, `brief write` included, so tests can inject them. The brief job (decisions
   Q19) starts a missing analysis as its own background step with its own time-out, checks for
   the snapshot through the Sleeper up to brief time + 30 minutes, then writes the brief with
   the busy retries. Wait rules: the job checks each `schedule.check_seconds` from the brief
   time, plus a last check at the deadline (a snapshot that exists at the deadline is used). A
   check that gets `StoreBusyError` counts as "no snapshot yet" and does not retry. After the
   wait, the job reads, renders and writes in one store session with the busy retries. The history build writes in batches and holds the intel store for 5
   seconds or less each (decisions Q8).

8. **Local view (User Story 9).** A read-only Streamlit app in `src/strikelens/view/`
   (contracts/view.md). It reads only through the read APIs (FR-062), so it needs no new store
   access path. Each page module has a pure `build()` that turns read API results into a page
   model (unit tests) and a thin `render()` (Streamlit `AppTest` checks at the ui layer, plus a
   manual check of each page in quickstart Part B). Each story phase ends with its page, so the
   owner can check each story by hand (owner request 2026-12-16). `strikelens intel view` starts
   it on 127.0.0.1.

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|------------|--------------------------------------|
| A second DuckDB file (`data/marketintel.duckdb`). | FR-001: spec 002 reads spec 001 only through its API. Its own file keeps the two schemas and the two lock files apart. Short connections (FR-060) stop the two files from blocking each other. | New tables in the spec 001 file couple the two schemas and the two lock files. |
| One addition to the spec 001 read API (`open_reader()`). | SA-1: the spec 001 module keeps one reader for the process, which blocks the refresh writer in the schedule process. | Reaching into `Store` and `MarketDataReader` from spec 002 breaks FR-001. |
| Own small scheduler, not APScheduler (TECH_NOTES). | Two jobs on calendar times only. | A library adds a dependency and a job store for two jobs. Spec 012 can replace the loop. |
| The put/call ratio has only a file import adapter. | No free, stable, downloadable source exists after October 2019 (research R9). Scraping a web page can break the vendor terms. | A scraper is fragile and can break the Cboe terms of use. The owner decides on O-3. |
