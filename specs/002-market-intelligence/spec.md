# Feature Specification: Market Intelligence

**Feature Branch**: `002-market-intelligence`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "A daily view of the whole US market. It classifies the market
regime (trend and volatility), measures breadth (advance-decline, percent of stocks above key
moving averages, new highs and new lows), ranks sector and industry rotation by relative
strength, and tracks macro data (rates, yield curve, inflation, Fed dates) and cross-asset
signals (dollar, bonds, gold, oil). It also tracks sentiment (VIX term structure, put/call
ratio). It makes a daily market brief before the market opens."

## Clarifications

### Session 2026-12-15

- Q: Which source must define the industry groups (FR-024)? → A: A configured list of
  industry ETFs. They use the spec 001 bars. No new data source. Industries with no ETF are not
  ranked.

### Session 2026-12-15 (spec advice)

- Q: Which inputs must set the P1 volatility state of the regime? → A: Realized volatility is
  the rule. The VIX percentile is an optional second input. When the VIX is missing, the regime
  uses realized volatility only and shows a notice (FR-009, FR-009a, FR-009b).
- Q: What must the risk posture use as its credit-stress input? → A: An ETF proxy: the ratio
  of a configured high-yield bond ETF to a configured Treasury ETF of similar duration, with its
  trend. Both ETFs are in the spec 001 universe (FR-032a, FR-033).
- Q: What must the system do at brief time when the daily analysis for the last session did
  not run or failed? → A: Start the analysis and wait up to a configured time (default 30
  minutes). If it still has no result, write the brief from the last snapshot, mark it "stale"
  and name the missing data date (FR-039a, FR-039b).
- Q: Must spec 002 include a simple automatic schedule that starts the daily analysis and the
  brief by the NYSE calendar? → A: Yes. The daily analysis starts after the spec 001 refresh
  ends. The brief starts at the brief time, on session days only. The SC-001 trial uses
  recorded data and a frozen clock (FR-052 to FR-054).
- The owner accepted all other findings of `reviews/spec-advice.md` as recommended. They
  changed: Terms (RS, quadrant, new high, advancing), US2, US3, US4, US5, US6, US7, FR-008,
  FR-007a, FR-013, FR-013a, FR-017, FR-019, FR-021a, FR-022, FR-025a, FR-027a, FR-028a, FR-029,
  FR-030 to FR-031b, FR-035a, FR-037a, FR-040, FR-046, FR-046a, the default limits table,
  SC-001, SC-002, SC-007, Out of Scope and Assumptions.
- The owner accepted all findings of `reviews/architecture-advice.md` (2026-12-15). They
  changed: Terms (configuration version, snapshot revision), US3, US8, FR-007, FR-007b,
  FR-010a, FR-015, FR-048, FR-048a, FR-049, FR-050, FR-055 to FR-060, SC-005 and the edge
  cases.

## Terms

- **Session**: one NYSE trading session, from the spec 001 calendar.
- **Data date**: the last complete session that an analysis uses.
- **Benchmark**: the configured symbol that stands for the whole market. The default is the
  S&P 500 ETF from the spec 001 universe.
- **Market regime**: the state of the market on a data date. It has two parts: the trend state
  (uptrend, sideways, downtrend) and the volatility state (low, normal, high).
- **Breadth**: measures of how many stocks take part in a market move.
- **Breadth universe**: the point-in-time members of an index on the data date (spec 001
  FR-014).
- **Advance-decline line**: the running total of (advancing stocks minus declining stocks) for
  each session.
- **Advancing / declining / unchanged**: a member whose split-adjusted close on the data date
  is higher than, lower than, or equal to its split-adjusted close of the previous session.
- **New high / new low**: a split-adjusted close above the highest close, or below the lowest
  close, of the previous 252 sessions. This rule uses closes on purpose, so it can differ from
  published counts that use the intraday high and low.
- **Relative strength (RS)**: the ratio of price relatives over one period:
  (1 + return of the symbol) / (1 + return of the benchmark). A value above 1 means that the
  symbol did better than the benchmark. The value stays meaningful when the benchmark return
  is negative or zero.
- **RS score**: the weighted mean of the RS values of a symbol over the configured look-back
  periods.
- **RS momentum**: the RS score on the data date minus the RS score of the configured number of
  sessions before (default 10).
- **Rotation quadrant**: one of four states of a sector or industry, from two axes. Strong
  means an RS score of 1 or more. Getting stronger means an RS momentum of 0 or more. Leading
  is strong and getting stronger. Weakening is strong and getting weaker. Lagging is weak and
  getting weaker. Improving is weak and getting stronger.
- **Macro series**: one economic time series, for example the 10-year Treasury yield or the
  consumer price index (CPI).
- **Release date**: the date on which the publisher made a macro value public.
- **Yield curve spread**: the difference between two Treasury yields, for example 10-year minus
  2-year.
- **Cross-asset signal**: the trend and the change of an asset outside US stocks: the US
  dollar, Treasury bonds, gold and crude oil.
- **Credit-stress ratio**: the close of a high-yield bond ETF divided by the close of a
  Treasury ETF of similar duration. A falling ratio means that credit stress goes up.
- **Risk posture**: a summary of the market as risk-on, neutral or risk-off. Each input gives
  one vote, and the result shows each vote.
- **VIX term structure**: the VIX indexes for different periods (9 days, 30 days, 3 months, 6
  months) on one date. Contango means that longer periods have higher values. Backwardation
  means the opposite.
- **Put/call ratio**: the volume of put options divided by the volume of call options on one
  session.
- **Percentile**: the percent of values in a look-back window that are lower than today's value.
- **Market brief**: the daily report that this feature writes before the session opens.
- **Market snapshot**: all results of this feature for one data date: regime, breadth,
  rotation, macro, cross-asset, sentiment and risk posture.
- **Configuration version**: an identifier of the configuration values that change results
  (benchmark, lists, rules, windows, weights, votes, macro series). Paths, source addresses,
  rate limits, brief output settings and the Fed calendar do not change it.
- **Snapshot revision**: a later version of the snapshot of one data date and one configuration
  version, made when its inputs changed (for example late bars).
