# Contract: Command Line (`strikelens intel ...`)

**Covers**: FR-004, FR-025, FR-025a, FR-039 to FR-046a, FR-049, FR-050, FR-052 to FR-054 ·
**Tool**: `typer`

The rules of the spec 001 CLI apply: key-value logs in `logs/`, times in Eastern time, and each
report ends with "Not investment advice." The configuration option is `--intel-config`
(default `config/marketintel.yaml`, env `STRIKELENS_INTEL_CONFIG`).

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success, "no change" or "market closed". |
| 1 | Finished with a section that is `stale`, `incomplete` or `not_available`, or a "late" or "stale" brief. |
| 2 | The run failed. |
| 3 | Configuration is not valid. |
| 4 | Another `intel` job holds the lock after the retries (research R15). |
| 64 | Usage error. |

## Commands

### `strikelens intel sources refresh [--macro] [--vix] [--putcall FILE]`

Gets new macro values, release dates, VIX values and (with `--putcall`) imports a put/call
CSV. With no option, it refreshes macro and VIX. Prints the counts for each source.

### `strikelens intel analyze [--date DATE]`

Runs the daily analysis for the last complete session, or for `DATE`. First it makes each
missing snapshot of the configuration version (catch-up, FR-050a). Prints the regime, the
posture, the status of each section and the snapshot revision. Prints `no change` when the
inputs did not change (FR-007).

### `strikelens intel brief write [--day DATE]`

Runs the brief job for the brief day (default: today). Uses the wait rule (FR-039a).
Prints `market closed` on a day with no session.

### `strikelens intel brief show [--day DATE] [--version N]`

Prints a stored brief. Default: the latest brief, last version.

### `strikelens intel regime [--date DATE] [--history FROM TO]`

Prints the regime and its reasons, or the list of regime changes in a range.

### `strikelens intel macro calendar [--days N]`

Prints the next Fed meeting and the next release of each configured series, in ET, or "time
not known" (US5-AS5). There is no window by default. `--days N` adds the list of all events in
the next N sessions.

### `strikelens intel history build [--from DATE] [--rebuild]`

Loads macro vintages and VIX history, then builds a snapshot for each session after the
warm-up period (FR-049). `--rebuild` builds with the current configuration version and keeps
the rows of the old versions (FR-050).

### `strikelens intel coverage [--index SP500]`

Prints, for each year, the share of point-in-time members that have bars (research R5, O-2).

### `strikelens intel schedule run`

Runs the schedule loop in the foreground (research R11). Each check (default 60 s) runs the
jobs that are due or missed today: the after-close chain (spec 001 refresh → source refresh →
analysis), then the brief. Each step has a time-out. A failed or timed-out step is recorded in
`intel_run`, and the chain continues (FR-055 to FR-059). Prints the next job and its time.
Stops cleanly on Ctrl-C: it ends the running step and closes the stores.

### `strikelens intel view [--port N]`

Starts the local read-only view (User Story 9, contracts/view.md) on `view.host` and
`view.port` and prints its address. It runs until Ctrl-C. It opens no store as a writer.

### `strikelens intel versions`

Prints each configuration version with its first and last data date (SA-9).
