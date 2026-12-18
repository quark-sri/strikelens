---

description: "Task list for market intelligence (spec 002)"
---

# Tasks: Market Intelligence

**Input**: Design documents from `/specs/002-market-intelligence/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md,
decisions.md (Q1 to Q31 accepted), and the reviewed test design (test-cases.md and
`features/*.feature`, verdict ACCEPT in test-case-review.md).

**Tests**: Tests are REQUIRED (constitution IV): test-first, no real source calls, a frozen
clock, 80% coverage. In each phase, do the test tasks first and check that they fail before
the implementation tasks start.

**Test tasks and the test design**:
- Each test task names the `TC-NNN` cases that it implements. Each automated case is in exactly
  one test task. The scenario in `features/` is the oracle: its trigger and its expected values.
- `[unit]` and `[integration]` tasks write plain pytest tests in `tests/unit/marketintel/` or
  `tests/integration/marketintel/`. Each test has `@pytest.mark.tc("TC-NNN")`.
- `[api]` tasks bind the `@api` scenarios of the named feature file with pytest-bdd in
  `tests/contract/marketintel/`, and write their step definitions in
  `tests/contract/marketintel/steps/<area>_steps.py`.
- The scenarios are high level (CLAUDE.md "BDD levels"). A test task may change the step text in
  the feature file so that it fits the step code. The meaning, the tags and the expected values
  must not change. The minor review notes in test-case-review.md "Open findings" go into the
  test task of the named case.
- Set-up rules: test-cases.md "Conventions" (FakeClock default 2026-03-10T21:30:00Z,
  FakeCalendar named states, the Sleeper and step-runner fakes, the CLI fixture, the fakes and
  builders files).
- `@lint` cases run in CI as lint scripts (T007). `@manual` cases go to the quickstart task
  (T083).

**Organization**: Tasks are grouped by user story. Each story can be tested alone.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an open task).
- **[Story]**: The user story of the task (US1 to US8).
- "data-model.md `entity.field`" means the canonical field definition in
  [data-model.md](./data-model.md). The task must obey that definition.

## Path Conventions

Single project: `src/strikelens/`, `tests/`, `config/`, `scripts/` at the repository root (see
plan.md "Project Structure").

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: The spec 001 change, the package frame, the test frame and the CI gates.

- [X] T001 Spec 001 change for `open_reader()` (decisions D-8, research R15). Add the function to specs/001-market-data-platform/contracts/read-api.md and one requirement to specs/001-market-data-platform/spec.md. Add one `@api` scenario with the next free TC ID to specs/001-market-data-platform/features/read_api.feature: the reader opens read-only, a writer can open the file after the block ends, and reads inside the block use it. Bind it in `tests/contract/test_read_api.py`, then implement `open_reader()` in `src/strikelens/marketdata/api.py` as a context manager like `use_reader()` that opens and closes its own read-only store
- [X] T002 Change `pyproject.toml`: `numpy` as a direct dependency (research R3); `bdd_features_base_dir = "specs"`, and change each spec 001 `scenarios("<file>.feature")` call in `tests/contract/*.py` to `scenarios("001-market-data-platform/features/<file>.feature")`; register the area markers of the spec 002 feature files (`regime`, `breadth`, `rotation`, `crossasset_posture`, `sentiment`, `macro`, `brief`, `history`, `read_api`, `schedule`, `boundaries`; `config` exists)
- [X] T003 [P] Create the package folders and empty `__init__.py` files of the plan.md Source Code tree (`src/strikelens/marketintel/` with `measures/`, `adapters/`, `store/`, `jobs/`, `brief/`) and `tests/{unit,integration,contract}/marketintel/`, `tests/contract/marketintel/steps/`, `tests/marketintel/fixtures/`
- [X] T004 [P] Create `config/marketintel.example.yaml` and `config/fed_calendar.example.yaml` with the defaults of contracts/config.md and spec "Default limits". Add `FRED_API_KEY=` to `.env.example`
- [X] T005 [P] Create `tests/marketintel/fakes.py` (typed against contracts/source-ports.md and the spec 001 read API; checked by `mypy --strict`): `FakeMacroSource`, `FakeVixSource`, `FakePutCallSource`, `FakeFedCalendarSource`, the fake spec 001 reader, `FakeSleeper` (moves the `FakeClock` and applies due background effects before it returns), `FakeStepRunner` (a map from step name to a script of duration, effect and result; pass-through for a step with no script; time-out rule of decisions Q18) and `FakeStoreLockHolder` (refuses each intel store open in the held windows [start, start + held))
- [X] T006 [P] Create `tests/marketintel/conftest.py`: override the shared `clock` fixture with 2026-03-10T21:30:00Z; the intel store in a temporary folder; the CLI fixture of test-cases.md "Conventions" (temporary `STRIKELENS_CONFIG` and `STRIKELENS_INTEL_CONFIG`, temporary store paths, injected clock, calendar, Sleeper, step runner and stop condition; it fails when a test writes under `data/` or `reports/`); and `tests/marketintel/builders.py` with the named market states for the fake reader, a helper for the spec 001 store builder through `open_reader()`, and `IntelStoreBuilder` (writes through the repositories)
- [X] T007 [P] CI and lint: add `tests/marketintel/fakes.py` to `[tool.mypy] files` in `pyproject.toml` (the CI `mypy` step uses it). Extend `scripts/lint_rules.py` for TC-150 (the `marketintel` package imports spec 001 only through `strikelens.marketdata.api`; vendor modules only in `marketintel/adapters/`; no order or broker module) and for TC-151 (no fixed session time in `marketintel/`). Check that `scripts/check_traceability.py` finds the spec 002 cases in the `marketintel` test folders
- [X] T008 [P] Recorded test data in `tests/marketintel/fixtures/`: FRED JSON (observations, vintages with `realtime_start`/`realtime_end`, release dates, an HTTP 500 body), Cboe CSV files (`VIX_History.csv`, `VIX3M_History.csv`, `VIX9D_History.csv`, `VIX6M_History.csv`), put/call CSV files (good, one bad line), and a Fed calendar YAML. No real calls; values are made up for the scenarios

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Configuration, domain types, ports, store, series loader, step runner, Sleeper and
the CLI frame. All stories need these parts.

**⚠️ CRITICAL**: No user story work can start until this phase is complete.

### Tests for the foundation (write first, they must fail)

- [X] T009 [P] [unit] Configuration rules in `tests/unit/marketintel/test_config.py`: TC-140, TC-143, TC-144, TC-145 (features/config.feature)
- [X] T010 [P] [api] Bind the `@api` scenarios of features/config.feature in `tests/contract/marketintel/test_config.py` with steps in `tests/contract/marketintel/steps/config_steps.py`: TC-141, TC-142
- [X] T011 [P] [unit] Series loader in `tests/unit/marketintel/test_series.py`: TC-028 (features/breadth.feature)
- [X] T012 [P] [integration] Fake reader parity in `tests/integration/marketintel/test_fake_reader_parity.py`: TC-154 (features/boundaries.feature)
- [X] T013 [P] [integration] Real step runner in `tests/integration/marketintel/test_step_runner.py`: TC-170 (features/schedule.feature)

### Implementation for the foundation

- [X] T014 Configuration model in `src/strikelens/config/marketintel.py`: pydantic model of contracts/config.md, load and validate both files, messages `<file>: <field>: <reason>`, the configuration version as the hash of the result fields only, the JSON schema to `config/schema/marketintel.schema.json`. Obey data-model.md `intel_run.config_version` (hash of the result fields only)
- [X] T015 [P] Domain types in `src/strikelens/marketintel/domain.py`: `Regime`, `RegimeChange`, `BreadthResult`, `RotationRank`, `CrossAssetSignal`, `MacroValue`, `MacroEvent`, `SentimentReading`, `PostureResult`, `MarketSnapshot`, `Notice` (codes of data-model.md "Notice"), `ConfigVersionInfo`
- [X] T016 [P] Ports in `src/strikelens/marketintel/ports.py`: `MacroSource`, `VixSource`, `PutCallSource`, `FedCalendarSource` (contracts/source-ports.md), `SourceError`, and the `StepRunner` and `Sleeper` Protocols (decisions Q18)
- [X] T017 Store in `src/strikelens/marketintel/store/schema.sql`, `store/db.py` and `store/repositories.py`: all tables of data-model.md with their keys; no SQL time defaults; writer and read-only opens; `StoreBusyError` and `StoreUnavailableError`; busy retries from `busy_retry_seconds`; the store-open helpers raise `StepCancelled` when the step's cancel token is set. Obey data-model.md `intel_run.kind`, `intel_run.trigger`, `intel_run.result`, `snapshot.revision`, `snapshot.input_fingerprint`, `snapshot.sections`, `macro_observation.period_date` (primary-key part), `macro_observation.value`, `macro_observation.realtime_end`, `vix_value.close` and `putcall_value.equity_pc_ratio` (exact `DECIMAL`)
- [X] T018 [P] Series loader in `src/strikelens/marketintel/series.py`: split-adjusted reads through the spec 001 API inside `open_reader()`, closes as float arrays by session, spec 001 notices kept (plan KDP 1)
- [X] T019 [P] Real step runner and Sleeper in `src/strikelens/marketintel/runtime.py`: a worker with a time-out and a cancel token, `timed_out` result, the real sleep
- [X] T020 CLI frame in `src/strikelens/cli/intel.py` and the `intel` group in `src/strikelens/cli/main.py`: config load with exit code 3, the app context of `src/strikelens/cli/context.py` with the clock, the Sleeper, the step runner and the stop condition, exit codes of contracts/cli.md, "Not investment advice." at the end of each text output

**Checkpoint**: The foundation is ready. User story work can start.
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 3: User Story 1 - Classify the market regime each day (Priority: P1) 🎯 MVP

**Goal**: The daily analysis gives the confirmed trend and volatility state of the benchmark,
with reasons, pending states and regime changes, and stores it in a snapshot.

**Independent Test**: Recorded benchmark bars for an uptrend, a sideways period and a crash give
the expected confirmed regimes (TC-001 to TC-019); `strikelens intel analyze` stores one snapshot.

### Tests for User Story 1 (write first, they must fail)

- [X] T021 [P] [US1] [unit] Statistics in `tests/unit/marketintel/test_stats.py`: TC-003, TC-004, TC-005 (features/regime.feature)
- [X] T022 [P] [US1] [unit] Trend and volatility rules in `tests/unit/marketintel/test_regime_rules.py`: TC-001, TC-002, TC-006, TC-007, TC-008, TC-009, TC-016, TC-019 (features/regime.feature)
- [X] T023 [P] [US1] [unit] Confirmation state and regime changes in `tests/unit/marketintel/test_regime_state.py`: TC-010, TC-011, TC-012, TC-013, TC-017, TC-018 (features/regime.feature)
- [X] T024 [P] [US1] [integration] Analysis job and snapshots in `tests/integration/marketintel/test_analysis.py`: TC-014 (features/regime.feature), TC-100, TC-110 (features/history.feature)

### Implementation for User Story 1

- [X] T025 [P] [US1] SMA, slope, realized volatility (log returns, ddof 1, √252) and percentile in `src/strikelens/marketintel/measures/stats.py`
- [X] T026 [US1] Regime rules and the confirmation replay in `src/strikelens/marketintel/measures/regime.py`: the trend and volatility rules of "Default limits", the VIX rule with the 756 window, SHORT_HISTORY, VIX_NOT_AVAILABLE, first state confirmed at once, one change record for a same-session change. Obey data-model.md `regime.trend_state`, `regime.vol_state`, `regime.trend_pending`, `regime.trend_pending_count`, `regime.regime_start`, `regime.stale` and `regime_change` (one row)
- [X] T027 [US1] Analysis job in `src/strikelens/marketintel/jobs/analysis.py`: catch-up of missing dates in order (FR-050a), the input fingerprint, no write for the same fingerprint, a new revision for a new one, the run record, short connections (plan KDP 5, 5a, 5b). Obey data-model.md `snapshot.revision`, `snapshot.input_fingerprint`, `snapshot.created_at`, `snapshot.source_as_of` and `intel_run.result`
- [X] T028 [US1] Commands `intel analyze` and `intel regime` in `src/strikelens/cli/intel.py` (contracts/cli.md) Replace the `intel analyze` stub of T020 (it exits 2).

**Checkpoint**: User story 1 works alone. The MVP regime exists.
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 4: User Story 2 - Measure market breadth (Priority: P1)

**Goal**: Breadth counts, the A-D line, percent above averages, new highs and lows, coverage
and the survivorship warning for each configured index.

**Independent Test**: A fake reader with known members and closes gives the hand-calculated
counts (SC-004).

### Tests for User Story 2 (write first, they must fail)

- [X] T029 [P] [US2] [unit] Breadth measures in `tests/unit/marketintel/test_breadth.py`: TC-020, TC-021, TC-022, TC-024, TC-025, TC-026, TC-027, TC-029 (features/breadth.feature)
- [X] T030 [P] [US2] [integration] A-D line with catch-up in `tests/integration/marketintel/test_breadth_store.py`: TC-023 (features/breadth.feature), TC-101 (features/history.feature)
- [X] T031 [P] [US2] [api] Bind the coverage command scenario of features/boundaries.feature in `tests/contract/marketintel/test_coverage_cli.py` with steps in `tests/contract/marketintel/steps/boundaries_steps.py`: TC-153

### Implementation for User Story 2

- [X] T032 [US2] Breadth measures in `src/strikelens/marketintel/measures/breadth.py`: point-in-time members, counts and left-out counts, the A-D line from stored net counts, percent above averages, new highs and lows over the previous 252 closes, coverage and the incomplete flag, survivorship warning. Obey data-model.md `breadth.coverage` (a ratio), `breadth.advancing`, `breadth.left_out_no_prev`, `breadth.net_advances`, `breadth.ad_line`, `breadth.left_out_52w`, `breadth.members`, `breadth.covered`, `breadth.left_out_20`, `breadth.left_out_50`, `breadth.left_out_200` and `breadth.incomplete`
- [X] T033 [US2] Add breadth to the analysis job in `src/strikelens/marketintel/jobs/analysis.py`, and the command `intel coverage` in `src/strikelens/cli/intel.py`

**Checkpoint**: User stories 1 and 2 work alone.
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 4b: User Story 9 - See the results in a local view (Priority: P1), foundation

**Goal**: A read-only local view (contracts/view.md) with the Market data, Regime, Breadth and
Runs pages. Each later story phase adds its page (owner request 2026-12-16).

**Independent test**: Fill temporary stores with the named state "full day", run
`strikelens intel view`, open each built page, and compare the numbers with the read API.

**Built pages**: one literal list in `tests/ui/marketintel/test_view.py` (test-cases.md "Local
view"). Each page task adds its page to it. A TC-171, TC-175 or TC-180 row of a page that is not
built yet is skipped with the ID of its page task.

### Tests for User Story 9 (write first, they must fail)

- [X] T084 [US9] Test set-up for the view: add `streamlit` and `plotly` to `pyproject.toml`; create `tests/ui/marketintel/` (with `__init__.py` files, as the other test folders) and a `conftest.py` that keeps only `@ui` pytest-bdd items, and change `tests/contract/conftest.py` to keep only `@api` items (review TA-11); an AppTest fixture that gives the FakeClock to the app through the app context; the named state "full day" in `tests/marketintel/builders.py` (header of features/view.feature)
- [X] T085 [P] [US9] [unit] View reader and page models in `tests/unit/marketintel/test_view_models.py`: TC-171, TC-172, TC-173, TC-174, TC-179, TC-180, TC-187, TC-188 (features/view.feature). Rows of pages that are not built yet are skipped with their page task ID
- [X] T086 [P] [US9] [integration] No wait and no blocked writer in `tests/integration/marketintel/test_view_stores.py`: TC-184 (features/view.feature)
- [X] T087 [P] [US9] [ui] Bind the `@ui` scenarios of features/view.feature in `tests/ui/marketintel/test_view.py` with steps in `tests/ui/marketintel/steps/view_steps.py`: TC-175, TC-176, TC-182
- [X] T088 [P] [US9] [api] Bind the `@api` scenario of features/view.feature in `tests/contract/marketintel/test_view_cli.py` with steps in `tests/contract/marketintel/steps/view_steps.py`: TC-185
- [X] T089 [P] [US9] Lint TC-177 (view imports, only `view/data.py` imports the read APIs) in `scripts/lint_rules.py`, with its test in `tests/unit/marketintel/test_lint_rules.py`

### Implementation for User Story 9

- [X] T090 [US9] First part of the read API in `src/strikelens/marketintel/api.py` (contracts/read-api.md): `latest_data_date`, `get_snapshot`, `get_regime`, `get_regime_history`, `get_regime_changes`, `get_breadth`, `list_runs`, with the `**v` arguments and `busy_retry_seconds` (rule 7, decisions Q24). T065 adds the other functions
- [X] T091 [US9] The `view:` section (host, port; decisions Q31) in `src/strikelens/config/marketintel.py` and `config/schema/marketintel.schema.json`, out of the configuration version; `src/strikelens/view/server.py` (start command); the command `intel view [--port N]` in `src/strikelens/cli/intel.py` (contracts/cli.md)
- [X] T092 [US9] `src/strikelens/view/data.py` (the one reader: no busy retries, spec 001 only inside `open_reader()`, the messages of rules 3 and 4, decisions Q22 to Q24 and Q28), `src/strikelens/view/app.py` (menu of the built pages), and the pages Market data, Regime, Breadth and Runs in `src/strikelens/view/pages/` (`build()` and `render()`; rules 1, 2, 5, 6 and 12)

**Checkpoint**: The owner can open the view and check US1 and US2 by hand (quickstart Part B
step 9). Run the `reviewer` subagent on the phase diff and fix each blocker and major finding
before the phase commit.

---

## Phase 5: User Story 3 - Read a daily market brief before the open (Priority: P1)

**Goal**: A brief before each session open, from the stored snapshot, with the wait rule,
versions, flags, and the schedule that runs the jobs.

**Independent Test**: A frozen clock over 20 sessions gives one brief for each session day at
its brief time (SC-001, TC-132).

### Tests for User Story 3 (write first, they must fail)

- [X] T034 [P] [US3] [unit] Brief rendering in `tests/unit/marketintel/test_brief_render.py`: TC-080, TC-081, TC-082, TC-083, TC-084 (features/brief.feature)
- [X] T035 [P] [US3] [integration] Brief job in `tests/integration/marketintel/test_brief_job.py`: TC-085, TC-086, TC-087, TC-088, TC-089, TC-092 (features/brief.feature)
- [X] T036 [P] [US3] [api] Bind the `@api` scenarios of features/brief.feature in `tests/contract/marketintel/test_brief_cli.py` with steps in `tests/contract/marketintel/steps/brief_steps.py`: TC-090, TC-091
- [X] T037 [P] [US3] [unit] Schedule plan in `tests/unit/marketintel/test_schedule_plan.py`: TC-130, TC-131 (features/schedule.feature)
- [X] T038 [P] [US3] [integration] Schedule loop in `tests/integration/marketintel/test_schedule.py`: TC-132, TC-133, TC-135, TC-136, TC-137, TC-138 (features/schedule.feature)
- [X] T039 [P] [US3] [api] Bind the `@api` scenario of features/schedule.feature in `tests/contract/marketintel/test_schedule_cli.py` with steps in `tests/contract/marketintel/steps/schedule_steps.py`: TC-139

### Implementation for User Story 3

- [X] T040 [P] [US3] Brief renderer in `src/strikelens/marketintel/brief/render.py` and `brief/templates.py`: header and all seven sections from the snapshot types of T015 (later stories only fill the data), "Not available" lines, the rounding and line rules of contracts/brief.md, 800 words, `(+N more)`, early close and days-since lines, disclaimer. Obey data-model.md `brief.word_count`
- [X] T041 [US3] Brief job in `src/strikelens/marketintel/jobs/brief.py`: the last complete session, the wait rule of plan KDP 7 and decisions Q19 (background analysis step, checks each `check_seconds` plus the deadline, busy check counts as "no snapshot yet"), stale and late flags, versions, the file in `reports/briefs/`. Obey data-model.md `brief.version`, `brief.written_at`, `brief.late`, `brief.stale` and `brief.missing_data_date`
- [X] T042 [P] [US3] Schedule plan in `src/strikelens/marketintel/schedule_plan.py`: due and missed jobs since the last completed job, times from the calendar (DST, early close)
- [X] T043 [US3] Schedule loop in `src/strikelens/cli/intel_schedule.py`: the after-close chain (spec 001 `run_refresh` → source refresh, registered here as an empty step that T057 fills → analysis) and the brief job through the step runner, time-outs, notices, stop condition, Sleeper (FR-055 to FR-060)
- [X] T044 [US3] Commands `intel brief write`, `intel brief show` and `intel schedule run` in `src/strikelens/cli/intel.py`
- [X] T093 [US3] [unit] Brief page: `get_brief` and `list_briefs` in `src/strikelens/marketintel/api.py`, the Brief page in `src/strikelens/view/pages/brief.py` (rule 10, decisions Q29), its test TC-181 in `tests/unit/marketintel/test_view_brief.py`, and the Brief rows of TC-171, TC-175 and TC-180 (add the page to the built-page list); add the brief rows to `build_full_day` and the "brief page with version 1" part of the TC-176 step

**Checkpoint**: All P1 stories work. The owner gets a brief each session day. US3-AS9 (a
failed source) is complete at US7 (TC-134).
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 6: User Story 4 - Rank sector and industry rotation (Priority: P2)

**Goal**: RS for each period, the weighted RS score, RS momentum, ranks, rank changes and
quadrants for sectors and industries.

**Independent Test**: Known prices give the hand-calculated RS scores, ranks and quadrants
(TC-030 to TC-039).

### Tests for User Story 4 (write first, they must fail)

- [ ] T045 [P] [US4] [unit] Rotation in `tests/unit/marketintel/test_rotation.py`: TC-030, TC-031, TC-032, TC-033, TC-034, TC-035, TC-036, TC-037, TC-038, TC-039 (features/rotation.feature)
- [ ] T046 [P] [US4] [unit] Scale invariance of the price measures in `tests/unit/marketintel/test_scale_invariance.py` (hypothesis, derandomized CI profile): TC-015 (features/regime.feature)

### Implementation for User Story 4

- [ ] T047 [US4] Rotation in `src/strikelens/marketintel/measures/rotation.py`: RS as a ratio of price relatives, re-weight of left-out periods, fewer than 22 sessions gives no score, momentum from the stored earlier score, ranks with the alphabetical tie rule, rank change, quadrant. Obey data-model.md `rotation_rank.rs_by_period`, `rotation_rank.weights_used`, `rotation_rank.periods_left_out`, `rotation_rank.rs_momentum`, `rotation_rank.rank`, `rotation_rank.rank_change` and `rotation_rank.quadrant`
- [ ] T048 [US4] Add rotation to the analysis job in `src/strikelens/marketintel/jobs/analysis.py`
- [ ] T094 [US4] Rotation page: `get_rotation` in `src/strikelens/marketintel/api.py`, the page in `src/strikelens/view/pages/rotation.py`, and the Rotation rows of TC-171, TC-175 and TC-180 (add the page to the built-page list); add the sector ETF bars and rotation rows to `build_full_day`; store the rotation notices with their section and make `RotationRank` nullable fields Optional (Phase 4b review m4, m6) **Partly done 2026-12-18: the page, its tests and the `build_full_day` rows are done; `get_rotation` and the notice storage are open.**

**Checkpoint**: Rotation ranks are in the snapshot and the brief.
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 7: User Story 5 - Track macro data and Fed dates (Priority: P2)

**Goal**: Macro series with vintages, as-of values, yield curve spreads, the inversion flag,
release and Fed events, and the macro calendar.

**Independent Test**: Recorded FRED responses and a Fed calendar file give the as-of values and
events of TC-060 to TC-074.

### Tests for User Story 5 (write first, they must fail)

- [ ] T049 [P] [US5] [unit] Macro rules in `tests/unit/marketintel/test_macro.py`: TC-061, TC-065, TC-066, TC-067, TC-068, TC-070, TC-072, TC-073, TC-074 (features/macro.feature)
- [ ] T050 [P] [US5] [integration] Macro refresh and Fed file in `tests/integration/marketintel/test_macro_store.py`: TC-062, TC-069 (features/macro.feature)
- [ ] T051 [P] [US5] [api] Bind the `@api` scenarios of features/macro.feature in `tests/contract/marketintel/test_macro.py` with steps in `tests/contract/marketintel/steps/macro_steps.py`: TC-060, TC-071
- [ ] T052 [P] [US5] [api] Bind the Cboe adapter scenario of features/sentiment.feature in `tests/contract/marketintel/test_vix_source.py` with steps in `tests/contract/marketintel/steps/sentiment_steps.py`: TC-055

### Implementation for User Story 5

- [ ] T053 [P] [US5] FRED and ALFRED adapter in `src/strikelens/marketintel/adapters/fred.py` (contracts/source-ports.md: vintages, release dates with `include_release_dates_with_no_data`, "." as None, `SourceError` with the series ID, rate limit, key from the environment). Obey data-model.md `macro_observation.realtime_start`, `macro_observation.source`
- [ ] T054 [P] [US5] Fed calendar file adapter in `src/strikelens/marketintel/adapters/fed_calendar_file.py`
- [ ] T055 [P] [US5] Cboe VIX adapter in `src/strikelens/marketintel/adapters/cboe_vix.py` (contracts/source-ports.md, `SourceError` with the index code). Obey data-model.md `vix_value.index_code`
- [ ] T056 [US5] Macro measures in `src/strikelens/marketintel/measures/macro.py`: as-of value with the release time in ET (decisions Q6), spreads, inversion state, carried yield, event status and the events window. Obey data-model.md `macro_view.inverted`, `macro_view.inverted_sessions`, `macro_view.below_zero_count`, `macro_event.kind`, `macro_event.status`, `macro_event.event_time_utc` and `macro_event.source`
- [ ] T095 [US5] Macro page: `get_macro_value` and `get_macro_events` in `src/strikelens/marketintel/api.py`, the page in `src/strikelens/view/pages/macro.py` (rule 9), and the Macro rows of TC-171, TC-175 and TC-180 (add the page to the built-page list). Do it after T057 **Partly done 2026-12-18: the page, its tests, the rows and `get_macro_events` are done; `get_macro_value` is open.**
- [ ] T057 [US5] Source refresh job in `src/strikelens/marketintel/jobs/sources_refresh.py` (macro, Fed file and VIX parts, notices on failure; it fills the source-refresh step of T043), macro values and the VIX input of the regime in the analysis job, and the commands `intel sources refresh --macro --vix` and `intel macro calendar` in `src/strikelens/cli/intel.py`. The daily run sets data-model.md `snapshot.macro_point_in_time` to true when each macro value comes from a vintage

**Checkpoint**: Macro data, the VIX feed and the events are in the snapshot, the brief and the
calendar command. US5-AS7 and US5-AS8 (history build) are complete at US8.
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 8: User Story 6 - Follow cross-asset signals and the risk posture (Priority: P2)

**Goal**: Trends and changes of the dollar, bonds, gold and oil, the credit-stress ratio, and
the risk posture with its votes.

**Independent Test**: Fixed asset prices and fixed regime and breadth results give the
expected votes and posture (TC-040 to TC-047).

### Tests for User Story 6 (write first, they must fail)

- [ ] T058 [P] [US6] [unit] Cross-asset and posture in `tests/unit/marketintel/test_crossasset_posture.py`: TC-040, TC-041, TC-042, TC-043, TC-044, TC-045, TC-046, TC-047 (features/crossasset_posture.feature)

### Implementation for User Story 6

- [ ] T059 [P] [US6] Cross-asset measures in `src/strikelens/marketintel/measures/crossasset.py`. Obey data-model.md `cross_asset_signal.asset` and `cross_asset_signal.value_date`
- [ ] T060 [P] [US6] Posture in `src/strikelens/marketintel/measures/posture.py`: the votes of "Default limits", no vote for incomplete breadth, the minimum of 3 inputs. Obey data-model.md `risk_posture.result`, `risk_posture.votes` and `risk_posture.missing_inputs`
- [ ] T061 [US6] Add cross-asset and posture to the analysis job in `src/strikelens/marketintel/jobs/analysis.py`
- [ ] T096 [US6] Cross-asset and posture page: `get_cross_asset` and `get_posture` in `src/strikelens/marketintel/api.py`, the page in `src/strikelens/view/pages/crossasset.py`, and its rows of TC-171, TC-175 and TC-180 (add the page to the built-page list) **Partly done 2026-12-18: the page (`pages/cross_asset.py`), its tests and the rows are done; `get_cross_asset` and `get_posture` are open.**

**Checkpoint**: The risk posture is in the snapshot and the brief.
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 9: User Story 8 - Give regime history to other features (Priority: P2)

**Goal**: The history build over the spec 001 history, configuration versions, late-input
notices, and the typed read API for other features.

**Independent Test**: The history build and the daily runs give the same results for the same
inputs (SC-005, TC-103); the read API answers by date, revision and as-of time.

### Tests for User Story 8 (write first, they must fail)

- [ ] T062 [P] [US8] [integration] History build in `tests/integration/marketintel/test_history.py`: TC-102, TC-103, TC-104, TC-105, TC-106, TC-107, TC-108, TC-109 (features/history.feature), TC-063, TC-064 (features/macro.feature)
- [ ] T063 [P] [US8] [api] Bind the `@api` scenarios of features/read_api.feature in `tests/contract/marketintel/test_read_api.py` with steps in `tests/contract/marketintel/steps/read_api_steps.py`: TC-120, TC-121, TC-122, TC-123, TC-124, TC-125, TC-126, TC-127

### Implementation for User Story 8

- [ ] T064 [US8] History build in `src/strikelens/marketintel/jobs/history.py`: one code path with the daily run, member intervals with the company on each date, late-input counts with the next-open cutoff, writes in batches with holds of 5 s or less (decisions Q8, Q10), the warm-up of 252 sessions, the rebuild with a new configuration version. If a macro series has no vintages for a date, set the snapshot flag and the notice `MACRO_NOT_POINT_IN_TIME`, and leave the macro inputs out of the posture for that date (FR-027a). Obey data-model.md `snapshot.macro_point_in_time`
- [ ] T065 [US8] Read API in `src/strikelens/marketintel/api.py` (contracts/read-api.md): the functions that T090 and the page tasks did not add, latest revision or the one known at `known_at`, `usable_from` and `created_at`, aware datetimes only, typed store errors, short read-only opens
- [ ] T066 [US8] Commands `intel history build` and `intel versions` in `src/strikelens/cli/intel.py`

**Checkpoint**: Other features can read the regime history and all results.
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 10: User Story 7 - Track sentiment (Priority: P3)

**Goal**: VIX term structure, VIX percentile, the put/call ratio with its average and
percentile, and the extreme flags. The put/call source is the file import (decisions O-3). The
VIX feed exists from US5.

**Independent Test**: Recorded Cboe files and a put/call file give the expected term structure,
percentiles and flags (TC-050 to TC-057).

### Tests for User Story 7 (write first, they must fail)

- [ ] T067 [P] [US7] [unit] Sentiment in `tests/unit/marketintel/test_sentiment.py`: TC-050, TC-051, TC-052, TC-053, TC-057 (features/sentiment.feature)
- [ ] T068 [P] [US7] [integration] History build with missing sentiment in `tests/integration/marketintel/test_sentiment_history.py`: TC-054 (features/sentiment.feature)
- [ ] T069 [P] [US7] [api] Bind the put/call import scenario of features/sentiment.feature in `tests/contract/marketintel/test_putcall_source.py` (steps in `tests/contract/marketintel/steps/sentiment_steps.py`): TC-056
- [ ] T070 [P] [US7] [api] Bind the fake-parity scenario of features/boundaries.feature in `tests/contract/marketintel/test_fake_parity.py` (steps in `tests/contract/marketintel/steps/boundaries_steps.py`): TC-152

### Implementation for User Story 7

- [ ] T071 [P] [US7] Put/call file adapter in `src/strikelens/marketintel/adapters/putcall_file.py`: all rows or none, the line number of a bad row. Obey data-model.md `putcall_value.source`
- [ ] T072 [US7] Sentiment measures in `src/strikelens/marketintel/measures/sentiment.py`: term structure with the 6-month fallback, equal values as contango, VIX percentile over 252, put/call MA and percentile, minimum history of 126, flags for the VIX and the put/call ratio. Obey data-model.md `sentiment_reading.term_state`, `sentiment_reading.vix_pct`, `sentiment_reading.pc_ma10`, `sentiment_reading.pc_pct` and `sentiment_reading.flags`
- [ ] T073 [US7] Add the put/call part to the source refresh job in `src/strikelens/marketintel/jobs/sources_refresh.py`, sentiment to the analysis job and the history build, connect the stored term state to the posture input, and `intel sources refresh --putcall FILE` in `src/strikelens/cli/intel.py`
- [ ] T097 [US7] Sentiment page in `src/strikelens/view/pages/sentiment.py` (`get_sentiment` in `src/strikelens/marketintel/api.py`), its test TC-186 in `tests/unit/marketintel/test_view_sentiment.py`, and the Sentiment rows of TC-171, TC-175 and TC-180 (add the page to the built-page list) **Partly done 2026-12-18: the page, its tests (TC-186) and the rows are done; `get_sentiment` is open.**
- [ ] T074 [US7] [integration] Source failure (written after T073, because it needs the Cboe source of US5, the signals of US6 and the sentiment of US7) in the chain in `tests/integration/marketintel/test_source_failure.py`: TC-134 (features/schedule.feature). Deviation from constitution IV "before or together with the code" (tasks advice PO-3): the case needs the results of US5, US6 and US7; TC-133 (spec 001 failure) and TC-135 (step time-out) cover the failure path earlier

**Checkpoint**: All user stories work alone.
Run the `reviewer` subagent on the phase diff and fix each blocker and major finding before
the phase commit.

---

## Phase 11: Polish & Cross-Cutting Concerns

- [ ] T075 [P] [integration] Full-size performance check in `tests/integration/marketintel/test_performance.py` (`@slow`): TC-111 (features/history.feature)
- [ ] T076 [P] Run `scripts/check_traceability.py`: each automated TC of spec 002 is in exactly one test, each `@api` and `@ui` scenario is bound (checked for each scenario)
- [ ] T099 [P] Notices of each section (Phase 4b review m6, decisions Q26): when US4 to US7 write notices with no symbol, keep each notice with its section, so `_regime_notices` in `src/strikelens/marketintel/api.py` and each page show only their own notices; a support test with a symbol-less notice of another section
- [X] T098 [P] View final check: the built-page list holds all nine pages, and no row of TC-171, TC-175 or TC-180 is skipped (a test in `tests/ui/marketintel/test_view.py` that fails on any skip)
- [ ] T077 [P] Coverage of `src/strikelens/marketintel/` is 80% or more; `ruff`, `ruff format --check` and `mypy --strict` pass
- [ ] T078 [P] Update `docs/HANDOFF.md` and `docs/ROADMAP.md` with the spec 002 status, and record the spec 001 changes of T001 and T002 in `specs/001-market-data-platform/decisions.md`
- [ ] T079 Constitution check on the code: no order path, "Not investment advice." on each brief and text output, Decimal for external values, source and `retrieved_at` on each stored external value, no secrets
- [ ] T080 Run the `reviewer` subagent on the full spec 002 diff (in addition to the checkpoint reviews) and fix each blocker and major finding
- [ ] T081 [P] Add the launchd agent example for `strikelens intel schedule run` with `KeepAlive` to `docs/` (quickstart Part B)
- [ ] T082 Run quickstart.md Part A (automated checks) and fix each failure
- [ ] T083 Owner checks with the real sources (not automated), quickstart.md Part B: TC-160, TC-161, TC-162, TC-163 (features/manual.feature), and TC-178 (features/view.feature, Part B step 9). Record the results and update decision O-2

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependency. T001 (spec 001 change) must be done before T018.
- **Foundational (Phase 2)**: needs Setup. It blocks all user stories.
- **User stories (Phases 3–10)**: need Foundational. Do them in the order of the phases.
- **Polish (Phase 11)**: needs all user stories.

### User Story Dependencies

- **US1 (P1)**: needs only Foundational.
- **US2 (P1)**: needs Foundational; it extends the US1 analysis job.
- **US9 (P1), view foundation (Phase 4b)**: needs US1 and US2 (its first pages). Each later
  story adds its page task (T093 to T097). T098 needs all of them.
- **US3 (P1)**: needs US1 and US2 (the brief shows their sections; others show "Not available").
- **US4 (P2)**: needs US1 (analysis job). TC-015 also needs the US2 breadth measures.
- **US5 (P2)**: needs US1 and US3 (it fills the source-refresh step of the schedule loop).
- **US6 (P2)**: needs US1, US2 (breadth vote) and US5 (oil and dollar series).
- **US8 (P2)**: needs US1 to US6 (the history build covers all sections). TC-063 and TC-064 need US5.
- **US7 (P3)**: needs US5 (source refresh job and the VIX feed), US6 (posture input) and US8
  (TC-054 uses the history build). TC-134 (in US7) needs US3, US5, US6 and US7.

### Within Each User Story

- Tests first. They must fail before the implementation starts.
- Adapters and pure measures before jobs, jobs before the CLI.
- At each phase checkpoint, run the `reviewer` subagent on the phase diff before the commit
  (CLAUDE.md).

### Parallel Opportunities

- Setup: T003–T008 (after T002).
- Foundational tests: T009–T013. Foundational implementation: T015, T016, T018, T019.
- US1: tests T021–T024 together; then T025.
- US3: tests T034–T039 together; then T040 and T042 together.
- US4: T045 and T046 together.
- US5: tests T049–T052 together; then T053, T054 and T055 together.
- US6: T059 and T060 together.
- US8: T062 and T063 together.
- US7: tests T067–T070 together.
- Polish: T075–T078 together.

---

## Parallel Example: User Story 1

```bash
# All tests for user story 1 together:
Task: "Statistics in tests/unit/marketintel/test_stats.py (TC-003, TC-004, TC-005)"
Task: "Trend and volatility rules in tests/unit/marketintel/test_regime_rules.py"
Task: "Confirmation state in tests/unit/marketintel/test_regime_state.py"
Task: "Analysis job in tests/integration/marketintel/test_analysis.py"
```

## Parallel Example: User Story 3

```bash
Task: "Brief rendering in tests/unit/marketintel/test_brief_render.py"
Task: "Brief job in tests/integration/marketintel/test_brief_job.py"
Task: "Schedule plan in tests/unit/marketintel/test_schedule_plan.py"
Task: "Schedule loop in tests/integration/marketintel/test_schedule.py"
# then
Task: "Brief renderer in src/strikelens/marketintel/brief/render.py"
Task: "Schedule plan in src/strikelens/marketintel/schedule_plan.py"
```

---

## Implementation Strategy

### MVP First (User Story 1, with US2 and US3)

1. Do Phase 1 (Setup, with the spec 001 change) and Phase 2 (Foundational).
2. Do Phase 3 (US1). **Stop and check**: the regime tests pass and `intel analyze` stores a
   snapshot.
3. Add US2 (breadth) and US3 (brief and schedule). Together, the three P1 stories give the daily
   brief with regime and breadth.

### Incremental Delivery

1. Setup + Foundational → the foundation is ready.
2. US1 → daily regime (MVP).
3. US2 → breadth.
4. US3 → the daily brief and the schedule.
5. US4 → rotation ranks.
6. US5 → macro data, Fed dates and the VIX feed.
7. US6 → cross-asset signals and the risk posture.
8. US8 → history build and the read API for other features.
9. US7 → sentiment.

---

## Notes

- [P] tasks use different files and have no dependency on an open task. Test tasks that share a
  steps file (`boundaries_steps.py`) add their own steps to it; merge with care.
- Give each well-scoped task to the `implementer` subagent (CLAUDE.md). The main session keeps
  the design and the cross-module work (T001, T017, T027, T043, T064).
- Check that each test fails before you write the code for it.
- Commit after each task or each small group of tasks.
- Tests never call a real source. T083 and quickstart.md Part B are the only real-source work,
  and the owner does them by hand.