- **Catch-up**: the daily analysis first makes each missing snapshot of the configuration
  version, in date order, up to the data date.

### Session 2026-12-15 (test review proposals)

- Q: Which rules must close the gaps that the test review found? → A: The owner accepted
  proposals Q1 to Q19 of decisions.md. They are applied in FR-003, FR-010a, FR-011, FR-017,
  FR-021, FR-021a, FR-023, FR-027, FR-033, FR-036, FR-038, FR-039a, FR-049a, FR-055, FR-059,
  SC-006, US5-AS4, US6, the edge cases, Key Entities and "Default limits".

### Session 2026-12-16 (owner request: local view)

- Q: How does the owner see and check the results of each story by hand, before the spec 012
  dashboard? → A: A thin, read-only local web view now (User Story 9, FR-061 to FR-067). It
  has one page for each finished story and a page for the spec 001 market data. It only reads.
  It runs no job. Spec 012 keeps alerts, schedules, job controls and the full dashboard.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Classify the market regime each day (Priority: P1)

After each session closes, the system classifies the market regime. It gives the trend state
and the volatility state of the benchmark, and the reasons for each state. The owner sees
the regime, the date it started and the change from the previous session.

**Why this priority**: The regime is the first answer of the daily research (ROADMAP section
4). It sets the risk budget and the active strategies in later specs (008, 009, 010).

**Independent Test**: Use recorded daily bars for the benchmark over known periods (a strong
uptrend, a sideways period, a crash with high volatility). Run the classification for each
period. Check the trend state, the volatility state and the listed reasons against expected
values.

**Acceptance Scenarios**:

1. **Given** a benchmark that closes above its rising 50-session and 200-session moving
   averages, **When** the classification runs, **Then** the trend state is "uptrend" and the
   reasons show each average, its value and its slope.
2. **Given** a benchmark with 20-session realized volatility above the configured high
   percentile, **When** the classification runs, **Then** the volatility state is "high" and
   the reasons show the volatility value and its percentile.
3. **Given** a regime that changed less than the configured number of confirmation sessions
   ago, **When** the classification runs, **Then** the system keeps the previous regime and
   shows the new state as "pending" with the count of sessions.
4. **Given** a benchmark bar that is stale or in quarantine on the data date, **When** the
   classification runs, **Then** the system does not classify a new regime, keeps the last
   regime, and marks the result "stale" with the last data date.
5. **Given** no 30-day VIX value for the data date, **When** the classification runs, **Then**
   the system classifies the volatility state from realized volatility only and adds the notice
   "VIX not available".
6. **Given** a benchmark that closes below its 200-session average, with the 50-session average
   below the 200-session average and a falling 200-session average, **When** the
   classification runs, **Then** the trend state is "downtrend".
7. **Given** a benchmark that meets neither the uptrend rule nor the downtrend rule, **When** the
   classification runs, **Then** the trend state is "sideways".
8. **Given** a realized volatility percentile below the low limit, or between the low and high
   limits (limits included), **When** the classification runs, **Then** the volatility state is
   "low" or "normal".

---

### User Story 2 - Measure market breadth (Priority: P1)

After each session closes, the system measures breadth over the point-in-time members of the
configured indexes. It gives advancing, declining and unchanged counts, the advance-decline
line, the percent of stocks above their 20-, 50- and 200-session moving averages, and the
counts of new highs and new lows.

**Why this priority**: Breadth shows if a market move is broad or narrow. A narrow move is a
warning that the regime alone does not show. The daily brief needs it.

**Independent Test**: Use a small recorded universe (for example 20 stocks) with known prices
and known membership changes. Run the breadth measures for several sessions. Compare each
count and percent with values that were calculated by hand.

**Acceptance Scenarios**:

1. **Given** the members of the S&P 500 on the data date, **When** the breadth measures run,
   **Then** the system counts each member once as advancing, declining or unchanged, and the
   three counts add up to the number of members with a clean bar on the data date and on the
   previous session.
2. **Given** a stock that joined the index after the data date, **When** the breadth measures
   run for that data date, **Then** the stock is not in the counts.
3. **Given** a stock with fewer than 200 sessions of history, **When** the system calculates
   the percent above the 200-session average, **Then** the stock is left out of that measure
   only, and the system shows how many stocks it left out.
4. **Given** members with no clean bar on the data date (gap, quarantine or stale), **When**
   the share of members with a clean bar is below the configured coverage limit, **Then** the
   system marks the breadth result "incomplete" and names the coverage.
5. **Given** a close above the highest close of the previous 252 sessions, **When** the
   breadth measures run, **Then** the stock counts as a new high.
6. **Given** a member with no clean bar on the previous session (for example a new listing or a
   quarantined bar), **When** the breadth measures run, **Then** the member is left out of the
   advancing, declining and unchanged counts, and the system shows the count left out.
7. **Given** a past data date on which some members have no bars from any source, **When** the
   breadth measures run, **Then** the result shows the coverage and the survivorship bias
   warning.

---

### User Story 3 - Read a daily market brief before the open (Priority: P1)

On each session day, before the market opens, the system writes a market brief. The brief
shows the regime, the breadth, the sector leaders and laggards, the macro view and the
events of the day, the cross-asset view, the sentiment, the risk posture and data-quality
notes. Each number in the brief shows its data date. The owner reads one short report, not
many tables.

**Why this priority**: The brief is the phase 2 milestone and part of the first usable product
(ROADMAP section 3). It is the main output of this spec. The P1 brief has the regime, breadth
and data-quality sections. The other sections show "not available" until their stories are
done. So this story can be tested with stories 1 and 2 only.

**Independent Test**: Use a frozen clock and recorded results for one data date. Run the
brief. Check that it is ready at the configured time before the open, that it has all
sections, that each number matches the market snapshot, and that it shows the disclaimer.
Remove the results of one section and check that the brief still appears and marks that
section "not available".

**Acceptance Scenarios**:

1. **Given** a session day, **When** the configured brief time arrives (default 90 minutes
   before the session open from the calendar), **Then** the system writes the brief for the
   data date of the previous session.
2. **Given** a day with no session (holiday or weekend), **When** the brief time arrives,
   **Then** the system writes no brief and records "market closed".
