# Quickstart: Market Intelligence

**Feature**: [spec.md](./spec.md) · **Commands**: [contracts/cli.md](./contracts/cli.md) ·
**Configuration**: [contracts/config.md](./contracts/config.md)

## Part A — automated checks (no network)

Prerequisites: spec 001 set-up (`uv sync`). No keys are needed.

```bash
uv run pytest tests/unit/marketintel tests/integration/marketintel tests/contract/marketintel
uv run pytest --cov=strikelens --cov-fail-under=80
uv run ruff check . && uv run mypy --strict src
uv run python scripts/check_traceability.py specs/002-market-intelligence
```

Expected: all tests pass with recorded data and a frozen clock. The traceability script finds
exactly one test for each automated `@TC-NNN` case.

## Part B — manual checks with real sources (owner)

Prerequisites: a spec 001 store after a backfill (spec 001 quickstart), `FRED_API_KEY` in
`.env`, `config/marketintel.yaml` and `config/fed_calendar.yaml` copied from the examples.

1. **Coverage (O-2)**: `strikelens intel coverage --index SP500`. Record the coverage for each
   year in `decisions.md`. Expected: 95% or more for recent years. Lower years show the
   survivorship warning in breadth.
2. **Sources**: `strikelens intel sources refresh`. Expected: counts for each macro series and
   each VIX index; no error. Optional: `--putcall data/putcall.csv`.
3. **History**: `strikelens intel history build`. Expected: one snapshot for each session after
   the warm-up; the run ends with `ok` or `partial`.
4. **Regime check**: `strikelens intel regime --history 2020-01-01 2020-12-31`. Expected: a
   change to "downtrend" and "high" volatility in March 2020, and back to "uptrend" later in the
   year.
5. **Brief**: `strikelens intel brief write` then `strikelens intel brief show`. Expected: all
   sections or "Not available" lines, 800 words or fewer, the disclaimer.
6. **Schedule**: `strikelens intel schedule run`. Expected: it prints the next job and its time
   in Eastern time. To start it with the computer and restart it after a crash, add a `launchd`
   agent (macOS) with `RunAtLoad` and `KeepAlive` set to true that runs this command.
7. **Missed jobs**: stop the schedule before the close, start it again after the brief time.
   Expected: it runs the missed analysis, then writes the brief marked "late".
8. **Versions**: `strikelens intel versions`. Expected: one version with a full date range.
9. **Local view (TC-178)**: `strikelens intel view`, then open the printed address in a browser.
   Open each built page for the latest data date. Expected: each chart has data and agrees with
   its table; each page shows its header and ends with "Not investment advice.". From another
   computer on the same network, the address does not open (FR-067).
