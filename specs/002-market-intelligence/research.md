# Research: Market Intelligence

**Feature**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md) · **Date**: 2026-12-15

Each item gives the decision, the reason and the alternatives. The plan had no
`NEEDS CLARIFICATION` items. Open decision O-1 of [decisions.md](./decisions.md) is closed by
R7 to R10, with one new owner decision (O-3, put/call source).

## R1. Package boundary and store

- **Decision**: New subpackage `strikelens.marketintel` with its own DuckDB file
  `data/marketintel.duckdb` and its own lock file. It imports from spec 001 only
  `strikelens.marketdata.api` (read API), `strikelens.calendar` and `strikelens.core`. Only
  the CLI layer (`cli/intel_schedule.py`) calls the public spec 001 refresh job `run_refresh`.
  The lint case of R14 checks this (SA-11).
- **Rationale**: FR-001 and constitution VII. A lint case (as in spec 001) checks the imports.
- **Alternatives**: New tables in the spec 001 file (couples schemas and locks); Parquet files
  (no transactions for the idempotent snapshot write).

## R2. Price kind and the history build

- **Decision**: All price measures use `Adjustment.SPLITS` (FR-007a). The history build reads
  each symbol once for the full range with today's split factors, and runs the measures over
  the series. The daily run reads with `as_of` = the analysis time.
- **Rationale**: A split after date D multiplies all prices before D by the same factor. So
  each measure of this spec gives the same result with or without the later split: close
  against its moving average, close against the previous close, 252-session high and low,
  returns, RS and realized volatility are all ratios inside one series. Dividend adjustment
  would change past returns after each new dividend (BA-8). One read for each symbol is about
  1,100 reads, not 2,500 × 1,100.
- **Late inputs (SA-2)**: The history build reads "as known now". The daily run of D read "as
  known at D". They differ for: a bar retrieved or revised after the open of the next session (the `usable_from` time
  of D; FR-049a, decisions Q10), a quarantine
  decision made after D, a split that became known after its ex-date. Filtering by
  `retrieved_at` is not possible for backfilled data (all of it was retrieved after D). So the
  history build counts these late inputs for each data date and records the notice
  `LATE_INPUT` with the count of each kind (FR-049a). "Stale" is computed for each data date:
  a symbol is stale on D when its last readable session is before D. SC-005 compares only
  sessions with no late inputs. Test data has a late bar, a late quarantine decision and a
  late split.
- **Members by interval (SA-8)**: spec 001 resolves a ticker at the end of the range. So the
  history build groups the members by the ticker that the member list gives on each date, and
  reads each ticker with `end` = the last date it was in a member list. A renamed member is read
  by its old ticker up to the change and by its new ticker after it. A reused ticker gives two
  groups with different end dates. Test data has a renamed and a reused ticker.
- **Alternatives**: `as_of` read for each past date (2,500 times slower); dividend-adjusted
  series (look-ahead in returns).

## R3. Calculation engine

- **Decision**: `numpy` float64 arrays, one array for each symbol, aligned on the calendar
  sessions. Missing sessions are `NaN`. Pure functions in `measures/`. `pandas` only where it is
  already used (calendar).
- **Rationale**: Constitution V allows floats for derived values. Vector operations over about
  600 × 2,500 values are fast. `numpy` is already installed through `pandas`; the plan makes it
  a direct dependency because the package now imports it.
- **Alternatives**: Polars (a new dependency for no need); Decimal loops (too slow, no need).

## R4. Exact rules of the measures

- **Moving average**: simple mean of the last N split-adjusted closes, the data date included.
  No value when fewer than N closes exist.
  A session with no clean bar (missing, stale or quarantined) is skipped: the window is the last N
  AVAILABLE closes. The same rule applies to the slope and to realized volatility (log returns
  between consecutive available closes). While a skipped date is in a window, the result has the
  notice "INPUT_MISSING" with that date (decisions Q20).
- **Series start (FR-010a, SC-005)**: the replay starts at the FIRST stored benchmark session, not
  at a date relative to the data date. The warm-up is the first 252 available closes from there.
  So a daily run, a catch-up and the history build give the same result for one date and the
  same inputs.
- **Slope of the 200-session average**: the average on the data date minus the average 20
  sessions before. Above 0 is rising; below 0 is falling.
- **Realized volatility**: sample standard deviation (ddof 1) of the last 20 daily log returns,
  times √252.
- **Percentile** (spec Terms): the percent of values in the window that are lower than the
  value on the data date. The window is the last N values, the data date included. Equal values
  do not count as lower.
- **Confirmation (FR-010, FR-010a)**: a state machine for each part (trend, volatility). A new
  raw state becomes "pending" with a count. It becomes the confirmed state when it has lasted
  the configured sessions (default 3). A return to the confirmed state clears "pending". A stale
  session does not change the count. Each run replays the machine over the benchmark series
  from the end of the warm-up (one symbol, about 2,500 steps), so it never depends on a stored
  earlier state (SA-3).