3. **Given** a section with no result (for example the sentiment data did not arrive), **When**
   the system writes the brief, **Then** the brief shows that section as "not available" with
   the reason, and it shows all other sections.
4. **Given** any brief, **When** the owner reads it, **Then** it shows the "not investment
   advice" disclaimer, the run ID, the configuration version and the data date.
5. **Given** a past session, **When** the owner asks for its brief, **Then** the system shows
   the brief as it was written on that day.
6. **Given** a brief that exists for the brief day, **When** the brief job runs again, **Then**
   the system keeps the first brief and its "late" flag. It adds a new version only when the
   snapshot changed.
7. **Given** no market snapshot for the last complete session at the brief time, and an analysis
   that does not end within the configured wait, **When** the wait ends, **Then** the system
   writes the brief from the last snapshot, marks it "stale" and names the missing data date.
8. **Given** a computer that was off at the after-close time and at the brief time, **When** the
   schedule starts again on the same day, **Then** it runs the missed analysis and then writes
   the brief marked "late".
9. **Given** a macro or VIX source that fails, **When** the after-close job runs, **Then** the
   analysis still runs, and the sections that need that source have a notice.

---

### User Story 4 - Rank sector and industry rotation (Priority: P2)

After each session closes, the system ranks the configured sectors and industries by relative
strength against the benchmark. It gives each one a rank, the change of rank from one week
ago and a rotation quadrant. The owner sees which groups lead and which groups lag.

**Why this priority**: The analysis goes from the regime to the sectors that lead, then to the
stocks in those sectors (ROADMAP section 4). The screener (spec 005) needs the sector ranks.
The regime and the breadth come first.

**Independent Test**: Use recorded bars for 4 sector symbols and the benchmark, with known
returns. Run the ranking. Check each RS value, rank, rank change and quadrant against values
calculated by hand.

**Acceptance Scenarios**:

1. **Given** the configured sector list and look-back periods (default 1, 3, 6 and 12 months),
   **When** the ranking runs, **Then** each sector gets an RS score that is the configured
   weighted mean of its RS values over the periods, and the system ranks the sectors by this
   score.
2. **Given** sectors with an RS score of 1 or more or below 1, and an RS momentum of 0 or more
   or below 0, **When** the ranking runs, **Then** each sector gets the quadrant of its two
   values: leading, weakening, lagging or improving (Terms).
3. **Given** a sector with less history than the longest look-back period, **When** the ranking
   runs, **Then** the system uses only the periods it can calculate and shows the periods that
   it left out.
4. **Given** any rank, **When** the owner looks at it, **Then** it shows the RS value for each
   period and the weight of each period.

---

### User Story 5 - Track macro data and Fed dates (Priority: P2)

The system keeps the macro series for rates, the yield curve and inflation. It keeps the
calendar of Fed meetings and of the main macro releases. For each series, it shows the latest
value, the change and the release date. It flags an inverted yield curve.

**Why this priority**: Rates and inflation drive the regime over months. Fed days and release
days move the market on the day. The regime and breadth give value without macro data.

**Independent Test**: Use recorded macro series with known release dates and one revision.
Ask for the values as of dates before and after each release. Check that no value appears
before its release date, and that the revision does not change the earlier answer.

**Acceptance Scenarios**:

1. **Given** the configured macro series, **When** the macro refresh runs, **Then** the system
   stores each new value with its observation period, its release date, its source and the time
   the system got it.
2. **Given** a CPI value for November released on a date in December, **When** a feature asks
   for CPI as of a date before that release, **Then** the answer does not include the November
   value.
3. **Given** a revised value, **When** the macro refresh gets it, **Then** the system keeps the
   first value and the revised value, and an "as of" request gives the value that was public at
   that time.
4. **Given** a 10-year yield lower than the 2-year yield for the configured confirmation
   sessions (default 5), **When** the macro view runs, **Then** the system flags the 10-year minus 2-year spread as "inverted" and shows
   the number of sessions since the inversion started.
5. **Given** the configured Fed meeting dates, **When** the owner asks for the macro calendar,
   **Then** the system shows the next Fed meeting and the next release of each configured
   series, in Eastern time, or "time not known" when no time is configured.
6. **Given** a macro release or a Fed meeting on the brief day or in the next 5 sessions,
   **When** the system writes the brief, **Then** the brief lists each event with its date and
   its time in Eastern time.
7. **Given** a past CPI value that was revised later, **When** the history build uses CPI for a
   session before the revision, **Then** it uses the first-release value, not today's value.
8. **Given** a macro series with no release history (vintages) for a past date, **When** the
   history build runs for that date, **Then** the snapshot has the notice "macro not point in
   time" and the macro inputs do not vote in the risk posture.

---

### User Story 6 - Follow cross-asset signals and the risk posture (Priority: P2)

The system follows the US dollar, Treasury bonds, gold and crude oil. For each asset it gives
the trend state and the change over the configured periods. It combines the configured votes (by
default the regime, the breadth, the credit-stress ratio and the VIX term structure) into one
risk posture: risk-on,
neutral or risk-off. The result shows each input and its vote.

**Why this priority**: The vision asks "Is the market risk-on or risk-off?" (ROADMAP section
1). The posture needs the regime and the breadth first.

**Independent Test**: Use recorded prices for the 4 assets and fixed regime and breadth
results. Run the posture. Check each vote and the result against the configured rules.

**Acceptance Scenarios**:

1. **Given** the configured cross-asset symbols, **When** the cross-asset view runs, **Then**
   each asset shows its trend state and its change over each configured period.
2. **Given** the configured posture rules, **When** the votes for risk-on reach the configured
   limit, **Then** the posture is "risk-on" and the result lists each input, its value and its
   vote.
3. **Given** an input that is not available, **When** the posture runs, **Then** the system
   leaves that vote out, names it, and gives the posture from the other votes only when the
   count of votes is at or above the configured minimum.
4. **Given** a vote total at or below the risk-off limit, or between the two limits, **When**
   the posture runs, **Then** the posture is "risk-off" or "neutral".
5. **Given** a breadth result marked "incomplete", **When** the posture runs, **Then** the
   breadth input does not vote, and the system names it.

---

### User Story 7 - Track sentiment (Priority: P3)

