# Data Model: Market Data Platform (001)

**Date**: 2026-12-15 · **Spec**: [spec.md](./spec.md) · **Research**: [research.md](./research.md)

All tables are in one DuckDB file (research R8). All time stamps are `TIMESTAMPTZ` in UTC
(FR-012). Each data table has the provenance columns `source` and `retrieved_at` (FR-022).

Conventions:

- `sid`: the StrikeLens security ID (research R7).
- `session_date`: an XNYS session date (`DATE`). It is a market date, not a UTC date.
- Prices: `DECIMAL(18,4)`. Dividend amounts: `DECIMAL(18,6)` (research R9).
- `source`: a short vendor code from configuration, for example `alpaca`, `tiingo`, `manual`.
- `run_id`: the ingestion run that wrote the row.

---

## 1. security

One stock or ETF.

| Field | Type | Rules |
|-------|------|-------|
| sid | INTEGER PK | Never changes. Never re-used. |
| security_type | ENUM(`stock`, `etf`) | Required. |
| name | VARCHAR | Required. |
| exchange | VARCHAR | Primary listing exchange code. |
| listed_on | DATE | First session with a bar. Null until known. |
| delisted_on | DATE | Last session. Null when it still trades. |
| history_status | ENUM(`complete`, `partial`, `not_available`) | FR-008. `complete`: the stored bars cover each session from max(window start, listing date) to the delisting date (or the last closed session). `partial`: some bars, but not all. `not_available`: no source gives a bar (FR-008a, Q34). |
| external_ids | JSON | Vendor IDs, for example `{"alpaca": "..."}`. Used only by adapters. |
| source, retrieved_at | | Provenance. |

## 2. ticker_history

Links a ticker to a security for a period (FR-003, user story 5 scenario 4).

| Field | Type | Rules |
|-------|------|-------|
| sid | INTEGER FK → security | |
| ticker | VARCHAR | Upper case. |
| valid_from | DATE | Inclusive. |
| valid_to | DATE | Exclusive. Null = current. |
| source, retrieved_at | | |

Rule: For one ticker, periods do not overlap. For one `sid`, periods do not overlap.

## 3. daily_bar

One session of one security. Raw prices only (research R4).

| Field | Type | Rules |
|-------|------|-------|
| sid | INTEGER FK | PK part. |
| session_date | DATE | PK part. Must be an XNYS session. |
| open, high, low, close | DECIMAL(18,4) | Not null. The price and OHLC rules are quality checks, not store constraints: a bad bar is stored with `quality_status = quarantined` (FR-027, Q11). |
| volume | BIGINT | Not null. Negative volume is a quality check (Q11). |
| source | VARCHAR | `alpaca` or the fallback code (FR-021b). |
| retrieved_at | TIMESTAMPTZ | |
| quality_status | ENUM(`clean`, `confirmed_large_move`, `quarantined`, `accepted_by_owner`) | |
| quality_note | VARCHAR | For example "large move confirmed by fallback source". |
| run_id | VARCHAR | |

Readers get only rows with `quality_status` in (`clean`, `confirmed_large_move`,
`accepted_by_owner`) (FR-028).

## 4. intraday_bar

One period of one security (FR-009).

| Field | Type | Rules |
|-------|------|-------|
| sid | INTEGER FK | PK part. |
| interval | ENUM(`5m`, `1h`) | PK part. |
| start_utc | TIMESTAMPTZ | PK part. Inside the regular session of its day. |
| open, high, low, close, volume | as daily_bar | Same rules. |
| source, retrieved_at, quality_status, quality_note, run_id | | As daily_bar. |

Rule: No bar starts at or after the session close of its day (user story 7 scenario 2).

## 5. bar_revision

The old value when a vendor corrects a past bar (FR-020).

| Field | Type | Rules |
|-------|------|-------|
| revision_id | INTEGER PK | |
| sid, session_date | | The changed daily bar. (Intraday corrections: `interval`, `start_utc`.) |
| old_values | JSON | open, high, low, close, volume, source, retrieved_at. |
| new_values | JSON | Same fields. |
| changed_at | TIMESTAMPTZ | |
| run_id | VARCHAR | |

## 6. corporate_action

| Field | Type | Rules |
|-------|------|-------|
| action_id | INTEGER PK | |
| sid | INTEGER FK | |
| action_type | ENUM(`split`, `reverse_split`, `cash_dividend`, `special_dividend`, `spin_off`, `ticker_change`, `merger`, `delisting`) | FR-007. |
| ex_date | DATE | The effective date. Must be an XNYS session for splits and dividends. |
| announced_on | DATE | Null when not known. |
| split_from, split_to | INTEGER | For splits: `split_to` new shares for `split_from` old shares. > 0. |
| cash_amount | DECIMAL(18,6) | For dividends. > 0. |
| related_sid | INTEGER | For spin-offs and mergers. |
| needs_review | BOOLEAN | True when no adjustment factor is known (spin-off edge case). |
| known_at | TIMESTAMPTZ | The time the system first got it. Used by "as of" reads (FR-033). |
| source, retrieved_at, run_id | | |

