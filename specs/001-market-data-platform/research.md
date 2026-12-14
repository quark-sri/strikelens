# Research: Market Data Platform (001)

**Date**: 2026-12-15 · **Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md)

Each section gives the decision, the reason and the other choices that we looked at. The
clarifications of 2026-12-15 (free sources only, no default adjustment, and others) are fixed
inputs.

---

## R1. Primary source for daily and intraday bars

- **Decision**: Alpaca Market Data API, free plan, with the `sip` feed for history. History
  requests always end 15 minutes or more before the current time.
- **Rationale**:
  - The free plan gives consolidated (SIP) bars for history when the request ends 15 minutes or
    more in the past. Data starts in 2016. A 10-year window from December 2016 fits.
  - The daily refresh runs after the close, so the 15-minute limit has no effect on it.
  - One request can ask for many symbols. A full refresh of about 1,100 symbols needs few
    requests.
  - Alpaca is also the planned broker (spec 011). One vendor account is simpler.
  - The bars endpoint gives raw (`adjustment=raw`) bars. The system applies adjustments itself
    (R4), so the result does not depend on the vendor's adjustment method.
- **Risk**: Alpaca has no data before 2016. Today (2026-12) the 10-year window starts in
  2016-12, so it fits. A longer window would need the fallback source for the older years. The
  window length comes from configuration.
- **Alternatives considered**:
  - The `iex` feed: free and real-time, but it has only about 2–3% of the volume. Volume and
    the high and low values are wrong for analysis. Rejected for history.
  - yfinance: no official API, and the terms of use do not allow automated use. Rejected as a
    default. It can be a manual tool only.
  - Paid vendors (Polygon/Massive, ThetaData): rejected by clarification Q1.

## R2. Fallback and cross-check source

- **Decision**: Tiingo end-of-day API (free account) for daily bars only.
- **Rationale**:
  - It is an official API with a key. Personal use is allowed on a free account.
  - Its daily history is long (from 1962 for many symbols) and includes many delisted symbols.
    This helps FR-008.
  - Each bar has `divCash` and `splitFactor` fields. The system can use these fields to check
    the corporate actions from the primary source.
  - It is a different data pipeline from Alpaca, so the cross-check (FR-021c, FR-025a) is
    meaningful.
- **Rate limits**: the free account has hourly, daily and monthly limits. The system uses the
  fallback only for (a) gaps, (b) a fixed cross-check sample (default 50 symbols) and (c) large
  moves. This is a small number of requests each day. The limits are configuration values, and a
  token-bucket limiter obeys them (FR-021).
- **Alternatives considered**: Stooq (no official API, CSV only, unclear terms); Alpha Vantage
  free (25 requests each day, too small); yfinance (see R1).

## R3. Corporate actions

- **Decision**: The Alpaca corporate actions endpoint is the primary source for splits, reverse
  splits, cash dividends, special dividends, spin-offs, name and symbol changes and delistings.
  Tiingo `splitFactor` and `divCash` are the cross-check for splits and dividends.
- **Rationale**: One primary source for bars and actions keeps the identity of each security
  the same. A second source finds missing actions. A missing split is the most dangerous data
  error, because it looks like a large move. The large-move check (FR-025a) also finds it.
- **Rules**:
  - When the two sources disagree on a split ratio, the action goes to quarantine.
  - When an action has no adjustment factor (for example a spin-off), the system flags the day
    for review (spec edge case).
- **Open point for implementation**: confirm the coverage dates of the corporate actions
  endpoint with a recorded response. When coverage starts after the window start, the system
  uses Tiingo `splitFactor` and `divCash` for the older years and records Tiingo as the source.
- **Alternatives considered**: SEC EDGAR 8-K text (too much work to parse; it belongs to spec
  004); Nasdaq dividend pages (no API).

## R4. Price adjustment method

- **Decision**: Store raw bars only. Compute adjusted prices on read with backward cumulative
  factors.
  - Split factor for a bar on day *t*: the product of the ratios of all splits with an
    ex-date after *t*.
  - Dividend factor for a bar on day *t*: the product of `(1 − D / C_prev)` over all cash
    dividends with an ex-date after *t*. *D* is the dividend amount and *C_prev* is the raw close
    on the session before the ex-date. This is the CRSP-style method.
  - Volume uses the inverse split factor only.
