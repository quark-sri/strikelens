# Recorded test data

Tests read these files. They never call a real service. All values are made up but have the
real file shape.

| File | Scenario | Use |
|------|----------|-----|
| `fred_cpiaucsl_observations.json` | TC-060, TC-152 | FRED observations of CPIAUCSL: two vintages of 2026-11-01 (320.1, 320.3), 2026-10-01 (319.8) and one "." value (2026-12-01). |
| `fred_cpiaucsl_vintages.json` | TC-152, TC-061, TC-063 | CPIAUCSL vintages: 319.8 released 2026-11-12, 320.1 released 2026-12-10, 320.3 released 2027-01-14. No "." value. |
| `fred_cpiaucsl_release_dates.json` | TC-060, TC-152 | CPI release dates, with future dates (2027-01-14, 2027-02-11). |
| `fred_http_500.json` | TC-152 | Body of an HTTP 500 answer. The test sets the status code 500. |
| `VIX3M_History.csv` | TC-055, TC-152 | 3 good rows and 1 row with a bad close (12/12/2026). |
| `VIX_History.csv`, `VIX9D_History.csv`, `VIX6M_History.csv` | TC-055 (same adapter) | 3 good rows each. |
| `putcall_good.csv` | TC-056 (3 good rows), TC-152 | Put/call file with 3 rows. |
| `putcall_bad_row.csv` | TC-056 (2 good rows and a bad row 3) | The third data row has a bad value (file line 4). |
| `fed_calendar.yaml` | TC-069 and the calendar loader | The 2026 FOMC meetings, all scheduled. |

The Cboe time-out of TC-152 has no file. The test makes the time-out with respx.
