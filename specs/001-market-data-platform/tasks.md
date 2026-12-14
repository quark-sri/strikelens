---

description: "Task list for the market data platform (spec 001)"
---

> **STALE**: made before test review round 2 and the Gherkin feature files. Make it again
> with `/speckit-tasks` before `/speckit-implement`.


# Tasks: Market Data Platform

**Input**: Design documents from `/specs/001-market-data-platform/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Tests are REQUIRED. Constitution IV requires test-first work, tests for each
acceptance scenario, no real vendor calls, a frozen clock and 80% coverage. In each phase, write
the test tasks first and check that they fail before the implementation tasks start.

**Organization**: Tasks are grouped by user story. Each story can be tested alone.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an open task).
- **[Story]**: The user story of the task (US1 to US7).
- Each task names its file paths.
- "data-model.md `entity.field`" means the canonical field definition in
  [data-model.md](./data-model.md). The task must obey that definition.

## Path Conventions

Single project: `src/strikelens/`, `tests/`, `config/` at the repository root (see plan.md).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [ ] T001 Create `pyproject.toml` for `uv`: Python 3.12+, package `strikelens` in `src/`, the dependencies and test tools in plan.md Technical Context, the script entry `strikelens = "strikelens.cli.main:app"`, `ruff` settings, `mypy --strict` for `src/`, and `pytest` settings with `--cov=strikelens --cov-fail-under=80`
- [ ] T002 [P] Create the package folders and empty `__init__.py` files in the plan.md Source Code tree: `src/strikelens/{config,core,calendar,marketdata,marketdata/adapters,marketdata/store,marketdata/ingest,marketdata/quality,cli}/` and `tests/{unit,integration,contract,fixtures}/`
- [ ] T003 [P] Create `.env.example` with the empty keys `ALPACA_API_KEY_ID`, `ALPACA_API_SECRET_KEY`, `TIINGO_API_TOKEN` (contracts/config.md). Check that `.gitignore` excludes `.env` and `data/`
- [ ] T004 [P] Create `tests/conftest.py` with fixtures: a frozen UTC clock, a temporary DuckDB file, a loaded test configuration, and a `respx` router that blocks all real HTTP calls (constitution IV)
- [ ] T005 [P] Create `.github/workflows/ci.yml` that runs `ruff check`, `ruff format --check`, `mypy --strict src/` and `pytest` with the coverage gate (constitution merge gate)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Configuration, time, calendar adapter, domain types, ports, store and CLI frame.
All stories need these parts.

**⚠️ CRITICAL**: No user story work can start until this phase is complete.

### Tests for the foundation (write first, they must fail)

- [ ] T006 [P] Write configuration tests in `tests/unit/test_config.py`: the example file loads; an unknown key, a percent ≤ 0, the same primary and fallback source, and a watchlist longer than `watchlist_max` each fail with a message that names the file, the field and the reason; the config hash is stable for the same content (contracts/config.md Validation rules)
- [ ] T007 [P] Write time tests in `tests/unit/test_timeutil.py`: a naive `datetime` is rejected; UTC to US Eastern conversion is correct on both sides of the March and November daylight saving time changes (FR-012)
- [ ] T008 [P] Write calendar adapter tests in `tests/unit/test_calendar_adapter.py`: `is_session`, `sessions`, `open_close_utc` for a normal day, and a date in `extra_closures` is closed (research R5)
- [ ] T009 [P] Write rate limit and retry tests in `tests/unit/test_ratelimit.py`: the token bucket waits when it is empty (frozen clock); HTTP 429 and 5xx retry with back-off up to `max_retries` and then raise `SourceUnavailable` (contracts/vendor-ports.md Adapter rules 1 and 5)
- [ ] T010 [P] Write store tests in `tests/integration/test_store_schema.py`: the schema creates all tables; the database rejects rows that break the constraints of data-model.md `daily_bar.open`, `daily_bar.high`, `daily_bar.low`, `daily_bar.close`, `daily_bar.volume`, `corporate_action.split_from`, `corporate_action.split_to`, `corporate_action.cash_amount` and the unique key of `corporate_action`; a second writer fails on the lock file

### Implementation for the foundation

- [ ] T011 Implement the configuration model in `src/strikelens/config/marketdata.py`: `pydantic` models for contracts/config.md with `extra="forbid"`, load from YAML, secrets from the environment, errors that name file, field and reason, and `config_version()` as the SHA-256 hash of the validated configuration
- [ ] T012 [P] Create `config/marketdata.example.yaml` with all the default values in contracts/config.md and the full list of about 50 sector and asset ETFs and the 50 cross-check symbols
- [ ] T013 Add a schema export in `src/strikelens/config/schema_export.py` that writes `config/schema/marketdata.schema.json`, and a test in `tests/unit/test_config_schema.py` that fails when the committed schema is out of date
- [ ] T014 [P] Implement `src/strikelens/core/clock.py` (an injectable UTC clock) and `src/strikelens/core/timeutil.py` (aware-datetime guard, UTC ↔ US Eastern conversion)
- [ ] T015 [P] Implement `src/strikelens/core/logging.py`: `structlog` key-value JSON logs to `logs/`, with `run_id` bound to each log line of a run
- [ ] T016 [P] Implement the `XnysCalendar` adapter in `src/strikelens/calendar/xnys.py`: wrap `exchange_calendars` (`XNYS`), add `extra_closures` from configuration, return UTC datetimes; keep `pandas` inside this file (plan.md Complexity Tracking)
- [ ] T017 [P] Implement the domain types in `src/strikelens/marketdata/domain.py`: `Adjustment`, `NoticeCode`, `Notice`, `Bar`, `BarsResult`, `ActionsResult`, `MembersResult`, `Session`, `RawBar`, `RawAction`, `RawAsset`, `MembershipData`, and the errors `InvalidRequestError`, `StoreUnavailableError`, `SourceUnavailable` (contracts/read-api.md Types, contracts/vendor-ports.md)
- [ ] T018 [P] Implement the ports in `src/strikelens/marketdata/ports.py`: `DailyBarSource`, `IntradayBarSource`, `CorporateActionSource`, `AssetSource`, `MembershipSource`, `TradingCalendar` as `typing.Protocol` (contracts/vendor-ports.md)
- [ ] T019 [P] Implement the token bucket and the HTTP retry helper in `src/strikelens/marketdata/adapters/ratelimit.py` with limits from configuration (FR-021, research R10)
- [ ] T020 Write the DuckDB schema in `src/strikelens/marketdata/store/schema.sql` for all 11 tables of data-model.md, with the types, enums, keys and CHECK constraints of: `security.sid`, `security.security_type`, `security.name`, `security.history_status`; `ticker_history.ticker`, `ticker_history.valid_from`, `ticker_history.valid_to`; `daily_bar.sid`, `daily_bar.session_date`, `daily_bar.open`, `daily_bar.high`, `daily_bar.low`, `daily_bar.close`, `daily_bar.volume`, `daily_bar.quality_status`; `intraday_bar.interval`, `intraday_bar.start_utc`, `intraday_bar.quality_status`; `bar_revision.old_values`, `bar_revision.new_values`, `bar_revision.changed_at`; `corporate_action.action_type`, `corporate_action.ex_date`, `corporate_action.split_from`, `corporate_action.split_to`, `corporate_action.cash_amount`, `corporate_action.needs_review`, `corporate_action.known_at`; `index_membership.index_code`, `index_membership.start_date`, `index_membership.end_date`; `index_history_coverage.index_code`, `index_history_coverage.full_history_from`, `index_history_coverage.method`; `membership_snapshot.index_code`, `membership_snapshot.snapshot_date`; `quality_item.target`, `quality_item.check_name`, `quality_item.severity`, `quality_item.status`, `quality_item.decided_by`, `quality_item.decided_at`, `quality_item.decision_note`; `ingestion_run.run_id`, `ingestion_run.run_type`, `ingestion_run.result`, `ingestion_run.checkpoint`, `ingestion_run.config_version`. Each data table has `source` and `retrieved_at` (FR-022)
- [ ] T021 Implement `src/strikelens/marketdata/store/db.py`: open the DuckDB file from configuration, apply `schema.sql` with a schema version number, a lock file for writers (exit code 4 in contracts/cli.md), and a read-only open for readers
- [ ] T022 Implement the base repositories in `src/strikelens/marketdata/store/repositories.py`: create and look up `security`; resolve a ticker to a `sid` on a date with data-model.md `ticker_history.valid_from` and `ticker_history.valid_to` (no overlapping periods); create, update and finish an `ingestion_run` with a ULID `run_id`, `config_version`, `result`, `counts` and `checkpoint` (FR-023)
- [ ] T023 Implement the CLI frame in `src/strikelens/cli/main.py` and `src/strikelens/cli/data.py`: a `typer` app with the `data` group, configuration load at start-up, the exit code table of contracts/cli.md, `--json` output, report times in US Eastern time, and the line "Not investment advice." at the end of each report

**Checkpoint**: The foundation is ready. User story work can start.

---

## Phase 3: User Story 1 - Load and keep clean daily history (Priority: P1) 🎯 MVP

**Goal**: A resumable backfill loads 10 years of raw daily bars and corporate actions, with
provenance. Other features read raw or adjusted bars through the read API. The request must
name the adjustment.

**Independent Test**: Run a backfill with recorded vendor data for a small test universe. Check
the bar count for each session, the split and dividend adjustments, the provenance of each bar,
the resume after a stop, and the rejection of a request with no adjustment.

**Universe in this story**: the configured ETFs, the watchlist and the `--symbols` option.
Index members come in US5.

### Tests for User Story 1 (write first, they must fail)

- [ ] T024 [P] [US1] Record vendor fixtures in `tests/fixtures/alpaca/` (multi-symbol daily bars with a next-page token, assets, corporate actions with the NVDA 4-for-1 split on 2021-07-20 and 10-for-1 split on 2024-06-10, cash dividends, a spin-off) and in `tests/fixtures/tiingo/` (daily bars with `divCash` and `splitFactor`). Remove keys and personal data from the files
- [ ] T025 [P] [US1] Write adjustment tests in `tests/unit/test_adjustment.py`: a 4-for-1 split divides past prices by 4 and multiplies volume by 4; a 1-for-10 reverse split; a cash dividend uses the factor `1 − D / C_prev`; a special dividend; several actions together; `hypothesis` properties (raw values never change, the result is rounded to 6 decimal places, the adjusted close on the last session equals the raw close); only actions with `known_at ≤ as_of` count (research R4, FR-033)
- [ ] T026 [P] [US1] Write Alpaca adapter contract tests in `tests/contract/test_alpaca_adapter.py`: requests send `adjustment=raw` and `feed=sip`; the request end is 15 minutes or more in the past; pagination; prices are `Decimal`; each `RawBar` has `source` and `retrieved_at`; a bar for a session that is not complete is not returned (FR-019); a time stamp with no time zone is rejected; HTTP 429 retries and then raises `SourceUnavailable`
- [ ] T027 [P] [US1] Write Tiingo adapter contract tests in `tests/contract/test_tiingo_adapter.py`: raw OHLCV mapping, `divCash` and `splitFactor` mapped to `RawAction`, the rate limit from configuration, provenance on each record
- [ ] T028 [P] [US1] Write backfill integration tests in `tests/integration/test_backfill.py` for user story 1 scenarios 1, 4 and 5: 10 years or from the listing date (an IPO inside the window has no gaps before the listing date); each stored bar has `source` and `retrieved_at` (SC-008); a stopped backfill resumes from its checkpoint with no duplicate bars; when the primary source fails for a symbol, the fallback fills it and the bar has `source = tiingo` (FR-021b); the run record has its counts (FR-023)
- [ ] T029 [P] [US1] Write an adjustment reference test in `tests/integration/test_adjustment_reference.py`: for a recorded sample of 50 symbols with splits or dividends, adjusted closes match the recorded reference values within 0.01% (SC-003)
- [ ] T030 [P] [US1] Write read API contract tests in `tests/contract/test_read_api.py` for user story 1 scenario 6: a call to `get_daily_bars` with no `adjustment` raises `TypeError`; a bad value raises `InvalidRequestError` with the three allowed values in the message; `BarsResult.adjustment` equals the request; a naive `datetime` is rejected; an unknown symbol gives the `UNKNOWN_SYMBOL` notice (contracts/read-api.md Rules 1, 6 and 7)

### Implementation for User Story 1

- [ ] T031 [P] [US1] Implement the factor math in `src/strikelens/marketdata/adjustment.py` with exact `Decimal` values: backward split factors from data-model.md `corporate_action.split_from` and `corporate_action.split_to`, dividend factors from `corporate_action.cash_amount` and the raw close before `corporate_action.ex_date`, volume with the inverse split factor, a filter on `corporate_action.known_at`, and rounding to 6 decimal places (research R4)
- [ ] T032 [P] [US1] Implement daily bars, assets and corporate actions in `src/strikelens/marketdata/adapters/alpaca.py` (contracts/vendor-ports.md): map vendor fields to `RawBar`, `RawAsset` and `RawAction`; keep vendor types in this file; use the rate limiter and retry helper
- [ ] T033 [P] [US1] Implement `src/strikelens/marketdata/adapters/tiingo.py`: daily bars, and `divCash` and `splitFactor` as `RawAction` records for the cross-check (research R2, R3)
- [ ] T034 [US1] Add the daily-bar and action writes to `src/strikelens/marketdata/store/repositories.py`: idempotent upsert of `daily_bar` by (data-model.md `daily_bar.sid`, `daily_bar.session_date`); upsert of `corporate_action` by its unique key, with data-model.md `corporate_action.needs_review` set to true when an action has no adjustment factor; create `security` rows from assets with data-model.md `security.history_status`, `security.listed_on` and `security.delisted_on`, and the first `ticker_history` row
- [ ] T035 [US1] Implement the primary-to-fallback flow in `src/strikelens/marketdata/ingest/fallback.py`: on `SourceUnavailable` or a missing session, ask the fallback source and record the source of each bar (FR-021b); count `fallback_used` in the run
- [ ] T036 [US1] Implement the backfill in `src/strikelens/marketdata/ingest/backfill.py`: the window from `history.daily_years`, each symbol from its listing date when later, only complete sessions from the calendar, a checkpoint in data-model.md `ingestion_run.checkpoint` after each batch, `--resume` from that checkpoint, and the run counts (FR-016, FR-023)
- [ ] T037 [US1] Implement `get_daily_bars` and `get_corporate_actions` in `src/strikelens/marketdata/api.py`: `adjustment` is keyword-only with no default, the result states the adjustment, `as_of` filters by `retrieved_at` and `known_at`, all inputs are time-zone aware, unknown symbols give a notice (contracts/read-api.md, FR-032, FR-032a, FR-033)
- [ ] T038 [US1] Add `strikelens data backfill [--symbols] [--from] [--resume]` to `src/strikelens/cli/data.py`: print the run ID and the counts; use the exit codes in contracts/cli.md

**Checkpoint**: User story 1 works alone. The MVP data history exists.

---

## Phase 4: User Story 2 - Use the official NYSE trading calendar (Priority: P1)

**Goal**: All features get trading sessions and open and close times from one calendar. The
calendar is correct for holidays, early closes, daylight saving time and unplanned closures.

**Independent Test**: Compare the calendar answers with a fixed table of known NYSE dates.

### Tests for User Story 2 (write first, they must fail)

- [ ] T039 [P] [US2] Create `tests/fixtures/calendar/xnys_known_dates.csv` from the published NYSE calendar for 2016 to 2026: all holidays, all early closes (13:00 ET), the first session after each daylight saving time change, and the unplanned closures 2018-12-05 and 2025-01-09
- [ ] T040 [P] [US2] Write table tests in `tests/unit/test_calendar.py` for each row of the fixture (SC-002) and for user story 2 scenarios 1 to 5: a holiday is closed; the day after Thanksgiving closes at 13:00 ET; the open after the change to daylight saving time is 13:30 UTC; an unplanned closure is closed; `sessions(start, end)` gives the list with open and close times
- [ ] T041 [P] [US2] Write calendar contract tests in `tests/contract/test_cli_calendar.py`: the read API functions `is_session`, `sessions`, `session_open_close` and `last_closed_session` (contracts/read-api.md), and the `--json` output of `strikelens data calendar` with ET and UTC times and the early-close mark
- [ ] T042 [P] [US2] Write a guard test in `tests/unit/test_no_fixed_session_times.py` that fails when a file in `src/strikelens/` outside `calendar/` contains the fixed session times "09:30", "9:30", "16:00" or "4:00 PM" (FR-011)

### Implementation for User Story 2

- [ ] T043 [US2] Add the calendar functions `is_session`, `sessions`, `session_open_close` and `last_closed_session` to `src/strikelens/marketdata/api.py`, with the injectable clock for "now" (FR-010, FR-011)
- [ ] T044 [US2] Add `strikelens data calendar [--from] [--to]` to `src/strikelens/cli/data.py` (contracts/cli.md)

**Checkpoint**: User stories 1 and 2 work alone.

---

## Phase 5: User Story 3 - Find bad data and put it in quarantine (Priority: P1)

**Goal**: After each backfill or refresh, quality checks find gaps, stale prices, bad values and
unexplained large moves. Bad data goes to quarantine with a reason. Readers never get it. The
owner can accept or replace it.

**Independent Test**: Load recorded data with known defects. Check that each defect is found
with the correct reason and that the read API does not return it.

### Tests for User Story 3 (write first, they must fail)

- [ ] T045 [P] [US3] Create `tests/fixtures/quality/defects.json` with one case for each check: a missing session, 5 sessions with the same close and volume 0, a negative price, a high below the low, negative volume, a bar on a closed day, an intraday time stamp with no time zone, a 60% drop that the fallback does not show, a 30% move that the fallback confirms, a halted gap, a special dividend larger than 10%, and a split ratio that differs between the two sources
- [ ] T046 [P] [US3] Write unit tests for each check in `tests/unit/test_quality_checks.py` with the defaults in research R11: `gap`, `stale_price`, `non_positive_price`, `invalid_ohlc`, `negative_volume`, `closed_day_bar`, `missing_timezone`, `large_move`; the special dividend day is not a large move; limits come from configuration (FR-025, FR-026)
- [ ] T047 [P] [US3] Write integration tests in `tests/integration/test_quarantine.py` for user story 3 scenarios 1 to 7: gap recorded; invalid OHLC and non-positive price quarantined with their reasons; stale price marked; an unexplained large move quarantined; a large move that the fallback confirms is accepted with the note "large move confirmed by fallback source" (FR-025a); owner accept and replace record the decision, the person and the time (FR-029); a halted gap is a gap and not quarantine; a split ratio that differs between sources is quarantined; 100% of the defects in the fixture are found (SC-006)
- [ ] T048 [P] [US3] Add read API tests to `tests/contract/test_read_api.py`: a quarantined bar is never returned, and the result has a `QUARANTINED_GAP` notice with its date (contracts/read-api.md Rule 2, FR-028)

### Implementation for User Story 3

- [ ] T049 [US3] Implement the checks in `src/strikelens/marketdata/quality/checks.py`, one function for each `check_name` in T046. Each function returns findings with data-model.md `quality_item.check_name`, `quality_item.severity`, `quality_item.reason` and `quality_item.values`. Limits come from configuration
- [ ] T050 [US3] Implement the large-move confirmation in `src/strikelens/marketdata/quality/checks.py`: for a move above `large_move_pct` with no corporate action, ask the fallback source; within `large_move_confirm_tolerance_pct` set data-model.md `daily_bar.quality_status` to `confirmed_large_move` with the note; else quarantine (FR-025a)
- [ ] T051 [US3] Implement `src/strikelens/marketdata/quality/quarantine.py`: write `quality_item` rows; set data-model.md `daily_bar.quality_status` to `quarantined` for `severity = quarantine`; owner `accept` sets `accepted_by_owner`; owner `replace` writes the new bar and the old values to `bar_revision`; enforce the transitions of data-model.md `quality_item.status` and require `quality_item.decided_by`, `quality_item.decided_at` and `quality_item.decision_note` for `accepted` and `replaced` (FR-027, FR-029)
- [ ] T052 [US3] Implement the corporate action cross-check in `src/strikelens/marketdata/quality/checks.py`: compare the split ratios and the dividend amounts from the primary source with the Tiingo `splitFactor` and `divCash`; quarantine a disagreement; flag actions with data-model.md `corporate_action.needs_review` for review (research R3)
- [ ] T053 [US3] Run the checks at the end of each backfill in `src/strikelens/marketdata/ingest/backfill.py` and add the quarantine count to the run (FR-024)
- [ ] T054 [US3] Change `get_daily_bars` in `src/strikelens/marketdata/api.py` to return only bars with data-model.md `daily_bar.quality_status` in (`clean`, `confirmed_large_move`, `accepted_by_owner`), and to add a `QUARANTINED_GAP` notice (FR-028)
- [ ] T055 [US3] Add `strikelens data check`, `data quarantine list [--open]`, `data quarantine accept ITEM_ID --note` and `data quarantine replace ITEM_ID --file --note` to `src/strikelens/cli/data.py`; take the user name from the environment (contracts/cli.md)

**Checkpoint**: All P1 stories work. The phase 1 milestone ("clean history") can be checked.

---

## Phase 6: User Story 4 - Daily refresh adds only new data (Priority: P2)

**Goal**: After each close, the refresh adds only new sessions and new corporate actions. A
second run changes nothing. Vendor corrections keep the old value. When a refresh fails, readers
get the last clean data with a stale flag.

**Independent Test**: Start from a history that ends on day N. Refresh with recorded data for
day N+1. Run it again and check that nothing changes.

### Tests for User Story 4 (write first, they must fail)

- [ ] T056 [P] [US4] Write refresh integration tests in `tests/integration/test_refresh.py` for user story 4 scenarios 1 to 5: only the new session is added; a second run reports "no new data" and changes 0 records (SC-005); a new split changes the adjusted history and not the raw history; a closed day reports "market closed"; a vendor correction keeps the old and the new value with the change time (FR-020); a refresh before the close stores no bar for the open session (FR-019); when both sources fail, the run result is `failed` and no partial bar is written; the cross-check sample records a difference above `tolerance_pct` for review (FR-021c)
- [ ] T057 [P] [US4] Write a stale-data test in `tests/contract/test_read_api.py`: after a failed refresh, each answer has the `STALE_DATA` notice and `last_complete_session`, and no call fails (contracts/read-api.md Rule 3, SC-008a); an `as_of` read before a correction returns the old value (FR-033)

### Implementation for User Story 4

- [ ] T058 [US4] Add the revision logic to `src/strikelens/marketdata/store/repositories.py`: a write with the same values changes nothing; a write with different values updates the bar and writes data-model.md `bar_revision.old_values`, `bar_revision.new_values` and `bar_revision.changed_at` (FR-018, FR-020)
- [ ] T059 [US4] Implement the refresh in `src/strikelens/marketdata/ingest/refresh.py`: compute the sessions after the last stored session up to `last_closed_session()`; report `market_closed` or `no_new_data` in data-model.md `ingestion_run.result`; load new corporate actions; use the fallback flow; run the quality checks; run the cross-check sample and write a `quality_item` with `severity = warning` for a difference above the tolerance (FR-017, FR-021c)
- [ ] T060 [US4] Add `last_complete_session` and the `STALE_DATA` notice to the results of `src/strikelens/marketdata/api.py`, and apply `bar_revision.changed_at` in `as_of` reads (FR-032b, FR-033)
- [ ] T061 [US4] Add `strikelens data refresh` to `src/strikelens/cli/data.py` with the exit codes and messages in contracts/cli.md

**Checkpoint**: The data stays current each day.

---

## Phase 7: User Story 5 - Point-in-time index membership (Priority: P2)

**Goal**: For any past date, a feature can get the members of the S&P 500, the Nasdaq 100 or
the Russell 1000 on that date, with a survivorship bias warning before the first date of full
history.

**Independent Test**: Load recorded membership files with known changes. Ask for the members
before and after each change.

### Tests for User Story 5 (write first, they must fail)

- [ ] T062 [P] [US5] Create recorded membership fixtures in `tests/fixtures/membership/`: an S&P 500 change list, a Nasdaq 100 change list, a Russell 1000 ETF holdings file, a delisted member, and a ticker change
- [ ] T063 [P] [US5] Write membership adapter contract tests in `tests/contract/test_membership_adapters.py`: each parser reads its fixture; the member-count check stops the loader and reports the dates when the count is out of range (S&P 500: 500–505, Nasdaq 100: 100–103) (research R6)
- [ ] T064 [P] [US5] Write integration tests in `tests/integration/test_membership.py` for user story 5 scenarios 1 to 4: a stock is not a member the day before it joins; a delisted stock gives its history or `HISTORY_NOT_AVAILABLE` with a survivorship warning; a date before the first date of full history gives `SURVIVORSHIP_BIAS`; a ticker change gives one continuous history; each new Russell 1000 snapshot adds to the history; members are correct on 100% of the dates before and after each change in the fixture (SC-009)

### Implementation for User Story 5

- [ ] T065 [P] [US5] Implement `src/strikelens/marketdata/adapters/membership_change_list.py`: parsers `sp500_changes` and `ndx_changes` from the configured source; the source version goes into the provenance
- [ ] T066 [P] [US5] Implement `src/strikelens/marketdata/adapters/membership_etf_holdings.py`: parser `etf_holdings_csv` for the Russell 1000 snapshot
- [ ] T067 [US5] Implement `src/strikelens/marketdata/ingest/membership.py`: build the history backward from today's list and the changes into data-model.md `index_membership.start_date` and `index_membership.end_date`; save each snapshot in `membership_snapshot` by data-model.md `membership_snapshot.index_code` and `membership_snapshot.snapshot_date`; set data-model.md `index_history_coverage.full_history_from` and `index_history_coverage.method` for each index (FR-013a–c); close and open `ticker_history` periods on ticker changes; set data-model.md `security.history_status` to `not_available` for a delisted member with no source history (FR-008)
- [ ] T068 [US5] Add `get_index_members` and `get_universe` to `src/strikelens/marketdata/api.py` with the `SURVIVORSHIP_BIAS` notice (FR-014, FR-015), and add the `HISTORY_NOT_AVAILABLE` notice to `get_daily_bars`
- [ ] T069 [US5] Add `strikelens data membership refresh` to `src/strikelens/cli/data.py`, and change `src/strikelens/marketdata/ingest/backfill.py` and `src/strikelens/marketdata/ingest/refresh.py` to resolve the universe from the configured indexes with `get_universe` (FR-001)

**Checkpoint**: Backtests can ask for members on past dates.

---

## Phase 8: User Story 6 - See the data status for a symbol (Priority: P2)

**Goal**: The owner sees the full data status of any symbol and a summary of the universe.

**Independent Test**: Load recorded data with known gaps and quarantine items. Ask for the
status. Check each fact.

### Tests for User Story 6 (write first, they must fail)

- [ ] T070 [P] [US6] Write CLI contract tests in `tests/contract/test_cli_status.py` for user story 6 scenarios 1 to 3: `data status SYMBOL --json` has the first and last bar dates, the last refresh time in ET, the source, the gap count, the open quarantine items with reasons, the corporate actions, the index memberships and the notices; an untracked symbol prints "is not tracked" with exit code 0; `data summary --json` has the counts of current, stale, gapped and quarantined symbols and the last run of each type; each text report ends with "Not investment advice."; status for one symbol in a 1,100-symbol test database takes less than 2 seconds (SC-007)

### Implementation for User Story 6

- [ ] T071 [US6] Implement `src/strikelens/marketdata/status.py`: symbol status and universe summary from `security`, `daily_bar`, `quality_item`, `ingestion_run`, `corporate_action` and `index_membership` (FR-030, FR-031)
- [ ] T072 [US6] Add `strikelens data status SYMBOL [--json]` and `strikelens data summary [--json]` to `src/strikelens/cli/data.py` with the layout in contracts/cli.md

**Checkpoint**: The owner can see data problems early.

---

## Phase 9: User Story 7 - Intraday bars for watchlist stocks (Priority: P3)

**Goal**: The watchlist symbols get 5-minute and 1-hour bars for the regular session, with the
same calendar, provenance and quality checks as daily bars.

**Independent Test**: Add 2 symbols to the watchlist. Load recorded intraday data for an
early-close day and a normal day. Check the bars and the checks.

### Tests for User Story 7 (write first, they must fail)

- [ ] T073 [P] [US7] Record Alpaca intraday fixtures in `tests/fixtures/alpaca/intraday/` for a normal day and the early close on 2025-11-28, for the 5-minute and 1-hour intervals
- [ ] T074 [P] [US7] Write integration tests in `tests/integration/test_intraday.py` for user story 7 scenarios 1 to 3: the refresh stores both intervals for watchlist symbols only; no bar starts at or after the early close; a symbol removed from the watchlist gets no new bars and keeps its stored bars; history depth follows `history.intraday_days`; `get_intraday_bars` needs `adjustment`

### Implementation for User Story 7

- [ ] T075 [US7] Add the `IntradayBarSource` method to `src/strikelens/marketdata/adapters/alpaca.py` for the `5m` and `1h` intervals
- [ ] T076 [US7] Add the intraday writes to `src/strikelens/marketdata/store/repositories.py` by (data-model.md `intraday_bar.sid`, `intraday_bar.interval`, `intraday_bar.start_utc`), with the revision logic of T058, and reject a bar whose data-model.md `intraday_bar.start_utc` is not inside the regular session of its day
- [ ] T077 [US7] Add the intraday refresh to `src/strikelens/marketdata/ingest/refresh.py` and the `--intraday` option to `strikelens data refresh` in `src/strikelens/cli/data.py`; run the quality checks on intraday bars
- [ ] T078 [US7] Add `get_intraday_bars` to `src/strikelens/marketdata/api.py` with the same adjustment, quarantine and stale rules as daily bars

**Checkpoint**: All user stories work alone.

---

## Phase 10: Polish & Cross-Cutting Concerns

**Purpose**: Checks and documents that cover more than one story

- [ ] T079 [P] Write a guard test in `tests/unit/test_package_rules.py`: no `print(` in `src/strikelens/` (constitution VII); no API key pattern in the repository files; no vendor module import outside `marketdata/adapters/` and `calendar/`
- [ ] T080 [P] Write a timing test in `tests/integration/test_refresh_performance.py` (marker `slow`): a refresh of 1,100 symbols with fake adapters and no rate-limit waits finishes in less than 5 minutes, so that the real refresh can meet SC-004 within the vendor limits
- [ ] T081 [P] Add a "Market data" section to `README.md`: set-up, `.env` keys, the `strikelens data` commands, and the free-source limits
- [ ] T082 [P] Update `docs/HANDOFF.md` with the status of spec 001, the decisions of the clarify and plan steps, and the next step (spec 002)
- [ ] T083 Write a constitution PATCH proposal in `docs/proposals/constitution-exact-decimal-prices.md` for the owner to review: allow exact `DECIMAL` prices with 4 decimal places (plan.md Complexity Tracking). Do not change `.specify/memory/constitution.md` without the owner's approval
- [ ] T084 Run `ruff check`, `ruff format --check`, `mypy --strict src/` and `pytest --cov` and fix all findings until the coverage is 80% or more
- [ ] T085 Run quickstart.md Part A and record the result in `specs/001-market-data-platform/quickstart.md`. Part B is a manual check for the owner

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: needs Setup. Blocks all user stories.
- **User stories (Phases 3 to 9)**: need Foundational. Do them in priority order:
  US1 → US2 → US3 → US4 → US5 → US6 → US7.
- **Polish (Phase 10)**: needs all stories that you want to deliver.

### User Story Dependencies

- **US1 (P1)**: needs only Foundational.
- **US2 (P1)**: needs only Foundational (the calendar adapter T016). It can run in parallel with US1.
- **US3 (P1)**: needs US1 (bars to check, and the fallback flow T035).
- **US4 (P2)**: needs US1 and US3 (the refresh runs the checks).
- **US5 (P2)**: needs only Foundational for T062–T068. T069 changes the backfill and the refresh, so it needs US1 and US4.
- **US6 (P2)**: needs US1 and US3. It shows membership and refresh data when US4 and US5 are done.
- **US7 (P3)**: needs US1, US3 and US4 (it extends the refresh).

### Within Each User Story

- Tests first. They must fail before the implementation starts.
- Adapters and math before repositories, repositories before ingest, ingest before the read API
  and the CLI.
- Finish a story before the next priority.

### Parallel Opportunities

- Setup: T002–T005.
- Foundational tests: T006–T010. Foundational implementation: T012, T014–T019.
- US1: tests T024–T030 together; then T031, T032 and T033 together.
- US2 can run at the same time as US1.
- US3: tests T045–T048 together.
- US5: T062–T064 together; then T065 and T066 together.
- Polish: T079–T082 together.

---

## Parallel Example: User Story 1

```bash
# All tests for user story 1 together:
Task: "Adjustment tests in tests/unit/test_adjustment.py"
Task: "Alpaca adapter contract tests in tests/contract/test_alpaca_adapter.py"
Task: "Tiingo adapter contract tests in tests/contract/test_tiingo_adapter.py"
Task: "Backfill integration tests in tests/integration/test_backfill.py"
Task: "Read API contract tests in tests/contract/test_read_api.py"

# Then the independent implementation parts together:
Task: "Factor math in src/strikelens/marketdata/adjustment.py"
Task: "Alpaca adapter in src/strikelens/marketdata/adapters/alpaca.py"
Task: "Tiingo adapter in src/strikelens/marketdata/adapters/tiingo.py"
```

## Parallel Example: User Story 5

```bash
Task: "Membership fixtures in tests/fixtures/membership/"
Task: "Membership adapter contract tests in tests/contract/test_membership_adapters.py"
Task: "Membership integration tests in tests/integration/test_membership.py"
# then
Task: "Change-list parsers in src/strikelens/marketdata/adapters/membership_change_list.py"
Task: "ETF holdings parser in src/strikelens/marketdata/adapters/membership_etf_holdings.py"
```

---

## Implementation Strategy

### MVP First (User Story 1, with US2 and US3)

1. Do Phase 1 (Setup) and Phase 2 (Foundational).
2. Do Phase 3 (US1). **Stop and check**: a backfill with recorded data passes all US1 tests.
3. Add US2 (calendar) and US3 (quality). Together, the three P1 stories give the phase 1
   milestone: clean daily history.

### Incremental Delivery

1. Setup + Foundational → the foundation is ready.
2. US1 → raw and adjusted history (MVP).
3. US2 → calendar correct for all edge cases.
4. US3 → clean data with quarantine.
5. US4 → the data stays current each day.
6. US5 → past index members for backtests.
7. US6 → status view for the owner.
8. US7 → intraday bars for the watchlist.

---

## Notes

- [P] tasks use different files and have no dependency on an open task.
- The [Story] label links each task to its user story.
- Check that each test fails before you write the code for it.
- Commit after each task or each small group of tasks.
- Stop at any checkpoint and test the story alone.
- Tests never call a real vendor. Part B of quickstart.md is the only real-source check, and the
  owner runs it by hand.
