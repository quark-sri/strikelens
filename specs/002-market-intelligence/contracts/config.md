# Contract: Configuration (`config/marketintel.yaml`, `config/fed_calendar.yaml`)

**Covers**: FR-002, FR-024, FR-030, constitution III

The model is `strikelens.config.marketintel`. The loader checks both files at start-up. On a
bad value it stops with exit code 3 and the message `<file>: <field>: <reason>`. The defaults
below are the spec table "Default limits".

**Configuration version**: the hash of the result fields only: `benchmark`, `breadth_indexes`,
`sectors`, `industries`, `cross_asset`, `regime`, `breadth`, `rotation`, `cross_asset_periods`,
`posture`, `sentiment` and `macro` (`series` IDs and `spreads`, `inversion_confirm_sessions`;
not `release_time`). These do not change it: `store`, `brief`, `schedule`, `sources`,
`macro.series[].release_time` and the Fed calendar file (it is data, research R10). When the
version has no snapshots, the analysis first builds its history (FR-050a).

## `marketintel.yaml`

```yaml
version: 1
store: {path: data/marketintel.duckdb}
view: {host: 127.0.0.1, port: 8502}       # local view (FR-067); does not change the version
benchmark: SPY
breadth_indexes: [SP500, NDX]          # R1000 allowed; shows the survivorship warning
sectors: [XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV, XLY]
industries: [SMH, XBI, KRE, XHB, XOP, ITB, IYT]   # suggested additions: IGV, SKYY, KBE, KIE, XRT, XME, JETS, TAN, PBJ, IHI, XPH, XAR, ITA, PAVE, COPX, GDX, OIH, XTN, FDN, IBB
cross_asset:
  dollar: {series: DTWEXBGS}
  bonds: {etf: TLT}
  gold: {etf: GLD}
  oil: {series: DCOILWTICO}
  credit_stress: {numerator: HYG, denominator: IEF}
regime:
  sma_short: 50
  sma_long: 200
  slope_sessions: 20
  rv_sessions: 20
  vol_percentile_window: 756
  vol_low_pct: 25
  vol_high_pct: 75
  use_vix: true
  confirm_sessions: 3
breadth: {sma: [20, 50, 200], high_low_window: 252, coverage_min_pct: 95}
rotation:
  periods: {21: 0.40, 63: 0.20, 126: 0.20, 252: 0.20}   # weights sum to 1.0
  momentum_sessions: 10
  rank_change_sessions: 5
cross_asset_periods: [21, 63]
posture:
  breadth_index: SP500
  breadth_on_pct: 60
  breadth_off_pct: 40
  risk_on_total: 2
  risk_off_total: -2
  min_inputs: 3
sentiment: {percentile_window: 252, pc_ma: 10, fear_pct: 90, greed_pct: 10, min_history: 126}
macro:
  series:
    - {id: DGS3MO, release_time: null}
    - {id: DGS2, release_time: null}
    - {id: DGS10, release_time: null}
    - {id: DFF, release_time: null}
    - {id: CPIAUCSL, release_time: "08:30"}
    - {id: CPILFESL, release_time: "08:30"}
    - {id: PCEPILFE, release_time: "08:30"}
    - {id: DCOILWTICO, release_time: null}
    - {id: DTWEXBGS, release_time: null}
    - {id: VIXCLS, release_time: null}
  spreads: [[DGS10, DGS2], [DGS10, DGS3MO]]
  inversion_confirm_sessions: 5
brief:
  minutes_before_open: 90
  wait_minutes: 30
  events_sessions: 5
  max_words: 800
  max_section_lines: 10
  output_dir: reports/briefs
schedule:
  check_seconds: 60
  timeout_minutes: {marketdata_refresh: 30, sources_refresh: 10, analysis: 60, brief: 5}
  busy_retry_seconds: [1, 2, 4, 8]
sources:
  fred: {base_url: "https://api.stlouisfed.org/fred", requests_per_minute: 100}
  cboe_vix: {base_url: "https://cdn.cboe.com/api/global/us_indices/daily_prices"}
```

## Validation rules

| Field | Rule |
|-------|------|
| `benchmark`, `sectors`, `industries`, `cross_asset.*.etf`, `credit_stress.*` | Each ticker is in the spec 001 universe. |
| `rotation.periods` | Weights > 0 and sum to 1.0 (± 1e-9). |
| `regime.vol_low_pct < vol_high_pct`; `sentiment.greed_pct < fear_pct` | |
| `posture.risk_off_total < 0 < posture.risk_on_total`; `min_inputs` 1 to 5 | |
| `macro.series[].release_time` | `HH:MM` Eastern time or null. |
| `cross_asset.*` | Exactly one of `etf` or `series`; a `series` must be in `macro.series`. |
| All windows and session counts | Integer ≥ 1. |

## `fed_calendar.yaml`

The file is `fed_calendar.yaml` in the folder of `marketintel.yaml` (default `config/`).

```yaml
meetings:
  - {start: 2027-01-26, end: 2027-01-27, statement_time: "14:00", scheduled: true}
```

`end` ≥ `start`. A date in the past is allowed. The owner adds an unscheduled meeting with
`scheduled: false` (FR-031a).

## Environment

`FRED_API_KEY` (required for `sources refresh --macro` and `history build`). Not in any file in
git.