The system tracks the VIX term structure and the put/call ratio. It shows contango or
backwardation, the VIX level and its percentile, the put/call ratio and its moving average and
percentile. It flags extreme values.

**Why this priority**: Sentiment helps at turning points. It is useful, but it is less
important than the regime, breadth and rotation for a daily view. Free sentiment data is
limited (Assumptions). The owner can drop this story without an effect on the other stories.

**Independent Test**: Use recorded VIX index values and put/call ratios with known values.
Run the sentiment view. Check the term-structure state, the percentiles and the extreme flags.

**Acceptance Scenarios**:

1. **Given** a 30-day VIX higher than the 3-month VIX, **When** the sentiment view runs,
   **Then** the term structure is "backwardation" and the result shows the ratio of the two.
2. **Given** a put/call ratio above the configured high percentile of its look-back window,
   **When** the sentiment view runs, **Then** the system flags "extreme fear".
3. **Given** a put/call ratio below the configured low percentile, **When** the sentiment view
   runs, **Then** the system flags "extreme greed".
4. **Given** a sentiment series with less history than the configured minimum (default 126
   sessions), **When** the sentiment view runs, **Then** the system gives the value with no
   percentile and no flag, and adds the notice "short history".

---

### User Story 8 - Give regime history to other features (Priority: P2)

Other features ask for the market snapshot on any past session. The backtest lab (spec 009)
needs the regime on each past session to report results for each regime. The system builds
the snapshot history for the full price history of spec 001, with only the data that was
available on each date.

**Why this priority**: Specs 008, 009 and 010 depend on the regime history. Daily use (stories
1 to 3) does not need it first.

**Independent Test**: Build the history for a recorded period. Ask for the regime on several
past sessions. Check that each answer is the same as a daily run on that session would give
with the same inputs, and that no answer uses data after its data date.

**Acceptance Scenarios**:

1. **Given** the spec 001 history, **When** the owner starts the history build, **Then** the
   system stores one market snapshot for each session in the history after the warm-up period.
2. **Given** a past session whose inputs did not change after that session, **When** a feature
   asks for the regime on that session, **Then** the answer is the same as the daily run gives
   for that session with the same configuration version.
3. **Given** a data date before the first date of full index membership history, **When** a
   feature asks for breadth on that date, **Then** the answer has the survivorship bias warning
   of spec 001.
4. **Given** a change of the regime configuration, **When** the owner rebuilds the history,
   **Then** the system keeps the old history with its configuration version and stores the new
   history with the new version.
5. **Given** a past session with a bar that arrived late, a quarantine decision made later or a
   split that became known later, **When** the history build runs, **Then** the snapshot of that
   session has a notice with the count of each kind of late input.
6. **Given** a snapshot of a data date, **When** a feature asks for it, **Then** the answer
   states that the snapshot is usable from the next session open.
7. **Given** a member whose ticker changed, or a ticker that another company uses now, **When**
   the history build runs, **Then** breadth uses the prices of the company that was the member
   on each date.

---

### User Story 9 - See the results in a local view (Priority: P1)

The owner opens a local web view in a browser. The view shows the stored results of each
finished story on its own page, with tables and charts: the market data of spec 001, the
regime, breadth, rotation, macro and Fed dates, cross-asset signals and the risk posture,
sentiment, the brief, and the recent job runs. The owner uses the view to check each story by
hand. The view only reads. It does not run jobs and it does not change data.

**Why this priority**: The owner checks each story by hand when it is finished (owner request
2026-12-16). Each story phase adds its page, so the view grows with the feature.

**Independent Test**: Fill a test store with one snapshot. Start the view. Open each page for
the data date of the snapshot. Check that each number on the page is the stored value, and
that the page shows the data date, the run ID, the configuration version and the notices.

**Acceptance Scenarios**:

1. **Given** a stored snapshot, **When** the owner opens a story page for its data date,
   **Then** the page shows the stored values of that story, with the data date, the run ID, the
   configuration version, the snapshot revision and the notices.
2. **Given** no snapshot for the asked date, **When** the owner opens a story page, **Then** the
   page shows "no snapshot for <date>" and the latest date that has a snapshot, and it does not
   fail.
3. **Given** a running job that holds the store, **When** the owner opens a page, **Then** the
   page shows a "store busy, try again" message and does not wait for the job.
4. **Given** any page, **When** the owner reads it, **Then** it ends with "Not investment
   advice."
5. **Given** the view, **When** the owner uses it, **Then** no store changes and no job or
   source call starts.

---

### Edge Cases

- The brief day is an early-close day. The brief time still uses the session open from the
  calendar. The events list states the early close.
- The first session after a long holiday weekend. The brief uses the last complete session as
  its data date and states the number of days since that session.
- A macro release is late or a government shutdown stops it. The macro view shows the last
  value with its release date. The events list marks the release "delayed" when its scheduled
  date passed with no value.
- The daylight saving time change happens on the weekend before a session. The brief time
  in UTC follows the calendar.
- The benchmark has a split. The regime uses split-adjusted prices, so that the split is not a
  move.
- All stocks in the breadth universe are unchanged (for example, a stale vendor feed). The
  coverage and stale checks of spec 001 mark the data. The breadth result is "incomplete".
- A sector symbol starts trading inside the look-back window (for example a new sector ETF).
  Rotation uses only the periods it can calculate (story 4, scenario 3).
- An unplanned market closure happens on a day with a scheduled release. The release still
  shows in the events list. No brief is written for the closed day.
- The NYSE is open but the bond market is closed (for example Columbus Day or Veterans Day).
  The yields carry the last value with its date and a notice.
- A Fed meeting is added after a brief was written (an unscheduled meeting). The written brief
  does not change. The next brief lists the meeting.
- The VIX index for one period is missing on the data date. The term structure uses the
  periods that are available and names the missing one. When the 3-month VIX is missing, it
  compares the 30-day VIX with the 6-month VIX. When both are missing, the term structure is
  "not available" and its posture input is missing.
- The brief job runs late (after the session open). The system still writes the brief, marks
  it "late" and records the time.
- The owner runs the daily analysis two times for the same data date. The second run gives the
  same results and does not make a second snapshot.
