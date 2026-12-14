# Contract: Command Line (`strikelens data ...`)

**Covers**: FR-016, FR-017, FR-023, FR-029, FR-030, FR-031 · **Tool**: `typer`

The owner uses these commands. Each command writes key-value logs (`structlog`) to `logs/`.
Each report ends with the line "Not investment advice." (constitution, US market rules).
All times in reports are US Eastern time (FR-012).

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success, or "no new data", or "market closed". |
| 1 | The run finished with quarantine items or gaps (`partial`). |
| 2 | The run failed. |
| 3 | Configuration is not valid (constitution III). |
| 4 | Another ingest job holds the lock. |
| 64 | Usage error: a bad option or a missing argument, for example `--note` (Q23). |

## Commands

### `strikelens data backfill [--symbols AAPL,MSFT] [--from DATE] [--resume]`

Loads the full window (default: 10 years from configuration) for the universe or for the given
symbols. `--resume` continues from the checkpoint of the last unfinished backfill (FR-016). With
no unfinished backfill it prints `nothing to resume` and exits 0. When the configuration version
differs from the checkpoint, it prints the change and exits 3 (FR-016a, Q27).
Prints the run ID and the counts.

### `strikelens data refresh [--intraday]`

Adds new sessions and corporate actions (FR-017). It prints `market closed` on a day that is
not a session. It prints `no new data` when nothing is new. `--intraday` also refreshes the
watchlist intraday bars.

### `strikelens data membership refresh`

Loads the index change lists and takes a Russell 1000 snapshot (FR-013a, FR-013b).

### `strikelens data check [--symbols ...]`

Runs the quality checks again on stored data (FR-024).

### `strikelens data status SYMBOL [--json]`

Shows the status of one symbol (FR-030):

```
AAPL  (sid 101, stock, NASDAQ)
History       2016-12-15 → 2026-12-14   complete
Last refresh  2026-12-14 17:42 ET  (run 01JF…)   source alpaca
Gaps          0
Quarantine    1 open   2024-08-05 unexplained large move
Actions       split 4:1 2020-08-31 · 39 cash dividends
Indexes       SP500 (since ≤ 2016-12-15) · NDX · R1000 (snapshot since 2026-12-15)
Notices       SURVIVORSHIP_BIAS: R1000 history starts 2026-12-15
Not investment advice.
```

For a symbol that is not tracked, it prints `AAPLX is not tracked` and exits with code 0.

### `strikelens data summary [--json]`

Shows the universe summary (FR-031): the count of symbols that are current, stale, with gaps,
with open quarantine items, and the result of the last run of each type.

### `strikelens data quarantine list [--open]`

Lists quality items with their reasons.

### `strikelens data quarantine accept ITEM_ID --note TEXT`
### `strikelens data quarantine replace ITEM_ID --file CORRECTED.json --note TEXT`

Records the owner decision with the user name from the environment and the time (FR-029).
`replace` keeps the old values in `bar_revision`.

### `strikelens data calendar [--from DATE] [--to DATE]`

Prints sessions with open and close times in ET and UTC, and marks early closes.

## `--json`

With `--json`, the command prints one JSON object that has the same fields. Tests use this
output.