- **Rationale**:
  - Raw data never changes when a new action arrives (FR-005, user story 4 scenario 3).
  - The "as of" rule (FR-033) is simple: use only actions known on or before the as-of date.
  - Factors are exact `Decimal` values. Results are rounded to 6 decimal places with
    `ROUND_HALF_EVEN` (FR-005a, Q18).
  - An action applies to an as-of read only when it is known and its ex-date session has opened
    (FR-033, Q12).
- **Alternatives considered**: store adjusted series (must be rewritten after each action, and
  as-of queries need old copies); use vendor-adjusted series (the method differs between
  vendors and cannot be checked).

## R5. Trading calendar

- **Decision**: The `exchange_calendars` package, calendar `XNYS`. A thin adapter wraps it. A
  configuration file can add closures that the package does not know yet.
- **Rationale**: It has holidays, early closes and past unplanned closures (for example
  2018-12-05 and 2025-01-09, national days of mourning). It gives session times in UTC, so
  daylight saving time is correct. It is well maintained.
- **Test rule**: Tests check a fixed table of known dates against the published NYSE
  calendar (SC-002). A package update that changes an answer fails the tests.
- **Alternatives considered**: `pandas_market_calendars` (it uses `exchange_calendars`
  inside; one more layer); our own table (too much work and too many errors).

## R6. Point-in-time index membership (clarification Q2)

- **Decision**:
  - **S&P 500**: build the history from a public, dated list of index changes (additions and
    removals with effective dates). Start from today's list and apply the changes backward. The
    source and its version go in the provenance of each record.
  - **Nasdaq 100**: the same method, with the public list of yearly reconstitutions and
    changes during the year.
  - **Russell 1000**: take a snapshot of the holdings of a public Russell 1000 ETF (the
    sponsor's daily holdings file). Save a dated snapshot at each membership refresh (default:
    weekly, and on the day after the yearly June reconstitution).
- **Rationale**: These sources are free. The backward method gives exact dates. Each index
  records its first date of full history (FR-013c), so the warning (FR-015) is exact.
- **Risks**:
  - A public change list can have errors. The loader checks that the member count stays near
    the expected count (S&P 500: 500–505, Nasdaq 100: 100–103). When it does not, the loader
    stops and reports the dates.
  - When the Nasdaq 100 list does not cover all 10 years, the first date of full history is
    later. The warning then covers the older dates. This obeys FR-015.
  - ETF holdings are not exactly the index. The difference is small and the source is recorded.
- **Membership source files are configuration**: the URL or local file path and the parser
  name for each index come from configuration. A recorded copy goes into test fixtures.
- **Alternatives considered**: paid constituent APIs (rejected by Q1); rebuild Russell history
  from reconstitution files (rejected by Q2).

- **Open check (Q22)**: before the first real build, check the real member counts for the 10
  years. If a period had more members (for example many dual-class shares), widen the bounds for
  that period in configuration. The fixture tests keep 500–505 and 100–103.

## R7. Security identity

- **Decision**: StrikeLens gives each security its own stable ID (`sid`, an integer). A ticker
  history table links each ticker to a `sid` with a start date and an end date. The Alpaca asset
  ID is stored as an external ID.
- **Rationale**: Tickers change and are re-used (FR-003). One internal ID keeps the history
  continuous. The vendor IDs stay in the adapters (constitution VII).
- **Alternatives considered**: FIGI (free API, but one more vendor); the ticker as the key
  (breaks on ticker changes).

## R8. Storage

- **Decision**: One local DuckDB database file (`data/marketdata.duckdb`) holds all data of
  this feature: securities, bars, corporate actions, membership, quality items, revisions and
  runs.
- **Rationale**:
  - Size is small: about 1,100 symbols × 2,520 sessions ≈ 2.8 million daily bars. Intraday:
    50 symbols × 90 days × 78 five-minute bars ≈ 350,000 bars. DuckDB handles this on a laptop.
  - DuckDB has an exact `DECIMAL` type, timestamps with time zone, and fast scans.
  - One store is simpler than two. Constitution VII asks for the simplest design.
- **Change from TECH_NOTES**: TECH_NOTES proposes Parquet + DuckDB for market data and
  SQLAlchemy + SQLite for operational data. This feature has no orders or fills, so the
  operational store waits for spec 011. Parquet export can come later when the data grows.