Unique: (`sid`, `action_type`, `ex_date`).

## 7. index_membership

A period in which a security was in an index (FR-013).

| Field | Type | Rules |
|-------|------|-------|
| index_code | ENUM(`SP500`, `NDX`, `R1000`) | |
| sid | INTEGER FK | |
| start_date | DATE | Inclusive. |
| end_date | DATE | Exclusive. Null = still a member. |
| source, retrieved_at | | Includes the version of the change list or the snapshot date. |

## 8. index_history_coverage

The first date of full history for each index (FR-013c).

| Field | Type | Rules |
|-------|------|-------|
| index_code | PK | |
| full_history_from | DATE | Before this date, reads add a `SURVIVORSHIP_BIAS` notice (FR-015). |
| method | ENUM(`change_list`, `snapshots`) | |
| updated_at | TIMESTAMPTZ | |

## 9. membership_snapshot

A raw Russell 1000 snapshot (FR-013b).

| Field | Type | Rules |
|-------|------|-------|
| index_code, snapshot_date | PK | |
| tickers | JSON | The list as the source gave it. |
| source, retrieved_at, run_id | | |

## 10. quality_item

A finding of a quality check (FR-024 to FR-029). It covers gaps, stale data and quarantine.

| Field | Type | Rules |
|-------|------|-------|
| item_id | INTEGER PK | |
| sid | INTEGER FK | |
| target | ENUM(`daily_bar`, `intraday_bar`, `corporate_action`, `membership`) | |
| target_key | JSON | For example `{"session_date": "2026-03-02"}`. |
| check_name | VARCHAR | For example `invalid_ohlc`, `gap`, `stale_price`, `large_move`. |
| severity | ENUM(`quarantine`, `gap`, `warning`) | `quarantine` hides the data from readers. |
| reason | VARCHAR | Plain text, for example "unexplained large move". |
| values | JSON | The values that failed. |
| found_at | TIMESTAMPTZ | |
| run_id | VARCHAR | |
| status | ENUM(`open`, `accepted`, `replaced`, `closed`) | |
| decided_by, decided_at, decision_note | | Required when status is `accepted` or `replaced` (FR-029). |

State transitions:

```
open ──owner accepts──► accepted   (bar quality_status → accepted_by_owner)
open ──owner replaces─► replaced   (new bar written with quality_status clean after it passes
                                     the checks, old values → bar_revision) (Q28)
open ──later run fixes─► closed    (for example a gap that the fallback fills)
```

A gap with a known reason (for example `halted`) has `severity = gap` and the reason in
`reason`. It is not quarantine (spec edge case).

## 11. ingestion_run

One backfill, refresh or membership load (FR-023).

| Field | Type | Rules |
|-------|------|-------|
| run_id | VARCHAR PK | ULID. Sortable by time. |
| run_type | ENUM(`backfill`, `refresh`, `intraday_refresh`, `membership`, `quality`) | |
| config_version | VARCHAR | Hash of the effective configuration. |
| started_at, ended_at | TIMESTAMPTZ | |
| result | ENUM(`running`, `succeeded`, `partial`, `failed`, `no_new_data`, `market_closed`) | |
| data_date | DATE | The last session that the run covers (constitution VI, Q24). |
| counts | JSON | added (clean bars only), changed, quarantined, gaps, fallback_used (Q17). |
| checkpoint | JSON | For backfill resume (FR-016): the last `sid` and date done. |
| error | VARCHAR | Null when it succeeded. |

## 12. Universe (configuration, not a table)

The universe comes from configuration (FR-002). It names the indexes, the ETF list and the
watchlist. The system resolves it to a set of `sid` values at run time with the membership
tables. See [contracts/config.md](./contracts/config.md).

---

## Derived values (not stored)

- **Adjusted bars**: computed on read from `daily_bar` and `corporate_action` (research R4).
  Only actions with `known_at ≤ as_of` count.
- **Symbol status**: computed from `security`, `daily_bar`, `quality_item`, `ingestion_run`,
  `corporate_action` and `index_membership` (FR-030).
- **Last complete session**: for one symbol, the latest `session_date` with a readable bar. For a
  read of several symbols, the earliest of these dates over the symbols that are not delisted
  (Q32). The `STALE_DATA` notice applies for each symbol whose date is earlier than the last
  closed XNYS session (FR-032b).
