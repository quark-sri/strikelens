# Contract: Market Brief

**Covers**: FR-039 to FR-047, SC-002, SC-003 · **Module**: `strikelens.marketintel.brief`

The brief is Markdown. It is built only from one stored snapshot and the macro events. It has
no AI text (FR-047). Each number shows its data date: the header gives the snapshot data date,
and a value with an earlier date (for example a macro series) shows its own date.

## Layout

```markdown
# Market brief — <brief day, Eastern>          [LATE] [STALE]
Data date: <data date> · Run: <run_id> · Config: <config_version>

## Regime
## Breadth
## Sector and industry rotation
## Macro and events
## Cross-asset and risk posture
## Sentiment
## Data quality

Not investment advice.
```

## Section rules

| Section | Content | P1 |
|---------|---------|----|
| Regime | trend and volatility state, start date, pending state, change from the previous session, main reasons | yes |
| Breadth | for each breadth index: A/D counts, A-D line change, % above 20/50/200, new highs and lows, coverage | yes |
| Rotation | top 3 and bottom 3 sectors and industries with rank, rank change and quadrant | no |
| Macro and events | yields and spreads with inversion flag, latest inflation values with release date; Fed meetings, releases and early closes in the brief day and next 5 sessions, Eastern time or "time not known", "delayed" mark | no |
| Cross-asset and posture | trend and change of each asset, credit-stress ratio, posture with each vote | no |
| Sentiment | term structure, VIX percentile, put/call and flags | no |
| Data quality | stale, incomplete and not-available sections; notices; survivorship warning | yes |

A section with no result shows one line: `Not available: <reason>` (FR-042).

## Limits

- 800 words or fewer in the whole brief. 10 lines or fewer in each section (FR-040). A section
  heading is not one of the 10 lines.
- Rounding: percents 1 decimal; RS scores and ratios 2 decimals; yields 2 decimals with `%`;
  index values and prices 2 decimals; counts as integers. Mode: round half up
  (`ROUND_HALF_UP`) after the conversion `Decimal(repr(x))` of a float.
- The renderer cuts a list (for example events) to stay inside the line limit and adds
  `(+N more)`.

## Flags and versions

- `[LATE]` when written after the session open (FR-045).
- `[STALE]` and the line `Missing data date: <date>` when written from an earlier snapshot
  (FR-039b).
- Version rule: data-model.md "brief" (FR-046a).