- **Concurrency**: one writer (the ingest job). Readers open the file read-only. A lock file
  stops two ingest jobs at the same time.
- **Alternatives considered**: Parquet files partitioned by symbol (no transactions, harder
  idempotent upserts); SQLite (slow column scans); Postgres (a server is not needed for local
  use, D5).

## R9. Price precision (constitution V)

- **Decision**: Store raw prices as `DECIMAL(18,4)`. Store volume as `BIGINT`. Store dividend
  amounts as `DECIMAL(18,6)`. Store split ratios as two integers (numerator and denominator).
- **Rationale**: US stocks under $1.00 quote in units of $0.0001. Whole cents would lose
  precision for these stocks and for vendor bars of low-priced ETFs. `DECIMAL(18,4)` is an exact
  type, which the constitution allows ("exact decimal types"). Floating point is used only in
  analysis outside this feature.
- **Complexity Tracking**: see plan.md (the deviation from "whole cents").

## R10. HTTP, rate limits and retries

- **Decision**: `httpx` (sync client) in each adapter. A token-bucket limiter for each vendor,
  with limits from configuration. Retries use exponential back-off with a maximum count. A
  response 429 or 5xx counts as a failure of that vendor for that request.
- **Rationale**: Simple and easy to fake in tests with `respx`. Daily volume is small, so async
  code gives no real gain.
- **Alternatives considered**: vendor SDKs (`alpaca-py`): more dependencies, and their types
  must stay in the adapter anyway. Raw HTTP is simpler for two endpoints.

## R11. Quality-check defaults

All values come from configuration (FR-026). Defaults:

| Check | Default |
|-------|---------|
| Stale data | close unchanged and volume 0 for 5 or more sessions in sequence |
| Large move | absolute daily close-to-close change > 25% with no corporate action |
| Large-move base | previous close adjusted for the actions of that day; after a gap or a quarantined bar, the last readable close (Q15) |
| Large-move confirmation tolerance | the fallback move (close and previous close) within 1.0% of the primary close; equal to 1.0% is inside (Q1, Q16) |
| Cross-check sample | 50 symbols (fixed list in configuration), tolerance 0.5% |
| Invalid OHLC | high < max(open, close), low > min(open, close), or high < low |
| Non-positive price | any of open, high, low, close ≤ 0 |
| Negative volume | volume < 0 |
| Closed-day bar | a bar on a date that is not an XNYS session |
| Missing time zone | intraday time stamp with no offset |
| Too many decimals | a vendor price with more than 4 decimal places (FR-006a, Q4) |
| Split not confirmed | the fallback has no record of a primary split: warning (Q5) |

Reason texts (one list, Q26): `gap` "missing session" (or the vendor reason, for example
"halted"); `stale_price` "stale price"; `non_positive_price` "non-positive price"; `invalid_ohlc`
"invalid OHLC values"; `negative_volume` "negative volume"; `closed_day_bar` "bar on a closed day";
`missing_timezone` "time stamp has no time zone"; `too_many_decimals` "price has more than 4
decimals"; `large_move` "unexplained large move"; `split_mismatch` "split ratio mismatch";
`split_unconfirmed` "split not confirmed by fallback source"; `action_review` "corporate action
needs review"; `cross_check` "sources differ".

## R12. Survivorship bias warning and "stale" flag in answers

- **Decision**: Each read answer is a typed result object. It has the data and a list of
  `notices`. A notice has a code (`SURVIVORSHIP_BIAS`, `STALE_DATA`, `QUARANTINED_GAP`,
  `HISTORY_NOT_AVAILABLE`) and a text. It also has `last_complete_session` and
  `adjustment`.
- **Rationale**: The calling feature cannot miss the warnings (FR-015, FR-028, FR-032a/b). The
  status command shows the same notices.

## R13. Tooling (from TECH_NOTES, no change)

Python 3.12+, `uv`, `pydantic` and `pydantic-settings` with YAML configuration, `structlog`,
`typer`, `pytest`, `respx`, `freezegun`, `hypothesis`, `ruff`, `mypy --strict`.
`pandas` comes in with `exchange_calendars`. The package code uses it only inside the calendar
adapter.
