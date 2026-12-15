# Contract: Configuration (`config/marketdata.yaml`)

**Covers**: FR-001, FR-002, FR-021, FR-021a–c, FR-025a, FR-026 · constitution III

The system reads this file at start-up and checks it with a `pydantic` model. When a value is
not valid, the system stops with exit code 3. The message names the file, the field and the
reason. A JSON Schema is generated from the model to `config/schema/marketdata.schema.json`.

Secrets are not in this file. They come from the environment (`.env`, not in git):
`ALPACA_API_KEY_ID`, `ALPACA_API_SECRET_KEY`, `TIINGO_API_TOKEN`.

## Example with the default values

```yaml
version: 1

store:
  path: data/marketdata.duckdb

history:
  daily_years: 10            # FR-004
  intraday_days: 90          # calendar days (FR-009, Q9)
  intraday_intervals: [5m, 1h]  # 1h is built from 5m bars from the open (FR-009a, Q3)

refresh:
  recheck_sessions: 5        # sessions fetched again, counted back from the last stored session (FR-020a, Q20, Q36)

universe:
  indexes: [SP500, NDX, R1000]        # FR-001
  etfs:                                # about 50 sector and asset ETFs
    - SPY
    - QQQ
    - IWM
    - DIA
    - XLB
    - XLC
    - XLE
    - XLF
    - XLI
    - XLK
    - XLP
    - XLRE
    - XLU
    - XLV
    - XLY
    - TLT
    - IEF
    - SHY
    - LQD
    - HYG
    - GLD
    - SLV
    - USO
    - UUP
    - VNQ
    - EFA
    - EEM
    # ... full list in the file
  watchlist: []                        # up to 50 symbols (D3)
  watchlist_max: 50

sources:
  primary: alpaca                      # FR-021a
  fallback: tiingo
  alpaca:
    base_url: https://data.alpaca.markets
    feed: sip
    min_delay_minutes: 15
    rate_limit_per_minute: 180
  tiingo:
    base_url: https://api.tiingo.com
    rate_limit_per_hour: 50
    rate_limit_per_day: 1000

membership:
  SP500:
    method: change_list
    source: <url or local file>
    parser: sp500_changes
  NDX:
    method: change_list
    source: <url or local file>
    parser: ndx_changes
  R1000:
    method: snapshots
    source: <ETF holdings file url>
    parser: etf_holdings_csv
    refresh_every_days: 7

quality:
  stale_price_sessions: 5              # user story 3 scenario 3
  large_move_pct: 25                   # FR-025a
  large_move_confirm_tolerance_pct: 1.0
  cross_check:
    sample: [AAPL, MSFT, JPM, XOM, SPY] # 50 symbols in the real file
    tolerance_pct: 0.5

http:
  timeout_seconds: 30
  max_retries: 4
  backoff_seconds: 2

extra_closures: []                     # dates the calendar package does not know yet
```

## Validation rules

- `history.daily_years` is from 1 to 20.
- `universe.watchlist` has no more entries than `watchlist_max`.
- `sources.primary` and `sources.fallback` are different and each has a section.
- All percent values are greater than 0.
- `quality.cross_check.sample` has no more entries than the fallback daily limit allows.
- Unknown keys are errors (`extra = "forbid"`).
- `config_version` for each run is the SHA-256 hash of the validated configuration.
