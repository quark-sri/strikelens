# Quickstart and Validation: Market Data Platform (001)

**Date**: 2026-12-15 · **Plan**: [plan.md](./plan.md)

This guide shows how to prove that the feature works. Part A uses only recorded data and needs
no network. Part B uses the real free sources and is a manual check by the owner.

## Prerequisites

- Python 3.12 or later and `uv`.
- For part B only: a free Alpaca account and a free Tiingo account. Put the keys in `.env`
  (see [contracts/config.md](./contracts/config.md)). Do not commit `.env`.

```bash
uv sync
cp config/marketdata.example.yaml config/marketdata.yaml
```

## Part A — automatic checks (no network)

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict src/
uv run pytest --cov=strikelens --cov-fail-under=80
```

Expected result: all tests pass and coverage is 80% or more. The tests use recorded vendor
responses in `tests/fixtures/` and a frozen clock.

**Result (2026-12-15, Phase 10)**: PASS. ruff, `mypy --strict`, the lint scripts, the schema
check and the traceability check (no case without a test) pass. pytest with the slow tests:
324 passed, 1 skipped; coverage is more than 80%. The skipped case is TC-069. It waits for the
recorded Tiingo reference responses (task T008). Part B is not run yet: the owner runs it.

| Scenario | Test location | What it proves |
|----------|---------------|----------------|
| User story 1 (backfill, splits, dividends, provenance, resume, no default adjustment) | `tests/integration/test_backfill.py`, `tests/unit/test_adjustment.py` | SC-001, SC-003, SC-008 |
| User story 2 (calendar: holidays, early closes, DST, unplanned closures) | `tests/unit/test_calendar.py` | SC-002 |
| User story 3 (quality checks, quarantine, large-move cross-check, owner review) | `tests/unit/test_quality_checks.py`, `tests/integration/test_quarantine.py` | SC-006 |
| User story 4 (refresh adds only new data, idempotent, vendor corrections, closed day) | `tests/integration/test_refresh.py`, `tests/unit/test_refresh_rules.py` | SC-004, SC-005 |
| User story 5 (point-in-time membership, delisted, ticker change, warning) | `tests/integration/test_membership.py` | SC-009 |
| User story 6 (symbol status and summary) | `tests/unit/test_status.py`, `tests/contract/test_status_cli.py` | SC-007 |
| User story 7 (intraday watchlist, early close) | `tests/unit/test_intraday.py`, `tests/integration/test_intraday.py` | — |
| Read API rules (stale flag, quarantine gap notice, as-of) | `tests/contract/test_read_api.py` | SC-008a |

## Part B — manual run with real free sources

Use a small universe first. Set `universe.indexes: []` and
`universe.etfs: [SPY, QQQ]`, and add `AAPL, NVDA` to the watchlist.

1. Check the calendar:

   ```bash
   uv run strikelens data calendar --from 2025-11-26 --to 2025-12-01
   ```

   Expected: 2025-11-27 (Thanksgiving) is not listed. 2025-11-28 closes at 13:00 ET.

2. Run a backfill:

   ```bash
   uv run strikelens data backfill --symbols SPY,QQQ,AAPL,NVDA
   ```

   Expected: exit code 0 or 1, a run ID, and about 2,500 bars for each symbol.

3. Check a split:

   ```bash
   uv run strikelens data status NVDA
   ```

   Expected: the actions list shows the 10-for-1 split on 2024-06-10 and the 4-for-1 split on
   2021-07-20.

4. Run the refresh two times:

   ```bash
   uv run strikelens data refresh
   uv run strikelens data refresh
   ```

   Expected: the second run prints `no new data`.

5. Load membership and look at the summary:

   ```bash
   uv run strikelens data membership refresh
   uv run strikelens data summary
   ```

   Expected: the summary shows the counts and the result of the last run. The status of a
   Russell 1000 member shows the `SURVIVORSHIP_BIAS` notice for dates before the first
   snapshot.

6. Full universe: set the indexes back to `[SP500, NDX, R1000]` and run
   `strikelens data backfill`. Then time `strikelens data refresh` after the next close.
   Expected: it finishes within 30 minutes (SC-004).