- **A-D line (FR-015)**: the sum of the stored daily net counts from the first session after the
  warm-up. The catch-up fills each missing date first, so the sum has no hole.
- **Advancing and declining**: compare the split-adjusted close on the data date with the
  close of the previous session. Exact equality is "unchanged".
- **RS for a period of N sessions**: (close_t / close_{t-N}) of the symbol divided by the same
  ratio of the benchmark. This is (1 + r_symbol) / (1 + r_benchmark).
- **RS score**: the weighted mean of the RS values; when a period is left out (FR-023), the
  weights of the other periods are divided by their sum.
- **Posture votes**: the table "Default limits". A missing input or a breadth result that is
  "incomplete" does not vote. Macro inputs do not vote on a "macro not point in time" date.
- **Rationale**: Each rule is fixed, so test cases can state exact expected values (PM-4).

## R5. Breadth reads and coverage

- **Decision**: For each data date, get the members with `get_index_members`. For the daily run
  read about 260 sessions of each member (200-session average plus the 252-session window).
  Coverage = members with a clean bar on the data date ÷ members. A member with
  `HISTORY_NOT_AVAILABLE` or no bars counts as not covered and adds the survivorship warning
  (FR-019).
- **O-2 (real coverage)**: Measured in the plan phase is not possible without the real data
  (spec 001 T008 is still open). The command `strikelens intel coverage` (contracts/cli.md)
  reports the coverage for each year. The owner runs it in quickstart Part B before the
  history build. O-2 stays open until then.

## R6. Sector and industry lists

- **Decision**: Sectors: the 11 SPDR sector ETFs of the spec 001 universe. Industries: the 7
  industry ETFs of the spec 001 universe now (SMH, XBI, KRE, XHB, XOP, ITB, IYT), plus the ones
  the owner adds. `config.md` lists a suggested set of about 20 more. Each listed ETF must be in
  the spec 001 universe; the configuration check stops with the ticker otherwise.
- **Rationale**: FR-024 (D-1). XLRE (2015) and XLC (2018) start inside the 10-year window; the
  rule of FR-023 handles them.

## R7. Macro data and vintages

- **Decision**: FRED API for the release calendar, and the vintage request of ALFRED (the same
  API with `realtime_start=1776-07-04`, `realtime_end=9999-12-31` and `observation_start` =
  since) for both the history and the daily refresh. Rows are upserted on (`series_id`,
  `period_date`, `realtime_start`). The FRED key comes from the environment (`FRED_API_KEY`).
  The release date of a value is its `realtime_start`.
- **Why not the plain request (SA-6)**: an observations request with no real-time arguments
  uses today as its real-time period, so `realtime_start` = the refresh day, not the release
  day. This would add a row each day and give wrong release dates. A recorded FRED response
  with real `realtime_*` values is a contract test.
- **Series with no vintages**: the first-seen date is the release date, and the snapshot has
  `macro_point_in_time` = false for dates before the first refresh (FR-027a).
- **Default series**: 3-month, 2-year and 10-year Treasury yields (`DGS3MO`, `DGS2`, `DGS10`),
  effective federal funds rate (`DFF`), CPI and core CPI (`CPIAUCSL`, `CPILFESL`), core PCE
  price index (`PCEPILFE`), spot WTI crude (`DCOILWTICO`), broad dollar index (`DTWEXBGS`) and
  the 30-day VIX (`VIXCLS`) as the fallback for the Cboe file.
- **Release times**: FRED gives dates only. The configuration gives each series a time (for
  example CPI 08:30 ET). No time gives "time not known" (FR-030a).
- **Rate limit**: The FRED limit is about 120 requests each minute. The adapter uses the spec 001
  rate limiter.
- **Bond-market holidays**: daily yields have no value on SIFMA holidays. The measure carries
  the last value with its date (FR-028a).
- **Alternatives**: BLS and Treasury APIs one by one (more adapters, no vintages).

## R8. VIX indexes

- **Decision**: The Cboe daily history CSV files (`VIX_History.csv`, `VIX9D_History.csv`,
  `VIX3M_History.csv`, `VIX6M_History.csv` under `cdn.cboe.com/api/global/us_indices/daily_prices/`).
  `VIXCLS` from FRED is the fallback for the 30-day VIX. The 9-day file URL is not confirmed
  yet; a setup task records the real files (same as spec 001 T008).
- **Rationale**: Free, daily, full history (VIX from 1990, VIX3M from 2007). A file covers the
  full history, so the history build needs one request for each index.
- **Point in time**: a VIX close for session D is public after the close of D. The retrieval
  time is recorded.

## R9. Put/call ratio

- **Facts**: The free Cboe equity put/call files end on 2019-10-04. After that, Cboe shows the
  ratio only on daily web pages, with no download. Third-party series are not free or not
  current.