- The spec 001 refresh ran before the vendor posted all bars. A later run with the new bars
  adds a snapshot revision. The brief already written does not change (FR-046a).
- The owner adds a Fed meeting to the calendar file. The configuration version does not change,
  so the history stays current.
- A manual history build holds the store at the brief time. The brief job waits by the wait
  rule and then writes a "stale" brief.

## Requirements *(mandatory)*

### Functional Requirements

Each requirement uses one EARS pattern and "shall". "The system" is the market intelligence
feature.

**Inputs and general rules**

- **FR-001** (ubiquitous): The system shall read daily bars, calendar sessions and
  point-in-time index members only through the spec 001 read interface.
- **FR-002** (ubiquitous): The system shall read the benchmark, the breadth indexes, the sector
  and industry lists, the cross-asset symbols, the macro series, the look-back periods, all
  limits and all weights from configuration, not from code.
- **FR-003** (ubiquitous): The system shall use, for each data date, only data that was
  available before the open of the next session (point in time; the snapshot's usable_from).
- **FR-004** (event-driven): When the daily analysis runs, the system shall record a run ID,
  the configuration version, the data date, the start time, the end time and the result.
- **FR-005** (ubiquitous): Each result shall show the inputs and the values that made it.
- **FR-006** (unwanted behavior): If an input carries the spec 001 "stale" flag or a
  quarantine notice, then the system shall mark each result that uses it with the same notice.
- **FR-007** (event-driven): When the daily analysis runs again for the same data date, the same
  configuration version and the same inputs, the system shall not change the stored results.
- **FR-007b** (event-driven): When the daily analysis runs again for the same data date and the
  same configuration version and its inputs changed (for example late bars or a later source
  value), the system shall add a snapshot revision and keep the earlier revisions.

**Market regime**

- **FR-007a** (ubiquitous): The system shall use split-adjusted closes for all price
  measures: regime, breadth, moving averages, new highs and lows, RS and cross-asset trends.
- **FR-008** (ubiquitous): The system shall classify the trend state of the benchmark as
  uptrend, sideways or downtrend from the configured rules on its close, its 50-session and
  200-session moving averages and the slope of the 200-session average (defaults in the table
  "Default limits").
- **FR-009** (ubiquitous): The system shall classify the volatility state of the benchmark as
  low, normal or high from the percentile of its realized volatility, with the limits from
  configuration.
- **FR-009a** (optional feature): Where the 30-day VIX value for the data date is available,
  the system shall also use its percentile as a second input, by the configured rule.
- **FR-009b** (unwanted behavior): If the 30-day VIX value for the data date is missing, then
  the system shall classify the volatility state from realized volatility only and add the
  notice "VIX not available".
- **FR-010** (state-driven): While a new trend state or volatility state has lasted fewer than
  the configured number of confirmation sessions, the system shall keep the previous state and
  show the new state as "pending".
- **FR-010a** (ubiquitous): The system shall get the confirmed regime of a data date by applying
  the confirmation rule to the benchmark series from the end of the warm-up period. The first
  raw state after the warm-up is confirmed at once, with no pending state and no regime change.
  A stale session shall not change the count of a pending state.
- **FR-011** (event-driven): When the regime changes, the system shall record the old regime,
  the new regime, the data date and the reasons. A trend change and a volatility change on the
  same session give one record.
- **FR-012** (unwanted behavior): If the benchmark bar for the data date is stale, missing or in
  quarantine, then the system shall keep the last regime and mark it "stale" with its data
  date.

**Breadth**

- **FR-013** (event-driven): When the daily analysis runs, the system shall calculate, for each
  configured breadth index, the counts of advancing, declining and unchanged members on the
  data date.
- **FR-013a** (unwanted behavior): If a member has no clean bar on the data date or on the
  previous session, then the system shall leave it out of the three counts and show the count
  left out.
- **FR-014** (ubiquitous): The system shall use the point-in-time members of each index on the
  data date.
- **FR-015** (ubiquitous): The system shall keep the advance-decline line of each breadth index
  for each session, as the sum of the daily net counts (advancing minus declining) from the
  first session after the warm-up period.
- **FR-016** (ubiquitous): The system shall calculate the percent of members above their 20-,
  50- and 200-session moving averages. A member with too little history for one average shall
  be left out of that measure only, and the system shall show the count left out.
- **FR-017** (ubiquitous): The system shall count new highs and new lows over the configured
  window (default 252 sessions). A member with fewer previous closes than the window shall be left out,
  and the system shall show the count left out.
- **FR-018** (unwanted behavior): If the share of members with a clean bar on the data date is
  below the configured coverage limit (default 95%), then the system shall mark the breadth
  result "incomplete" and show the coverage.
- **FR-019** (unwanted behavior): If a breadth date is before the first date of full membership
  history of its index, or if members of that date have no bars from any source, then the
  system shall add the spec 001 survivorship bias warning and show the coverage.

**Rotation**

- **FR-020** (event-driven): When the daily analysis runs, the system shall calculate the RS of
  each configured sector and industry against the benchmark over each configured look-back
  period.
- **FR-021** (ubiquitous): The system shall rank the sectors, and separately the industries, by
  their RS score. When two scores are equal, the lower ticker in alphabetical order gets the
  better rank.
- **FR-021a** (ubiquitous): The system shall calculate the RS momentum of each sector and
  industry from the stored RS score of the momentum period before, as it was (the latest
  revision known at the analysis time). With no stored score, the momentum and the quadrant
  are not given.
- **FR-022** (ubiquitous): The system shall give each sector and industry its rank change over
  the configured period (default 5 sessions) and its rotation quadrant by the rule in Terms. A
  value on a boundary (RS score 1, RS momentum 0) counts as strong or as getting stronger.
- **FR-023** (unwanted behavior): If a symbol has less history than a look-back period, then
  the system shall leave out that period for that symbol, use the weights of the other periods
  in proportion, and name the periods it left out. A symbol with fewer than 22 sessions has no
  RS score and no rank.
- **FR-024** (ubiquitous): The system shall use a configured list of industry ETFs as the
  industry groups. Each industry ETF shall be in the spec 001 universe.

**Macro data**

- **FR-025** (event-driven): When the macro refresh runs, the system shall store each new value
  of each configured macro series with its observation period, release date, source and the
  time the system got it.
- **FR-025a** (event-driven): When the owner starts the history build, the system shall load
  the past values of each macro series with each release (vintage): the first value and each
  revision, with its release date.
- **FR-026** (event-driven): When a publisher revises a past value, the system shall keep the
  first value and the revised value with the time of each.
- **FR-027** (event-driven): When a feature asks for a macro value as of a time, the system
  shall give the value that was public at that time. A value is public from its release date
  plus the configured release time of its series (Eastern time); a series with no release time
  is public from 00:00 ET of its release date.
- **FR-027a** (unwanted behavior): If a macro series has no vintages for a past date, then the
  system shall mark the snapshot of that date "macro not point in time" and shall leave the
  macro inputs out of the risk posture for that date.
- **FR-028** (ubiquitous): The system shall calculate the configured yield curve spreads
  (default 10-year minus 2-year and 10-year minus 3-month) for each session.
- **FR-028a** (unwanted behavior): If a session has no new Treasury yield (bond market closed,
  or the value did not arrive yet), then the system shall use the last value, show its date and
  add a notice.
- **FR-029** (state-driven): While a yield curve spread has been below zero for the configured
  number of sessions or more (default 5), the system shall flag it "inverted" and show the
  number of sessions since the inversion started. The flag ends after the same number of
  sessions at zero or above.
- **FR-030** (ubiquitous): The system shall read the Fed meeting dates from a configured
  calendar file that the owner keeps up to date.
- **FR-030a** (ubiquitous): The system shall get the scheduled release dates of the configured
  macro series from the publisher's release calendar. The release time comes from the
  configuration of each series. If no time is configured, the system shall show "time not
  known".
- **FR-031** (unwanted behavior): If the scheduled release date of a series passed and no new
  value arrived, then the system shall mark the release "delayed".
- **FR-031a** (event-driven): When the owner adds a Fed meeting to the calendar file after a
  brief was written, the system shall not change that brief. The next brief shall list the
  meeting.
- **FR-031b** (ubiquitous): Each macro event in the brief shall show its source.

**Cross-asset and risk posture**

- **FR-032** (event-driven): When the daily analysis runs, the system shall give the trend state
  and the change over each configured period for the configured dollar, bond, gold and oil
  symbols.
- **FR-032a** (event-driven): When the daily analysis runs, the system shall give the
  credit-stress ratio of the configured high-yield bond ETF and Treasury ETF, with its trend
  state and its change over each configured period.
- **FR-033** (event-driven): When the daily analysis runs, the system shall give a risk posture
  (risk-on, neutral or risk-off) from the configured votes. By default these are the regime,
  the breadth, the credit-stress ratio and the VIX term structure. The configuration can add
  dollar, bond, gold and oil votes.
- **FR-034** (ubiquitous): The risk posture shall show each input, its value and its vote.
- **FR-035** (unwanted behavior): If fewer inputs than the configured minimum are available,
  then the system shall give the posture "not available" and name the missing inputs.
- **FR-035a** (unwanted behavior): If a breadth result is "incomplete", then the breadth input
  shall not vote.
- **FR-035b** (ubiquitous): The regime and the risk posture shall be information for the owner
  only in this spec. They shall not set risk limits and shall not create order intents.

**Sentiment**

- **FR-036** (event-driven): When the daily analysis runs, the system shall give the VIX term
  structure (contango or backwardation), the ratio of the 30-day VIX to the 3-month VIX, and the
  VIX percentile over the configured window. An equal 30-day and 3-month VIX is contango. When
  the 3-month VIX is missing, the system shall use the 6-month VIX; when both are missing, the
  term structure is "not available".
- **FR-037** (event-driven): When the daily analysis runs, the system shall give the equity
  put/call ratio, its configured moving average and its percentile over the configured window.
- **FR-037a** (unwanted behavior): If a sentiment series has less history than the configured
  minimum (default 126 sessions), then the system shall give the value with no percentile and
  no flag, and add the notice "short history".
- **FR-037b** (unwanted behavior): If sentiment data is missing for a past date, then the
  history build shall leave the sentiment results of that date empty and continue.
- **FR-038** (unwanted behavior): If a sentiment value (the VIX or the put/call ratio) is above the configured high percentile
  or below the configured low percentile, then the system shall flag it "extreme fear" or
  "extreme greed".

**Market brief**

- **FR-039** (event-driven): When the configured brief time arrives on a session day, the system
  shall write the market brief for the last complete session.
- **FR-039a** (unwanted behavior): If no market snapshot exists for the last complete session
  at the brief time, then the system shall start the daily analysis as its own step, with its
  own time-out, and wait for its snapshot up to the configured time after the brief time
  (default 30 minutes). The wait is not part of the brief step time-out. When the analysis
  ends after the wait, the next brief run gives a new brief version (FR-046a).
- **FR-039b** (unwanted behavior): If the snapshot still does not exist after the wait, then the
  system shall write the brief from the last snapshot, mark the brief "stale" and name the
  missing data date.
- **FR-040** (ubiquitous): The brief shall have these sections: regime, breadth, sector and
  industry rotation, macro and events, cross-asset and risk posture, sentiment, and data
  quality. The brief shall have 800 words or fewer, and each section shall have 10 lines or
  fewer.
- **FR-041** (ubiquitous): The brief shall show the "not investment advice" disclaimer, the run
  ID, the configuration version and the data date.
- **FR-042** (unwanted behavior): If a section has no result, then the brief shall show that
  section as "not available" with the reason.
- **FR-043** (ubiquitous): The brief shall list the Fed meetings, the scheduled macro releases
  and the early closes in the brief day and the next 5 sessions, with the time in Eastern time.
- **FR-044** (event-driven): When a day has no session, the system shall write no brief and
  record "market closed".
- **FR-045** (unwanted behavior): If the system writes the brief after the session open, then
  the system shall mark the brief "late" and record the time.
- **FR-046** (ubiquitous): The system shall keep each brief as it was written. The owner can
  read the brief of any past session.
- **FR-046a** (event-driven): When the brief job runs again for a brief day that has a brief,
  the system shall keep the first brief and its flags. It shall add a new version only when the
  market snapshot changed.
- **FR-047** (ubiquitous): The brief shall contain no AI-written text in this spec. All text
  comes from the results and fixed templates.

**Interface for other features**

- **FR-048** (ubiquitous): The system shall give other features one way to get, for one data
  date or a range of data dates: the market snapshot, the regime, the regime changes, the
  breadth, the rotation ranks, the cross-asset signals, the sentiment, the risk posture, the
  macro values, the macro events and the list of configuration versions.
- **FR-048a** (ubiquitous): Each answer shall state that the snapshot of a data date is usable
  from the next session open, and the time at which the snapshot was made.
- **FR-049** (event-driven): When the owner starts the history build, the system shall build the
  market snapshot for each session of the spec 001 history after the warm-up period, with the
  same rules as the daily run. It shall use, for each member on each date, the prices of the
  company that was the member on that date.
- **FR-049a** (event-driven): When the history build finds, for a session, an input that
  arrived or changed after the open of the next session (a late bar, a later quarantine
  decision or a split that became known later), it shall add a notice with the count of each
  kind.
- **FR-050** (event-driven): When the owner rebuilds the history with a new configuration
  version, the system shall keep the old history with its configuration version.
- **FR-050a** (event-driven): When the daily analysis runs with a configuration version that
  has no snapshots, the system shall first build the history for that version (catch-up).
- **FR-051** (ubiquitous): The system shall keep each external source (macro data, Fed calendar,
  VIX values, put/call ratio) behind its own replaceable interface, so that tests can use
  recorded data.

**Schedule**

- **FR-052** (event-driven): When the spec 001 daily refresh ends, the system shall start the
  daily analysis automatically.
- **FR-053** (event-driven): When the brief time arrives on a session day, the system shall start
  the brief job automatically.
- **FR-054** (ubiquitous): The schedule shall get the session days and the open times from the
  spec 001 calendar.
- **FR-055** (event-driven): When the schedule starts or checks the clock (default each 60
  seconds), it shall run each job that is due or that it missed since the last completed job, in order:
  the after-close job first, then the brief job.
- **FR-056** (unwanted behavior): If the spec 001 refresh fails or is locked, then the schedule
  shall still run the daily analysis, and the results shall carry the spec 001 stale notices.
- **FR-057** (unwanted behavior): If a macro, VIX or put/call source fails, then the system shall
  record the failure, add a notice to the sections that need the source, and continue the
  analysis.
- **FR-058** (unwanted behavior): If a job step does not end within its configured time-out,
  then the system shall stop the step, record the time-out and continue with the next step.
- **FR-059** (unwanted behavior): If another job holds the store at the brief time, then the
  brief job shall use the wait rule (FR-039a) and the busy retries, and then write a "stale"
  brief. A long manual job (the history build) shall write in batches and release the store
  between batches, with a hold of 5 seconds or less each.
- **FR-060** (ubiquitous): Each job shall open the stores only for the time of one step, so that
  the spec 001 refresh, the analysis and other readers do not block each other.

**Local view (User Story 9)**

- **FR-061** (event-driven): When the owner starts the view, the system shall serve a local
  read-only web view of the stored results.
- **FR-062** (ubiquitous): The view shall read results only through the spec 002 read API and
  the spec 001 read API. It shall not write to a store, run a job or call an external source.
- **FR-063** (ubiquitous): The view shall have one page for each finished story (regime,
  breadth, rotation, macro and Fed dates, cross-asset signals and posture, sentiment, brief),
  a page for the spec 001 market data of a chosen symbol, and a page for the recent job runs.
- **FR-064** (ubiquitous): Each page shall show the source of the result that it shows (for a
  snapshot page: the data date, the run ID, the configuration version and the snapshot
  revision; the other pages: contracts/view.md rule 2), only the notices of that result, and it
  shall end with "Not investment advice." (decisions Q21, Q26)
- **FR-065** (unwanted behavior): If no snapshot exists for the asked date, then the page shall
  show "no snapshot for <date>" and the latest date that has a snapshot, or "no snapshot yet"
  when the current configuration version has no snapshot (decisions Q22).
- **FR-066** (unwanted behavior): If a job holds a store when a page reads it, then the page
  shall show a "store busy, try again" message within 2 seconds, with no busy retries, and
  shall not wait for the job (decisions Q23, Q24).
- **FR-067** (ubiquitous): The view shall accept connections only from the local computer
  (address 127.0.0.1) unless the configuration names another address.

**Default limits**

The configuration can change each value. Test cases use these defaults.

| Item | Default |
|------|---------|
| Uptrend | close above the 200-session average, 50-session average above the 200-session average, and the 200-session average higher than 20 sessions before |
| Downtrend | close below the 200-session average, 50-session average below the 200-session average, and the 200-session average lower than 20 sessions before |
| Sideways | all other cases |
| Realized volatility | 20 sessions, annualized |
| Volatility percentile window | 756 sessions, for realized volatility and for the VIX in the regime rule; with fewer values, the percentile uses the values it has and adds the notice "short history" |
| Warm-up period | 252 sessions (the longest average, RS and high-low window) |
| Volatility state | low below the 25th percentile; high above the 75th percentile; normal from the 25th to the 75th, limits included |
| VIX rule (FR-009a) | the volatility state is the higher of the realized-volatility state and the VIX state (same percentile limits) |
| Confirmation sessions (FR-010) | 3 |
| Breadth coverage limit | 95% |
| New high and new low window | 252 sessions |
| RS look-back periods and weights | 21 sessions 40%, 63 sessions 20%, 126 sessions 20%, 252 sessions 20% |
| RS momentum period | 10 sessions |
| Rank change period | 5 sessions |
| Cross-asset trend rule | the same rules as the benchmark trend state |
| Cross-asset change periods | 21 and 63 sessions |
| Posture votes | trend state (uptrend +1, downtrend -1), volatility state (low +1, high -1), percent of breadth members above the 200-session average (above 60% +1, below 40% -1), credit-stress ratio trend (uptrend +1, downtrend -1), VIX term structure (contango +1, backwardation -1); other values 0 |
| Posture limits | risk-on at a total of +2 or more; risk-off at -2 or less; neutral between |
| Posture minimum inputs | 3 |
| Sentiment percentile window | 252 sessions |
| Put/call moving average | 10 sessions |
| Extreme sentiment | above the 90th percentile "extreme fear"; below the 10th percentile "extreme greed" |
| Sentiment minimum history | 126 sessions |
| Inversion confirmation | 5 sessions |
| Brief time | 90 minutes before the session open |
| Brief wait for the analysis | 30 minutes |
| Schedule clock check | 60 seconds |
| Step time-out | 10 minutes for a source refresh; 30 minutes for the spec 001 refresh; 60 minutes for the analysis, because a catch-up can be long |

### Key Entities

- **Market Snapshot**: all results for one data date, one configuration version and one
  revision. It has the run ID, the data date, the revision, the input fingerprint, the time it
  was made, the regime, the breadth results, the rotation ranks, the cross-asset results, the
  sentiment results, the risk posture and the notices.
- **Regime**: the trend state, the volatility state, the start date (the confirmation date), the pending trend state
  and the pending volatility state, each with its session count, and the reasons.
- **Regime Change**: the old regime, the new regime, the data date and the reasons.
- **Breadth Result**: one index on one data date. It has the counts, the advance-decline line
  value, the percent above each average, the new highs and lows, the coverage and the notices.
- **Rotation Rank**: one sector or industry on one data date. It has the RS value for each
  period, the weights, the score, the rank, the rank change and the quadrant.
- **Macro Observation**: one value of one macro series. It has the observation period, the
  value, the release date, the source, the retrieval time and the revision number.
- **Macro Event**: a Fed meeting or a scheduled macro release. It has the type, the date, the
  time in UTC and the status (scheduled, released, delayed).
- **Cross-Asset Signal**: one asset on one data date, with the trend state and the change over
  each period.
- **Sentiment Reading**: the VIX values for each period, the term-structure state, the put/call
  ratio, the averages, the percentiles and the flags.
- **Risk Posture**: the result, the inputs, the value and the vote of each input.
- **Market Brief**: the written report for one brief day. It has the data date, the run ID, the
  configuration version, the write time, the version number, the "late" and "stale" flags
  and the content.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a trial of 20 consecutive sessions with recorded data and a frozen clock, the
  automatic schedule writes the brief at or before the brief time on 100% of the session days,
  and no brief exists for a day with no session.
- **SC-002**: 100% of the briefs in the trial have 800 words or fewer, and each section has 10
  lines or fewer.
- **SC-003**: 100% of the numbers in the brief match the stored market snapshot, and each
  number shows its data date.
- **SC-004**: For a test set of past sessions, the breadth counts and percents match values
  calculated by hand with 0 differences.
- **SC-005**: For each tested past session whose inputs did not change after the session, the
  regime and the breadth that the history build gives are the same as the daily run gives
  (100%). Each session with a later input has the notice of FR-049a (100%).
- **SC-006**: A look-ahead test finds 0 cases where a result uses a price or a macro value that
  was not available before the open of the session after its data date.
- **SC-007**: With the confirmation rule on, fewer than 10% of the regime changes in the
  10-year history reverse within 5 sessions. The owner can change this limit.
- **SC-008**: The daily analysis for the full universe is complete within 10 minutes after the
  spec 001 daily refresh ends.
- **SC-009**: When one section has no data, the brief still appears on 100% of the tested days
  and names the missing section.
- **SC-010**: For each finished story, 100% of the numbers that its page shows for a tested
  data date match the values of the read API for that date, after the rounding of the brief
  (decisions Q25).

## Assumptions

- **Breadth indexes**: The default breadth indexes are the S&P 500 and the Nasdaq 100, because
  spec 001 has their full 10-year membership history. The Russell 1000 can be added in
  configuration. Its dates before the first snapshot show the survivorship bias warning.
- **Sectors**: The default sector list is the 11 sector ETFs of the spec 001 universe.
- **Industries**: The default industry list is about 20 to 30 industry ETFs. The owner adds
  any of them that are not yet in the spec 001 ETF list to that list.
- **Cross-asset symbols**: Bonds and gold use ETFs of the spec 001 universe. Oil and the dollar
  use macro series by default (spot WTI crude and the broad trade-weighted dollar index),
  because futures-based oil and dollar ETFs lose value from the futures roll. The configuration
  can name an ETF in place of a series.
- **Macro and sentiment sources (D1)**: Free public sources only. A paid source is not part of
  this spec. Candidate sources, to confirm in the plan:
  - Macro series and their vintages: the public FRED and ALFRED archives.
  - Macro release dates: the FRED release calendar. It has no release times, so the
    configuration gives the time of each series.
  - Fed meeting dates: the Federal Reserve web page. The owner copies them into the calendar
    file (FR-030). Unscheduled meetings are added by hand.
  - VIX indexes (9-day, 30-day, 3-month, 6-month): the Cboe daily history files.
  - Equity put/call ratio: free history files end in about 2019. After that, only a daily web
    page exists, and it can change. Story 7 can be dropped if no stable source exists.
- **Breadth coverage**: Free sources have little data for delisted stocks. The plan phase
  measures the real coverage of past years. Past dates with low coverage show the warning
  (FR-019) and do not vote in the posture (FR-035a).
- **Regime method**: The regime uses fixed, explainable rules with configured limits.
- **Brief format**: The brief is a document file that the owner opens, and a command shows it.
- **Schedule**: This spec has a simple automatic schedule for two jobs (FR-052 to FR-054). The
  full job scheduler of spec 012 can replace it.
- The owner is the only user. The system runs on the owner's local computer (D5 default).

## Out of Scope

- Orders and risk limits. The regime and the risk posture are information only until specs 008
  and 010 use them (FR-035b).
- A statistical or machine-learning regime model. Spec 008 can add one.
- AI text in the brief. The AI research analyst (spec 007) can add AI comments later.
- Alerts (Slack, email, Telegram), job controls in a web page, the full dashboard and the full
  job scheduler (spec 012). The read-only local view of User Story 9 is in scope.
- Intraday breadth and intraday regime. All measures use daily bars.
- Paid data sources (D1).
- Industries with no industry ETF.
