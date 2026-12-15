---

description: "Task list for the market data platform (spec 001)"
---

# Tasks: Market Data Platform

**Input**: Design documents from `/specs/001-market-data-platform/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md,
decisions.md, and the reviewed test design (test-cases.md and `features/*.feature`, verdict
ACCEPT in test-case-review.md).

**Tests**: Tests are REQUIRED (constitution IV): test-first, no real vendor calls, a frozen clock,
80% coverage. In each phase, do the test tasks first and check that they fail before the
implementation tasks start.

**Test tasks and the test design**:
- Each test task names the `TC-NNN` cases that it implements. Each automated case is in exactly
  one test task. The scenario in `features/` is the oracle: its trigger and expected values.
- `[unit]` and `[integration]` tasks write plain pytest tests in `tests/unit/` or
  `tests/integration/`. Each test has `@pytest.mark.tc("TC-NNN")`.
- `[api]` tasks bind the `@api` scenarios of the named feature file with pytest-bdd in
  `tests/contract/`, and write their step definitions in `tests/contract/steps/<area>_steps.py`.
- The scenarios are high level (CLAUDE.md "BDD levels"). A test task may change the step text in
  the feature file so that it fits the step code. The meaning, the tags and the expected values
  must not change.
- Default clock: 2026-03-10T22:00:00Z, unless the scenario sets its own.
- `@lint` cases run in CI as lint scripts (T007). `@manual` cases go to the quickstart task
  (T104).

**Organization**: Tasks are grouped by user story. Each story can be tested alone.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an open task).
- **[Story]**: The user story of the task (US1 to US7).
- "data-model.md `entity.field`" means the canonical field definition in
  [data-model.md](./data-model.md). The task must obey that definition.

## Path Conventions

Single project: `src/strikelens/`, `tests/`, `config/`, `scripts/` at the repository root (see
plan.md).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization, the test frame and the CI gates.

- [X] T001 Create `pyproject.toml` for `uv`: Python 3.12+, package `strikelens` in `src/`, the dependencies and test tools in plan.md Technical Context plus `pytest-bdd` (docs/TECH_NOTES.md), the script entry `strikelens = "strikelens.cli.main:app"`, `ruff` settings, `mypy --strict`, and `pytest` settings: `--strict-markers`, `--cov=strikelens --cov-fail-under=80`, `bdd_features_base_dir = "specs/001-market-data-platform/features"`, and the registered markers `tc`, `req`, `unit`, `integration`, `api`, `ui`, `lint`, `manual`, `slow` and the area markers (one for each feature file)
- [X] T002 [P] Create the package folders and empty `__init__.py` files of the plan.md Source Code tree, and `tests/{unit,integration,contract,contract/steps,fixtures}/`
- [X] T003 [P] Create `.env.example` with the empty keys `ALPACA_API_KEY_ID`, `ALPACA_API_SECRET_KEY`, `TIINGO_API_TOKEN` (contracts/config.md). Check that `.gitignore` excludes `.env` and `data/`
- [X] T004 [P] Create `tests/conftest.py`: a frozen UTC clock fixture with the default 2026-03-10T22:00:00Z; a temporary DuckDB file; a loaded test configuration; a `respx` router that blocks all real HTTP calls (constitution IV); a `pytest_bdd_apply_tag` hook that maps `@TC-NNN` to `pytest.mark.tc("TC-NNN")` and the `@FR-`, `@SC-`, `@US`, `@EC-` and `@constitution` tags to `pytest.mark.req(...)`; and a collection filter so that `tests/contract` binds only the `@api` and `@ui` scenarios (test-cases.md Conventions)
- [X] T005 [P] Create `tests/fakes.py` (`FakeCalendar`, `FakeDailyBarSource`, `FakeCorporateActionSource`, `FakeClock`, `FakeTransport`, typed against the Protocols of contracts/vendor-ports.md) and `tests/builders.py` (a store builder that writes through the repositories, with named states such as `summary_five_symbols`)
- [X] T006 [P] Write `scripts/check_traceability.py`: read the tags in `specs/*/features/*.feature`; fail when a `@unit` or `@integration` case has no test with its `tc` marker in the folder of its layer, when a case is in two tests, when an `@api` case is not bound, or when a test has no `tc` marker (`tc("support")` is allowed for foundation support tests, T016a)
- [X] T007 [P] Create `.github/workflows/ci.yml` and the lint scripts: `ruff check`, `ruff format --check`, `mypy --strict src/ tests/fakes.py`, `scripts/check_traceability.py`, `scripts/lint_vendor_imports.py` (TC-057: no vendor module import outside `marketdata/adapters/` and `calendar/`), `scripts/lint_session_times.py` (TC-078: no fixed session time outside `calendar/`), `scripts/lint_package_rules.py` (no `print(` in `src/`, no API key pattern in the repository); pull requests run `pytest -m "not slow"` with the coverage gate; merges and the nightly job also run `-m slow`
- [ ] T008 [P] Owner research with the real services (not automated): find the first date of Alpaca corporate actions (TC-143) and the real Tiingo free-plan limits (TC-144). Record the results in research.md R2 and R10 and update contracts/config.md defaults when they differ

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Configuration, time, calendar adapter, domain types, ports, store and CLI frame.
All stories need these parts.

**⚠️ CRITICAL**: No user story work can start until this phase is complete.

### Tests for the foundation (write first, they must fail)

- [X] T009 [P] [unit] Configuration rules in `tests/unit/test_config.py`: TC-002, TC-003, TC-005, TC-006, TC-007, TC-008, TC-009, TC-150 (features/config.feature)
- [X] T010 [P] [integration] Configuration file load in `tests/integration/test_config_file.py`: TC-001 (features/config.feature)
- [X] T011 [P] [api] Bind the `@api` scenarios of features/config.feature in `tests/contract/test_config.py` with steps in `tests/contract/steps/config_steps.py`: TC-004
- [X] T012 [P] [unit] Time conversion in `tests/unit/test_timeutil.py`: TC-073 (features/calendar.feature)
- [X] T013 [P] [unit] Rate limit and retry in `tests/unit/test_ratelimit.py`: TC-053, TC-054, TC-154 (features/adapters.feature)
- [X] T014 [P] [integration] Calendar adapter in `tests/integration/test_calendar.py`, with `tests/fixtures/calendar/xnys_known_dates.csv` from the published NYSE calendar for 2016 to 2026: TC-070, TC-071, TC-072, TC-074, TC-075, TC-076, TC-077 (features/calendar.feature)
- [X] T015 [P] [api] Bind the calendar-port scenario of features/calendar.feature in `tests/contract/test_calendar_port.py` with steps in `tests/contract/steps/calendar_steps.py`: TC-155
- [X] T016 [P] [unit] Ticker resolution on a date in `tests/unit/test_ticker_history.py`: TC-022, TC-023 (features/universe.feature)
- [X] T016a [P] Support tests (not TC cases; marked `tc("support")`, which the traceability check allows) for foundation code that a later TC covers end to end: in `tests/integration/test_store_lock.py`, a second writer fails on the lock file (TC-165 checks the CLI in US4); in `tests/unit/test_report_renderer.py`, the renderer ends each text report with "Not investment advice." (TC-185 checks each report in US6)

### Implementation for the foundation

- [X] T017 Implement the configuration model in `src/strikelens/config/marketdata.py`: `pydantic` models for contracts/config.md with `extra="forbid"`, load from YAML, secrets from the environment, errors that name file, field and reason, and `config_version()` as the SHA-256 hash of the validated configuration
- [X] T018 [P] Create `config/marketdata.example.yaml` with all defaults of contracts/config.md (including `refresh.recheck_sessions`), the full list of about 50 sector and asset ETFs and the 50 cross-check symbols
- [X] T019 Add a schema export in `src/strikelens/config/schema_export.py` that writes `config/schema/marketdata.schema.json`; the CI job fails when the committed schema is out of date
- [X] T020 [P] Implement `src/strikelens/core/clock.py` (an injectable UTC clock) and `src/strikelens/core/timeutil.py` (aware-datetime guard, UTC ↔ US Eastern conversion)
- [X] T021 [P] Implement `src/strikelens/core/logging.py`: `structlog` key-value JSON logs to `logs/`, with `run_id` bound to each log line of a run
- [X] T022 [P] Implement the `XnysCalendar` adapter in `src/strikelens/calendar/xnys.py`: wrap `exchange_calendars` (`XNYS`), add `extra_closures` from configuration, return UTC datetimes; keep `pandas` inside this file (plan.md Complexity Tracking)
- [X] T023 [P] Implement the domain types in `src/strikelens/marketdata/domain.py`: `Adjustment`, `NoticeCode` (including `HISTORY_NOT_AVAILABLE` and `QUARANTINED_ACTION`), `Notice`, `Bar`, `BarsResult`, `ActionsResult`, `MembersResult`, `Session`, `RawBar`, `RawAction`, `RawAsset`, `MembershipData`, and the errors `InvalidRequestError`, `StoreUnavailableError`, `SourceUnavailable` (contracts/read-api.md Types, contracts/vendor-ports.md)
- [X] T024 [P] Implement the ports in `src/strikelens/marketdata/ports.py`: `DailyBarSource`, `IntradayBarSource`, `CorporateActionSource`, `AssetSource`, `MembershipSource`, `TradingCalendar` as `typing.Protocol` (contracts/vendor-ports.md)
- [X] T025 [P] Implement the token bucket and the HTTP retry helper in `src/strikelens/marketdata/adapters/ratelimit.py` with limits from configuration (FR-021, research R10)
- [X] T026 Write the DuckDB schema in `src/strikelens/marketdata/store/schema.sql` for all tables of data-model.md, with the types, enums and keys of each field there. Price and OHLC rules are quality checks, not CHECK constraints: a bad bar is stored with data-model.md `daily_bar.quality_status` `quarantined`. Cite data-model.md for: `security.sid`, `security.security_type`, `security.name`, `security.history_status`; `ticker_history.sid`, `ticker_history.valid_from`, `ticker_history.valid_to`; `daily_bar.open`, `daily_bar.high`, `daily_bar.low`, `daily_bar.close`, `daily_bar.volume`, `daily_bar.quality_status`; `intraday_bar.interval`, `intraday_bar.start_utc`, `intraday_bar.quality_status`; `bar_revision.revision_id`, `bar_revision.old_values`, `bar_revision.new_values`, `bar_revision.changed_at`; `corporate_action.action_id`, `corporate_action.sid`, `corporate_action.action_type`, `corporate_action.ex_date`, `corporate_action.split_from`, `corporate_action.split_to`, `corporate_action.cash_amount`, `corporate_action.needs_review`, `corporate_action.known_at`; `index_membership.index_code`, `index_membership.sid`, `index_membership.start_date`, `index_membership.end_date`; `index_history_coverage.index_code`, `index_history_coverage.full_history_from`, `index_history_coverage.method`; `membership_snapshot.snapshot_date`; `quality_item.item_id`, `quality_item.sid`, `quality_item.check_name`, `quality_item.severity`, `quality_item.status`, `quality_item.values`, `quality_item.decided_by`, `quality_item.decided_at`, `quality_item.target`; `ingestion_run.run_id`, `ingestion_run.run_type`, `ingestion_run.result`, `ingestion_run.data_date`, `ingestion_run.checkpoint`, `ingestion_run.config_version`. Each data table has `source` and `retrieved_at` (FR-022)
- [X] T027 Implement `src/strikelens/marketdata/store/db.py`: open the DuckDB file from configuration, apply `schema.sql` with a schema version number, a lock file for writers (FR-016b, exit code 4 in contracts/cli.md), and a read-only open for readers
- [X] T028 Implement the base repositories in `src/strikelens/marketdata/store/repositories.py`: create and look up `security`; resolve a ticker to a `sid` on a date with data-model.md `ticker_history.valid_from` and `ticker_history.valid_to`; create, update and finish an `ingestion_run` with data-model.md `ingestion_run.run_id` (a ULID), `config_version`, `data_date`, `result`, `counts` and `checkpoint` (FR-023)
- [X] T029 Implement the CLI frame in `src/strikelens/cli/main.py` and `src/strikelens/cli/data.py`: a `typer` app with the `data` group, configuration load at start-up, the exit code table of contracts/cli.md (including 64 for a usage error), `--json` output, report times in US Eastern time, and one report renderer that ends each text report with "Not investment advice."

**Checkpoint**: The foundation is ready. User story work can start.

---

## Phase 3: User Story 1 - Load and keep clean daily history (Priority: P1) 🎯 MVP

**Goal**: A resumable backfill loads 10 years of raw daily bars and corporate actions, with
provenance. Other features read raw or adjusted bars through the read API. The request must
name the adjustment.

**Independent Test**: Run a backfill with recorded vendor data for a small test universe. Check
the bars, the adjustments, the provenance, the resume, and the rejection of a request with no
adjustment.

**Universe in this story**: the configured ETFs, the watchlist and the `--symbols` option.
Index members come in US5.

### Tests for User Story 1 (write first, they must fail)

- [X] T030 [P] [US1] Write vendor fixtures by hand from the vendor API documents (tests never call a real service; T008 records real ones) in `tests/fixtures/alpaca/` (daily bars with a next-page token, assets, corporate actions with the NVDA splits of 2021-07-20 and 2024-06-10, cash dividends, a spin-off) and `tests/fixtures/tiingo/` (daily bars with `divCash` and `splitFactor`). Remove keys and personal data
- [X] T031 [P] [US1] [unit] Adjustment math in `tests/unit/test_adjustment.py`: TC-030, TC-031, TC-032, TC-033, TC-034, TC-035, TC-036, TC-037, TC-038, TC-152 (features/adjustment.feature)
- [X] T032 [P] [US1] [unit] Fallback choice in `tests/unit/test_fallback.py`: TC-055 (features/adapters.feature)
- [X] T033 [P] [US1] [integration] Adapters with recorded responses in `tests/integration/test_adapters.py`: TC-051, TC-052, TC-056 (features/adapters.feature)
- [X] T034 [P] [US1] [api] Bind the vendor-port scenario of features/adapters.feature in `tests/contract/test_vendor_ports.py` with steps in `tests/contract/steps/adapters_steps.py`: TC-156
- [X] T035 [P] [US1] [unit] Backfill window and history status in `tests/unit/test_backfill_plan.py`: TC-060, TC-061, TC-186 (features/backfill.feature, features/quality.feature)
- [ ] T036 [P] [US1] [integration] Backfill runs in `tests/integration/test_backfill.py`: TC-062, TC-063, TC-064, TC-065, TC-066, TC-068, TC-069, TC-174 (features/backfill.feature). Open: TC-065 needs the intraday and membership loads (US5, US6). TC-069 skips until T008 records the reference data
- [X] T037 [P] [US1] [integration] Bar and action storage in `tests/integration/test_store.py`: TC-039, TC-040, TC-151 (features/storage.feature)
- [ ] T038 [P] [US1] [api] Bind the US1 scenarios of features/read-api.feature in `tests/contract/test_read_api.py` with steps in `tests/contract/steps/read_api_steps.py`: TC-101, TC-102, TC-191, TC-192, TC-193. Open: TC-101 needs all read functions (after US6)

### Implementation for User Story 1

- [X] T039 [P] [US1] Implement the factor math in `src/strikelens/marketdata/adjustment.py` with exact `Decimal` values: backward split factors from data-model.md `corporate_action.split_from` and `corporate_action.split_to`, dividend factors from `corporate_action.cash_amount` and the raw close before `corporate_action.ex_date`, volume with the inverse split factor, a filter on `corporate_action.known_at` and the ex-date session open (FR-033), and rounding to 6 decimals, half to even (FR-005a, research R4)
- [X] T040 [P] [US1] Implement daily bars, assets and corporate actions in `src/strikelens/marketdata/adapters/alpaca.py` (contracts/vendor-ports.md): map vendor fields to `RawBar`, `RawAsset` and `RawAction`; keep the vendor's price text so that more than 4 decimals can be found (FR-006a); report a time stamp with no zone; return no bar for an open session; use the rate limiter and retry helper
- [X] T041 [P] [US1] Implement `src/strikelens/marketdata/adapters/tiingo.py`: daily bars, and `divCash` and `splitFactor` as `RawAction` records for the cross-check (research R2, R3)
- [X] T042 [US1] Add the daily-bar and action writes to `src/strikelens/marketdata/store/repositories.py`: idempotent upsert of `daily_bar` by (data-model.md `daily_bar.sid`, `daily_bar.session_date`); upsert of `corporate_action` by its unique key, with data-model.md `corporate_action.needs_review` true for an action with no factor; create `security` rows from assets with data-model.md `security.listed_on`, `security.delisted_on` and the first `ticker_history` row; set data-model.md `security.history_status` by its rule (Q34)
- [X] T043 [US1] Implement the primary-to-fallback flow in `src/strikelens/marketdata/ingest/fallback.py`: on `SourceUnavailable` or a missing session, ask the fallback source and record the source of each bar (FR-021b); count `fallback_used` in the run
- [X] T044 [US1] Implement the backfill in `src/strikelens/marketdata/ingest/backfill.py`: the window from `history.daily_years`, each symbol from its listing date when later, only complete sessions, a checkpoint in data-model.md `ingestion_run.checkpoint` after each batch, `--resume` from that checkpoint (nothing to resume: exit 0; changed configuration: exit 3, FR-016a), and the run counts and `data_date` (FR-016, FR-023)
- [X] T045 [US1] Implement `get_daily_bars` and `get_corporate_actions` in `src/strikelens/marketdata/api.py`: `adjustment` is keyword-only with a sentinel default that raises `InvalidRequestError` listing the 3 values, a plain string is accepted, the result states the adjustment, `as_of` filters by `retrieved_at` and `known_at`, all inputs are time-zone aware, an unknown symbol gives `UNKNOWN_SYMBOL` (contracts/read-api.md Rules 1, 4, 6, 7)
- [X] T046 [US1] Add `strikelens data backfill [--symbols] [--from] [--resume]` to `src/strikelens/cli/data.py`: print the run ID and the counts; use the exit codes in contracts/cli.md

**Checkpoint**: User story 1 works alone. The MVP data history exists.

---

## Phase 4: User Story 2 - Use the official NYSE trading calendar (Priority: P1)

**Goal**: All features get trading sessions and open and close times from one calendar.

**Independent Test**: Compare the calendar answers with a fixed table of known NYSE dates (T014)
and check the read API and CLI.

### Tests for User Story 2 (write first, they must fail)

- [X] T047 [P] [US2] [unit] Last closed session in `tests/unit/test_last_closed_session.py`: TC-079 (features/calendar.feature)
- [X] T048 [P] [US2] [api] Bind the CLI scenario of features/calendar.feature in `tests/contract/test_calendar_cli.py` with steps in `tests/contract/steps/calendar_steps.py`: TC-080

### Implementation for User Story 2

- [X] T049 [US2] Add `is_session`, `sessions`, `session_open_close` and `last_closed_session` to `src/strikelens/marketdata/api.py`, with the injectable clock; a session is closed at its close time, inclusive (FR-010, FR-010a, FR-011)
- [X] T050 [US2] Add `strikelens data calendar [--from] [--to]` to `src/strikelens/cli/data.py` (contracts/cli.md)

**Checkpoint**: User stories 1 and 2 work alone.

---

## Phase 5: User Story 3 - Find bad data and put it in quarantine (Priority: P1)

**Goal**: Quality checks find gaps, stale prices, bad values and unexplained large moves. Bad
data goes to quarantine with a reason. Readers never get it. The owner can accept or replace it.

**Independent Test**: Load recorded data with known defects. Check that each defect is found
with the correct reason and that the read API does not return it.

### Tests for User Story 3 (write first, they must fail)

- [X] T051 [P] [US3] Create `tests/fixtures/quality/defects.json` with the 14 rows of TC-088 and the confirmed 30% move (features/quarantine.feature)
- [X] T052 [P] [US3] [unit] Quality checks in `tests/unit/test_quality_checks.py`: TC-041, TC-042, TC-043, TC-044, TC-045, TC-046, TC-047, TC-048, TC-049, TC-050, TC-153, TC-187 (features/quality.feature, features/storage.feature)
- [X] T053 [P] [US3] [unit] A quarantined corporate action in `tests/unit/test_adjustment_quarantine.py`: TC-162 (features/adjustment.feature)
- [X] T054 [P] [US3] [unit] Quarantine item transitions in `tests/unit/test_quarantine_transitions.py`: TC-085 (features/quarantine.feature)
- [X] T055 [P] [US3] [integration] Quarantine in runs in `tests/integration/test_quarantine.py`: TC-067, TC-084, TC-086, TC-087, TC-088, TC-171 (features/quarantine.feature, features/backfill.feature)
- [X] T056 [P] [US3] [api] Bind the `@api` scenarios of features/quarantine.feature in `tests/contract/test_quarantine_cli.py` with steps in `tests/contract/steps/quarantine_steps.py`: TC-089, TC-170, TC-172
- [X] T057 [P] [US3] [api] Bind the quarantine scenarios of features/read-api.feature in `tests/contract/test_read_api_quarantine.py` with steps in `tests/contract/steps/read_api_steps.py`: TC-100, TC-169

### Implementation for User Story 3

- [X] T058 [US3] Implement the checks in `src/strikelens/marketdata/quality/checks.py`, one function for each `check_name` in research R11 (including `too_many_decimals` and `missing_timezone`). Each returns findings with data-model.md `quality_item.check_name`, `quality_item.severity`, `quality_item.reason` (the R11 text) and `quality_item.values` (the original vendor values). Limits come from configuration (FR-025, FR-026)
- [X] T059 [US3] Implement the large-move rule in `src/strikelens/marketdata/quality/checks.py`: the base is the previous close adjusted for the actions of that day, or the last readable close after a gap or a quarantined bar; above `large_move_pct` with no explaining action, ask the fallback; confirm when its close and its previous close are each within the tolerance of the primary values (equal is inside) and set data-model.md `daily_bar.quality_status` to `confirmed_large_move` with the note; else quarantine with "unexplained large move" (FR-025a to FR-025c)
- [X] T060 [US3] Implement `src/strikelens/marketdata/quality/quarantine.py`: write `quality_item` rows; set data-model.md `daily_bar.quality_status` to `quarantined` for `severity = quarantine`; owner `accept` sets `accepted_by_owner`; owner `replace` runs the checks on the new bar, writes it as `clean` and puts the old values in `bar_revision`; enforce the transitions of data-model.md `quality_item.status` and require `quality_item.decided_by`, `quality_item.decided_at` and `quality_item.decision_note` (FR-027, FR-029)
- [X] T061 [US3] Implement the corporate action cross-check in `src/strikelens/marketdata/quality/checks.py`: compare split ratios and dividend amounts with the Tiingo `splitFactor` and `divCash`; quarantine a disagreement; a split that the fallback does not know is a warning (FR-025d); flag actions with data-model.md `corporate_action.needs_review` (research R3)
- [X] T062 [US3] Run the checks at the end of each backfill in `src/strikelens/marketdata/ingest/backfill.py` and add the quarantine count to the run (FR-024)
- [X] T063 [US3] Change `src/strikelens/marketdata/api.py`: return only bars with data-model.md `daily_bar.quality_status` in (`clean`, `confirmed_large_move`, `accepted_by_owner`) with a `QUARANTINED_GAP` notice; leave out quarantined corporate actions with a `QUARANTINED_ACTION` notice (FR-028a, Q38); `as_of` filters owner decisions by `decided_at`
- [X] T064 [US3] Add `strikelens data check`, `data quarantine list [--open]`, `data quarantine accept ITEM_ID --note` and `data quarantine replace ITEM_ID --file --note` to `src/strikelens/cli/data.py`; take the user name from the environment (contracts/cli.md)

**Checkpoint**: All P1 stories work. The phase 1 milestone ("clean history") can be checked.

---

## Phase 6: User Story 4 - Daily refresh adds only new data (Priority: P2)

**Goal**: After each close, the refresh adds only new sessions and new corporate actions, and
fetches recent sessions again to find corrections. A second run changes nothing. When a refresh
fails, readers get the last clean data with a stale flag.

**Independent Test**: Start from a history that ends on day N. Refresh with recorded data for
day N+1. Run it again and check that nothing changes.

### Tests for User Story 4 (write first, they must fail)

- [X] T065 [P] [US4] [unit] Refresh plan, cross-check, revision and run rules in `tests/unit/test_refresh_rules.py`: TC-090, TC-091, TC-157, TC-158, TC-159 (features/refresh.feature)
- [X] T066 [P] [US4] [unit] Stale-data rule in `tests/unit/test_stale_rule.py`: TC-160 (features/read-api.feature)
- [X] T067 [P] [US4] [integration] Refresh runs in `tests/integration/test_refresh.py`: TC-092, TC-095, TC-096, TC-097, TC-098, TC-163, TC-181, TC-183 (features/refresh.feature)
- [X] T068 [P] [US4] [integration] Refresh timing (marker `slow`) in `tests/integration/test_refresh_performance.py`: TC-099 (features/refresh.feature)
- [X] T069 [P] [US4] [api] Bind the `@api` scenarios of features/refresh.feature in `tests/contract/test_refresh_cli.py` with steps in `tests/contract/steps/refresh_steps.py`: TC-093, TC-165, TC-166, TC-167
- [X] T070 [P] [US4] [api] Bind the stale and as-of scenarios of features/read-api.feature in `tests/contract/test_read_api_stale.py` with steps in `tests/contract/steps/read_api_steps.py`: TC-103, TC-104, TC-168, TC-194

### Implementation for User Story 4

- [X] T071 [US4] Add the revision logic to `src/strikelens/marketdata/store/repositories.py`: a write with the same values changes nothing; a write with different values updates the bar and writes data-model.md `bar_revision.old_values`, `bar_revision.new_values` and `bar_revision.changed_at` (FR-018, FR-020)
- [X] T072 [US4] Implement the refresh plan in `src/strikelens/marketdata/ingest/refresh.py`: new sessions after the last stored session up to `last_closed_session()`, each fetched only at or after its close plus `min_delay_minutes` (FR-019a); the `recheck_sessions` sessions counted back from the last stored session (FR-020a, Q36); no vendor request on a day with no session, result `market_closed` (FR-017a); `no_new_data` otherwise
- [X] T073 [US4] Implement the refresh run in `src/strikelens/marketdata/ingest/refresh.py`: load new corporate actions, use the fallback flow, run the quality checks, set data-model.md `ingestion_run.data_date`, and run the cross-check sample with the difference as a percentage of the primary close, equal to the tolerance inside (FR-021c, FR-021d, Q37)
- [X] T074 [US4] Add `last_complete_session` (data-model.md "Last complete session", Q32) and the per-symbol `STALE_DATA` notice (delisted symbols are not stale) to the results of `src/strikelens/marketdata/api.py`, and apply `bar_revision.changed_at` in `as_of` reads (FR-032b, FR-033)
- [X] T075 [US4] Add `strikelens data refresh [--resume]` to `src/strikelens/cli/data.py` with the lock, the exit codes and the messages in contracts/cli.md

**Checkpoint**: The data stays current each day.

---

## Phase 7: User Story 5 - Point-in-time index membership (Priority: P2)

**Goal**: For any past date, a feature can get the members of the S&P 500, the Nasdaq 100 or the
Russell 1000 on that date, with a survivorship bias warning before the first date of full
history.

**Independent Test**: Load recorded membership files with known changes. Ask for the members
before and after each change.

### Tests for User Story 5 (write first, they must fail)

- [ ] T076 [P] [US5] Create recorded membership fixtures in `tests/fixtures/membership/`: S&P 500 and Nasdaq 100 change lists with 20 dated changes, a Russell 1000 ETF holdings file, a delisted member, a ticker change, and the hand-typed `expected_members.json`
- [ ] T077 [P] [US5] [unit] Membership build rules in `tests/unit/test_membership.py`: TC-110, TC-111, TC-112, TC-177, TC-178, TC-179, TC-180, TC-188, TC-189, TC-195 (features/membership.feature)
- [ ] T078 [P] [US5] [unit] Universe resolution in `tests/unit/test_universe.py`: TC-020, TC-021 (features/universe.feature)
- [ ] T079 [P] [US5] [integration] Membership with the store in `tests/integration/test_membership.py`: TC-024, TC-113, TC-114, TC-115, TC-116, TC-118, TC-196 (features/membership.feature, features/universe.feature)
- [ ] T080 [P] [US5] [api] Bind the `@api` scenarios of features/membership.feature in `tests/contract/test_membership.py` with steps in `tests/contract/steps/membership_steps.py`: TC-117, TC-173

### Implementation for User Story 5

- [ ] T081 [P] [US5] Implement `src/strikelens/marketdata/adapters/membership_change_list.py`: parsers `sp500_changes` and `ndx_changes` from the configured source; the source version goes into the provenance
- [ ] T082 [P] [US5] Implement `src/strikelens/marketdata/adapters/membership_etf_holdings.py`: parser `etf_holdings_csv` for the Russell 1000 snapshot
- [ ] T083 [US5] Implement `src/strikelens/marketdata/ingest/membership.py`: build the history backward from today's list and the changes into data-model.md `index_membership.start_date` and `index_membership.end_date`; a change on a non-session date applies on the next session (FR-013e); an inconsistent change list or a member count out of range stops the build and stores nothing (FR-013a, FR-013d); merge each snapshot into data-model.md `membership_snapshot.snapshot_date` with no change on a repeat load, and leave out an unknown ticker with a warning (FR-013b, FR-013f); set data-model.md `index_history_coverage.full_history_from` and `index_history_coverage.method` (FR-013c); close and open `ticker_history` periods on ticker changes
- [ ] T084 [US5] Add `get_index_members` and `get_universe` to `src/strikelens/marketdata/api.py`: members on a non-session date are those of the last session before it (FR-014); `SURVIVORSHIP_BIAS` names the index (FR-015); `HISTORY_NOT_AVAILABLE` on member reads and on `get_daily_bars` for a symbol with no history, and no `SURVIVORSHIP_BIAS` on bar reads (FR-008a, Q33); an unknown index raises `InvalidRequestError`
- [ ] T085 [US5] Add `strikelens data membership refresh` to `src/strikelens/cli/data.py`, and change `src/strikelens/marketdata/ingest/backfill.py` and `src/strikelens/marketdata/ingest/refresh.py` to resolve the universe from the configured indexes with `get_universe` (FR-001)

**Checkpoint**: Backtests can ask for members on past dates.

---

## Phase 8: User Story 6 - See the data status for a symbol (Priority: P2)

**Goal**: The owner sees the full data status of any symbol and a summary of the universe.

**Independent Test**: Load recorded data with known gaps and quarantine items. Ask for the
status. Check each fact.

### Tests for User Story 6 (write first, they must fail)

- [ ] T086 [P] [US6] [unit] Summary groups and the disclaimer in `tests/unit/test_status.py`: TC-161, TC-185 (features/status.feature)
- [ ] T087 [P] [US6] [api] Bind the `@api` scenarios of features/status.feature in `tests/contract/test_status_cli.py` with steps in `tests/contract/steps/status_steps.py`: TC-120, TC-121, TC-122, TC-123 (marker `slow`), TC-182

### Implementation for User Story 6

- [ ] T088 [US6] Implement `src/strikelens/marketdata/status.py`: symbol status (delisted date, history status, indexes and their notices) and universe summary (current or stale by FR-032b, plus the gap, quarantine and stale-price flags) from `security`, `daily_bar`, `quality_item`, `ingestion_run`, `corporate_action` and `index_membership` (FR-030, FR-031)
- [ ] T089 [US6] Add `strikelens data status SYMBOL [--json]` and `strikelens data summary [--json]` to `src/strikelens/cli/data.py` with the layout in contracts/cli.md

**Checkpoint**: The owner can see data problems early.

---

## Phase 9: User Story 7 - Intraday bars for watchlist stocks (Priority: P3)

**Goal**: The watchlist symbols get 5-minute bars for the regular session and 1-hour bars built
from them, with the same calendar, provenance, checks and read rules as daily bars.

**Independent Test**: Add 2 symbols to the watchlist. Load recorded intraday data for an
early-close day and a normal day. Check the bars and the checks.

### Tests for User Story 7 (write first, they must fail)

- [ ] T090 [P] [US7] Record Alpaca 5-minute fixtures in `tests/fixtures/alpaca/intraday/` for 2025-11-26 (with one bad bar) and the early close on 2025-11-28 (with after-hours bars)
- [ ] T091 [P] [US7] [unit] Intraday rules in `tests/unit/test_intraday.py`: TC-131, TC-134, TC-176, TC-190, TC-197 (features/intraday.feature)
- [ ] T092 [P] [US7] [integration] Intraday refresh in `tests/integration/test_intraday.py`: TC-130, TC-132, TC-133, TC-164, TC-175 (features/intraday.feature)
- [ ] T093 [P] [US7] [api] Bind the `@api` scenario of features/intraday.feature in `tests/contract/test_intraday_read.py` with steps in `tests/contract/steps/intraday_steps.py`: TC-135

### Implementation for User Story 7

- [ ] T094 [US7] Add the `IntradayBarSource` method for the `5m` interval to `src/strikelens/marketdata/adapters/alpaca.py`
- [ ] T095 [US7] Add the intraday writes to `src/strikelens/marketdata/store/repositories.py` by (data-model.md `intraday_bar.sid`, `intraday_bar.interval`, `intraday_bar.start_utc`), with the revision logic of T071; reject a bar whose data-model.md `intraday_bar.start_utc` is not inside the regular session, or whose interval has not ended
- [ ] T096 [US7] Build the 1-hour bars from the 5-minute bars in `src/strikelens/marketdata/ingest/intraday.py`: hours counted from the session open, the last hour ends at the close, no hour bar when one of its 5-minute bars is missing or quarantined (FR-009a)
- [ ] T097 [US7] Add the intraday refresh to `src/strikelens/marketdata/ingest/refresh.py` and the `--intraday` option to `strikelens data refresh` in `src/strikelens/cli/data.py`: watchlist symbols only, depth from `history.intraday_days` in calendar days, the quality checks on intraday bars
- [ ] T098 [US7] Add `get_intraday_bars` to `src/strikelens/marketdata/api.py` with the same adjustment, quarantine and stale rules as daily bars

**Checkpoint**: All user stories work alone.

---

## Phase 10: Polish & Cross-Cutting Concerns

**Purpose**: Documents and the final checks.

- [ ] T099 [P] Add a "Market data" section to `README.md`: set-up, `.env` keys, the `strikelens data` commands, and the free-source limits
- [ ] T100 [P] Update `docs/HANDOFF.md` with the status of spec 001, the decisions (decisions.md), and the next step (spec 002)
- [ ] T101 [P] Write a constitution PATCH proposal in `docs/proposals/constitution-exact-decimal-prices.md` for the owner: allow exact `DECIMAL` prices with 4 decimals (plan.md Complexity Tracking). Do not change `.specify/memory/constitution.md` without the owner's approval
- [ ] T102 Run `scripts/check_traceability.py` and fix each case that has no test, two tests, or no binding
- [ ] T103 Run `ruff check`, `ruff format --check`, `mypy --strict`, the lint scripts and `pytest --cov` (with `-m slow`), and fix all findings until the coverage is 80% or more
- [ ] T104 Run quickstart.md Part A and record the result in quickstart.md. Part B holds the manual checks TC-140, TC-141 and TC-142 (features/manual.feature); the owner runs them with the real sources

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies. T008 is owner work and blocks nothing.
- **Foundational (Phase 2)**: needs Setup. Blocks all user stories.
- **User stories (Phases 3 to 9)**: need Foundational. Do them in priority order:
  US1 → US2 → US3 → US4 → US5 → US6 → US7.
- **Polish (Phase 10)**: needs all stories that you want to deliver.

### User Story Dependencies

- **US1 (P1)**: needs only Foundational.
- **US2 (P1)**: needs only Foundational (the calendar adapter T022). It can run in parallel with US1.
- **US3 (P1)**: needs US1 (bars to check, and the fallback flow T043).
- **US4 (P2)**: needs US1 and US3 (the refresh runs the checks).
- **US5 (P2)**: needs only Foundational for T076–T084. T084 changes `get_daily_bars` (US1) and T085 changes the backfill and the refresh, so they need US1 and US4.
- **US6 (P2)**: needs US1 and US3. Its membership and refresh facts need US4 and US5.
- **US7 (P3)**: needs US1, US3 and US4 (it extends the refresh).

### Within Each User Story

- Tests first. They must fail before the implementation starts.
- Adapters and math before repositories, repositories before ingest, ingest before the read API
  and the CLI.
- Finish a story before the next priority.

### Parallel Opportunities

- Setup: T002–T008.
- Foundational tests: T009–T016a. Foundational implementation: T018, T020–T025.
- US1: tests T030–T038 together; then T039, T040 and T041 together.
- US2 can run at the same time as US1.
- US3: tests T051–T057 together.
- US4: tests T065–T070 together.
- US5: tests T076–T080 together; then T081 and T082 together.
- US7: tests T090–T093 together.
- Polish: T099–T101 together.

---

## Parallel Example: User Story 1

```bash
# All tests for user story 1 together:
Task: "Adjustment math in tests/unit/test_adjustment.py (TC-030 to TC-038, TC-152)"
Task: "Adapters with recorded responses in tests/integration/test_adapters.py (TC-051, TC-052, TC-056)"
Task: "Backfill runs in tests/integration/test_backfill.py"
Task: "Bind the US1 read-api scenarios in tests/contract/test_read_api.py"

# Then the independent implementation parts together:
Task: "Factor math in src/strikelens/marketdata/adjustment.py"
Task: "Alpaca adapter in src/strikelens/marketdata/adapters/alpaca.py"
Task: "Tiingo adapter in src/strikelens/marketdata/adapters/tiingo.py"
```

## Parallel Example: User Story 5

```bash
Task: "Membership fixtures in tests/fixtures/membership/"
Task: "Membership build rules in tests/unit/test_membership.py"
Task: "Membership with the store in tests/integration/test_membership.py"
Task: "Bind the membership api scenarios in tests/contract/test_membership.py"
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
3. US2 → calendar API and CLI.
4. US3 → clean data with quarantine.
5. US4 → the data stays current each day.
6. US5 → past index members for backtests.
7. US6 → status view for the owner.
8. US7 → intraday bars for the watchlist.

---

## Notes

- [P] tasks use different files and have no dependency on an open task. Test tasks that share a
  steps file (`read_api_steps.py`, `calendar_steps.py`) add their own steps to it; merge with care.
- Check that each test fails before you write the code for it.
- Commit after each task or each small group of tasks.
- Tests never call a real vendor. T008 and quickstart.md Part B are the only real-source work,
  and the owner does them by hand.