- **Decision**: A port `PutCallSource` with one adapter in this plan: a CSV file import
  (`date,equity_pc_ratio`). The owner can convert the Cboe archive and add new values. No web
  scraping. The percentile uses the "short history" rule (FR-037a). Missing values do not stop
  any job (FR-037b).
- **Owner decision O-3 (decided 2026-12-15)**: file import only (decisions.md O-3).

## R10. Fed meeting calendar

- **Decision**: A YAML file `config/fed_calendar.yaml` that the owner keeps: date, end date,
  statement time (default 14:00 ET), and `scheduled: true|false`. The file check stops on a bad
  date. The source refresh loads it into `macro_event` with `retrieved_at`. It is data, not
  configuration, so it does not change the configuration version (SA-4). The adapter is a
  port, so a later source can replace the file.
- **Rationale**: No official API (BA-7). Eight meetings each year are easy to copy.

## R11. Schedule

- **Decision**: `marketintel/schedule_plan.py` is a pure function: from the calendar, the clock
  and the `intel_run` records, it gives each job that is due or missed on the current day
  (FR-055). Jobs: (a) after-close job at session close + the spec 001 vendor delay: spec 001
  `run_refresh`, then the source refresh, then the daily analysis (FR-052); (b) brief job at
  session open − 90 minutes (FR-053). The loop in `cli/intel_schedule.py` checks each 60 s, runs
  each step in a worker with a time-out (FR-058), and records each step in `intel_run`.
- **Failure rules (SA-7)**: spec 001 refresh failed or locked → the analysis still runs with the
  stale notices (FR-056). Source failure → notices, the chain continues (FR-057). Computer
  asleep or off → at the next check, the missed after-close job runs, then the brief is written
  "late" (FR-055, FR-045). A manual job holds the intel lock at brief time → the brief job
  waits by the wait rule, then writes a "stale" brief (FR-059); the brief table write waits for
  the lock with short retries. The history build releases the lock between batches of 5 s or
  less (decisions Q8). Each step runs through the step-runner port with a cancel token, and
  waits use the Sleeper port (decisions Q18, Q19). Crash → the owner runs the loop as a launchd agent with
  `KeepAlive` (quickstart).
- **Rationale**: Two jobs only. Tests drive 20 sessions with a frozen clock (SC-001).
- **Alternatives**: APScheduler (a new dependency and a job store); cron only (no calendar).

## R12. Brief rendering and storage

- **Decision**: Markdown text from fixed Python templates (`brief/templates.py`), with no
  template engine. The brief is stored in the database (versions, flags) and written to
  `reports/briefs/YYYY-MM-DD.md` (`reports/` is ignored by git). `strikelens intel brief show`
  prints it. A test checks the 800-word and 10-line limits on all fixture snapshots.
- **Alternatives**: Jinja2 (a new dependency for 7 sections); HTML (spec 012 adds the web view).

## R13. Performance

- **Estimate**: History build: about 1,100 symbol reads (about 3 ms each on the spec 001 file) +
  2,500 member reads + vector measures → a few minutes. Macro vintages: about 15 requests.
  Daily run: about 650 symbol reads of 260 sessions → under 1 minute.
- **Check**: an integration test with a synthetic store of 600 symbols × 300 sessions must
  finish the daily run inside the SC-008 limit of 10 minutes; it reports a warning at 60
  seconds or more (TC-111).

## R15. Store connections (SA-1)

- **Facts**: spec 001 `api._default_reader()` opens the spec 001 file read-only once and keeps
  it in a module global for the process. DuckDB does not let one process hold the file
  read-only and open it as a writer. Across processes, an open connection blocks a writer.
- **Decision**: (1) A spec 001 change adds `open_reader()` to its read API: a context manager
  that opens a read-only store, makes it the reader of the block (as `use_reader` does) and
  closes it on exit. (2) Each spec 002 job step reads spec 001 inside one `open_reader()`
  block. The history build loads its series into memory inside the block, then closes it.
  (3) The `marketintel` store is opened as a writer only inside a write step; the read API
  opens it read-only for each call. (4) A busy store gives the typed error `StoreBusyError`;
  the schedule retries with backoff (1, 2, 4, 8 s, up to the step time-out). (5) An integration
  test runs two schedule days in one process.
- **Alternatives**: keep the global reader (fails on day 2); one process for each step (slow
  start, harder tests).

## R14. Testing approach

- **Decision**: As in spec 001. Unit tests for each measure (with `hypothesis` for percentile,
  RS, quadrant and vote boundaries). Integration tests for jobs with a temporary DuckDB file, a
  fake spec 001 reader and recorded adapters. Contract tests (pytest-bdd) for the read API, the
  CLI and the brief. A lint case checks that `marketintel` imports no spec 001 module except the
  read API, the calendar and core.
