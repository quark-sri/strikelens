# Contract: Local View (`strikelens intel view`)

**Covers**: User Story 9, FR-061 to FR-067, SC-010 · **Technology**: Streamlit + Plotly
(docs/TECH_NOTES.md "Execution & UX")

The view is a read-only Streamlit app in `src/strikelens/view/`. It reads only through the
spec 002 read API (contracts/read-api.md) and the spec 001 read API. It writes nothing, runs no
job and calls no external source (FR-062).

## Pages

Each story phase adds its page. A page that is not built yet is not in the menu.

| Page | Story | Shows |
|------|-------|-------|
| Market data | spec 001 | a symbol: daily closes (chart, split-adjusted), the last complete session, the spec 001 notices |
| Regime | US1 | confirmed trend and volatility state, pending state and count, regime start, inputs (close, averages, slope, volatility, percentiles, VIX); a chart of the benchmark close with the 50 and 200 averages and the regime as colored bands; the regime changes |
| Breadth | US2 | for each index: members, covered, coverage, advancing, declining, net, A-D line chart, percent above 20/50/200, new highs and lows, left-out counts, incomplete flag |
| Brief | US3 | the brief text of a day (latest version or a chosen version), its flags (late, stale) and the list of versions |
| Rotation | US4 | sector and industry tables: RS score, momentum, rank, rank change, quadrant; a quadrant chart (score against momentum) |
| Macro | US5 | the macro items with value, value date, release date, change, inversion state; the next events (Fed meetings and releases) |
| Cross-asset and posture | US6 | each asset: value, trend, changes; the posture result, total and the vote of each input |
| Sentiment | US7 | VIX term structure (9-day, 30-day, 3-month, 6-month), state, ratio, percentiles, put/call and its average, flags |
| Runs | all | the last job runs: kind, trigger, data date, start, end, result, counts |

## Rules

1. Each page has a date picker. The default is the latest data date with a snapshot of the
   current configuration version (`latest_data_date()`). With no snapshot, the picker has no
   default date (decisions Q22).
2. Header (FR-064, decisions Q21):
   - Snapshot pages (Regime, Breadth, Rotation, Macro, Cross-asset and posture, Sentiment):
     data date, run ID, configuration version, snapshot revision, and the notices of the
     result that the page shows. A notice of another section is not on the page (decisions
     Q26).
   - Market data: symbol, date range, last complete session, `as_of`, the spec 001 notices.
   - Brief: brief day, version, data date, configuration version, run ID, late and stale flags.
   - Runs: no header; each row shows run ID, kind, trigger, configuration version, data date,
     start, end and result.
3. No snapshot (FR-065, decisions Q22):
   - For the asked date, with a snapshot on another date: `no snapshot for <date>` and
     `latest: <date>` (`latest_data_date()`, which can be after the asked date).
   - With no snapshot of the current configuration version: `no snapshot yet`.
   - The page then shows no tables and no header of another date.
   - A section of the snapshot that is `not_available` shows `<section>: not available` and
     the reason, with the header.
4. Store errors (FR-066, decisions Q23, Q24). The view reads with no busy retries: one try for
   each read. It answers in 2 seconds or less while a writer holds a store.
   - Intel store busy: `store busy, try again`.
   - Intel store missing: `no market intelligence store yet: run "strikelens intel analyze"`.
   - Spec 001 store busy (Market data page): `market data store busy or unreadable, try again`. The spec 001
     read API raises `StoreUnavailableError` for a locked file and for a missing file; the view
     reader shows this message when the spec 001 store file exists (decisions Q28).
   - Spec 001 store missing (the file does not exist): `no market data store yet: run
     "strikelens data backfill"`.
   - After an error, the page makes no other read and shows no tables and no traceback.
   - Exception (decisions Q33): on the Regime page, a spec 001 error removes only the close
     series of the chart and adds `closes of <benchmark> not shown: <message>`.
5. Each page ends with `Not investment advice.`
6. Numbers (SC-010, decisions Q25): a shown number equals the read API value after the
   rounding of contracts/brief.md. A DECIMAL value of an external source is shown as stored.
   Coverage and `rv20` show as percents with 1 decimal (fraction × 100, half up; decisions
   Q34).
7. The view listens on `view.host` (default `127.0.0.1`) and `view.port` (default 8502). The
   `--port` option of `strikelens intel view` overrides `view.port` (FR-067). A bad `view.host`
   or `view.port` (not 1 to 65535) stops the command with exit code 3 and
   `<file>: view.<field>: <reason>`. Bad values (decisions Q31): a `view.host` that is not an
   IPv4 or IPv6 address or `localhost`; a `view.port` or `--port` value that is not a whole
   number from 1 to 65535. The `view:` values do not change the configuration version.
8. Menu (FR-063): the menu lists exactly the built pages. A page that is not built yet is not in
   the menu. The list of built pages is one constant in `view/app.py`.
9. Macro page: the macro items of the snapshot, and the events from the data date to 30 days
   later (`get_macro_events`, `as_of` = the snapshot `usable_from`).
10. Brief page (decisions Q29): the brief whose `data_date` is the picked date (found with
    `list_briefs`); the latest version, or the chosen version (`get_brief`); the list of its
    versions. With no brief for the date: `no brief for data date <date>`. An unknown version
    shows `no brief version <n> for <day>`.
11. Each page reads only through `view/data.py`. A view connection is open only for one read
    (FR-060), so a job can open a store as a writer while the view is open. The view reads the
    spec 001 store only inside `open_reader()`, never through the default reader of the
    process (research R15).
12. Range (decisions Q30): the Market data, Regime and Breadth tables and charts show the 252
    sessions up to and including the picked date, or fewer when the store has fewer.

## Layout of the code

- `view/app.py`: the Streamlit entry point and the page menu.
- `view/pages/<page>.py`: one module for each page. Each page module has a pure function
  `build(data) -> PageModel` (tables, chart series, header fields, messages) that is unit
  tested, and a thin `render(model)` that calls Streamlit and Plotly.
- `view/data.py`: the one reader of the view. It reads through the read APIs with no busy
  retries and maps the errors of rule 3 and rule 4 to messages.
- `view/server.py`: builds the Streamlit start command (host, port) for `strikelens intel view`.
