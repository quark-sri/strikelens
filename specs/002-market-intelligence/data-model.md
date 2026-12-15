# Data Model: Market Intelligence

**Feature**: [spec.md](./spec.md) · **Store**: `data/marketintel.duckdb` (research R1)

All time stamps are `TIMESTAMPTZ` in UTC. Each table that holds a calculated result has the key
(`data_date`, `config_version`). `run_id` is a ULID. `reasons` and `notices` are JSON arrays
(see "Notice" below). Derived measures are `DOUBLE`. Values from an external source are
`DECIMAL(18,6)`. In the result tables these columns copy an external value and are
`DECIMAL(18,6)`: `cross_asset_signal.value`, `macro_view.value`, `macro_view.change`,
`sentiment_reading.vix_9d`, `vix_30d`, `vix_3m`, `vix_6m` and `pc_ratio`. The credit-stress
ratio in `cross_asset_signal.value` is rounded to 6 decimal places.

## Runs and snapshots

### intel_run

| Column | Type | Rule |
|--------|------|------|
| run_id | VARCHAR PK | ULID |
| kind | VARCHAR | `marketdata_refresh`, `sources_refresh`, `analysis`, `history_build`, `brief` |
| trigger | VARCHAR | `schedule`, `schedule_catch_up`, `manual` |
| config_version | VARCHAR | hash of the result fields of `marketintel.yaml` only (contracts/config.md) |
| data_date | DATE NULL | |
| started_at, ended_at | TIMESTAMPTZ | |
| result | VARCHAR | `ok`, `partial`, `failed`, `no_change`, `market_closed`, `timed_out` |
| counts | JSON | written, skipped, notices |

FR-004, FR-044.

### snapshot

| Column | Type | Rule |
|--------|------|------|
| data_date | DATE | PK part |
| config_version | VARCHAR | PK part |
| revision | INTEGER | PK part; 1 = first (FR-007b) |
| input_fingerprint | VARCHAR | hash of: bar counts, last `retrieved_at` of the inputs, source value dates |
| run_id | VARCHAR | FK intel_run |
| created_at | TIMESTAMPTZ | the snapshot is usable from the next session open (FR-048a) |
| source_as_of | TIMESTAMPTZ | `as_of` used for spec 001 reads |
| macro_point_in_time | BOOLEAN | false → notice "macro not point in time" (FR-027a) |
| sections | JSON | each section: `ok`, `stale`, `incomplete`, `not_available` + reason |
| notices | JSON | |

A re-run with the same fingerprint writes nothing (FR-007). A re-run with a new fingerprint
adds a revision (FR-007b). A rebuild with a new version adds rows (FR-050). Reads give the
latest revision, or the latest revision made at or before a given time. All result tables
below have the key (`data_date`, `config_version`, `revision`) plus their own key parts.

## Results (one row for each data date and config version, unless stated)

### regime

| Column | Type | Rule |
|--------|------|------|
| trend_state | VARCHAR | `uptrend`, `sideways`, `downtrend` (confirmed) |
| trend_pending | VARCHAR NULL | raw state not confirmed yet |
| trend_pending_count | INTEGER | sessions of the pending state |
| vol_state | VARCHAR | `low`, `normal`, `high` (confirmed) |
| vol_pending, vol_pending_count | | as above |
| regime_start | DATE | confirmation date of the confirmed regime (the session where it became confirmed) |
| stale | BOOLEAN | FR-012: last regime kept |
| inputs | JSON | close, sma50, sma200, slope200, rv20, rv_pct, vix, vix_pct |
| reasons | JSON | |

State: raw state → pending (count < N) → confirmed (count = N). A return to the confirmed state
clears pending. A stale session does not change the count. The state is a replay of the
benchmark series, not a read of the previous row (FR-010a, research R4).

### regime_change

`data_date`, `config_version`, `old_regime`, `new_regime`, `reasons`. FR-011. A trend change
and a volatility change on the same session give one row.

### breadth

Key adds `index_code` (`SP500`, `NDX`, `R1000`).

| Column | Type | Rule |
|--------|------|------|
| members | INTEGER | point-in-time members on the data date |
| covered | INTEGER | members with a clean bar on the data date |
| coverage | DOUBLE | covered / members |
| advancing, declining, unchanged | INTEGER | sum = members with a clean bar today and on the previous session |
| left_out_no_prev | INTEGER | FR-013a |
| net_advances | INTEGER | advancing − declining |
| ad_line | BIGINT | sum of `net_advances` from the first session after the warm-up (FR-015) |
| pct_above_20, pct_above_50, pct_above_200 | DOUBLE | |
| left_out_20, left_out_50, left_out_200 | INTEGER | FR-016 |
| new_highs, new_lows, left_out_52w | INTEGER | FR-017 |
| incomplete | BOOLEAN | coverage < limit (FR-018) |
| notices | JSON | survivorship, stale, quarantine |

### rotation_rank

Key adds `group_kind` (`sector`, `industry`) and `symbol`.

| Column | Type | Rule |
|--------|------|------|
| rs_by_period | JSON | `{sessions: rs}` for each period used |
| weights_used | JSON | after the re-weight of FR-023 |
| periods_left_out | JSON | |
| rs_score | DOUBLE | |
| rs_momentum | DOUBLE | score − score 10 sessions before |
| rank | INTEGER | 1 = highest score, within the group kind |
| rank_change | INTEGER NULL | rank 5 sessions before − rank now |
| quadrant | VARCHAR | `leading`, `weakening`, `lagging`, `improving` |

### cross_asset_signal

Key adds `asset` (`dollar`, `bonds`, `gold`, `oil`, `credit_stress`). Columns: `instrument`
(ticker or series ID, or `HYG/IEF`), `value`, `trend_state`, `change_by_period` (JSON),
`value_date` (the date of the value; it can be earlier than the data date for macro series),
`notices`. FR-032, FR-032a.

### macro_view

Key adds `item` (series ID or spread name, for example `10Y-2Y`). Columns: `value`,
`value_date`, `release_date`, `change`, `inverted` (BOOLEAN NULL), `inverted_sessions`,
`below_zero_count`, `notices`. FR-028 to FR-029.

### sentiment_reading

Columns: `vix_9d`, `vix_30d`, `vix_3m`, `vix_6m`, `term_state` (`contango`, `backwardation`, `not_available`; equal values are `contango`),
`vix_ratio_30d_3m`, `vix_pct`, `pc_ratio`, `pc_ma10`, `pc_pct`, `flags` (JSON), `notices`.
FR-036 to FR-038.

### risk_posture

Columns: `result` (`risk_on`, `neutral`, `risk_off`, `not_available`), `total`, `votes` (JSON:
input, value, vote or `no_vote` with reason), `missing_inputs` (JSON). FR-033 to FR-035a.

## External data

### macro_observation

| Column | Type | Rule |
|--------|------|------|
| series_id | VARCHAR | PK part |
| period_date | DATE | observation period start; PK part |
| realtime_start | DATE | release date of this value; PK part |
| realtime_end | DATE NULL | NULL = still current |
| value | DECIMAL(18,6) NULL | NULL = "." in the source |
| source | VARCHAR | `fred` or `alfred` |
| retrieved_at | TIMESTAMPTZ | |

As-of read (FR-027): for a time T, a row is public from `realtime_start` plus the configured
release time of the series in ET (00:00 ET when the series has no release time). Take the
public row with the largest `realtime_start`. The first value is the row with the smallest `realtime_start` (FR-026).

### macro_event

`event_id`, `kind` (`fed_meeting`, `release`), `series_id` NULL, `event_date`, `event_time_utc`
NULL (NULL = "time not known"), `scheduled` BOOLEAN, `status` (`scheduled`, `released`,
`delayed`), `source` (`fred` or `fed_calendar_file`), `retrieved_at`. FR-030 to FR-031b. The
Fed calendar file is data here, not configuration (research R10).

### vix_value

`index_code` (`VIX9D`, `VIX`, `VIX3M`, `VIX6M`), `session_date`, `close` DECIMAL(18,6), `source`,
`retrieved_at`. PK (`index_code`, `session_date`).

### putcall_value

`session_date` PK, `equity_pc_ratio` DECIMAL(18,6), `source` (file name), `retrieved_at`.

## Brief

### brief

| Column | Type | Rule |
|--------|------|------|
| brief_day | DATE | PK part |
| version | INTEGER | PK part; 1 = first brief (FR-046a) |
| data_date | DATE | |
| config_version | VARCHAR | |
| run_id | VARCHAR | |
| written_at | TIMESTAMPTZ | time of the store write (after the busy retries) |
| late | BOOLEAN | written after the session open (FR-045) |
| stale | BOOLEAN | written from an earlier snapshot (FR-039b) |
| missing_data_date | DATE NULL | |
| content | VARCHAR | Markdown |
| word_count | INTEGER | ≤ 800 |

A new version is added only when the snapshot used differs from the one of the last version.

## Notice

JSON object: `code`, `text`, `symbols`, `dates`. Codes: the spec 001 codes passed through
(`STALE_DATA`, `QUARANTINED_GAP`, `HISTORY_NOT_AVAILABLE`, `SURVIVORSHIP_BIAS`,
`QUARANTINED_ACTION`, `UNKNOWN_SYMBOL`) and the spec 002 codes `VIX_NOT_AVAILABLE`, `SHORT_HISTORY`,
`MACRO_NOT_POINT_IN_TIME`, `YIELD_CARRIED`, `PERIOD_LEFT_OUT`, `INPUT_MISSING`,
`LATE_INPUT` (research R2: counts of late bars, late quarantine decisions and late splits),
`SOURCE_FAILED`, `STEP_TIMED_OUT`.
