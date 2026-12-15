# Feature Specification: Market Data Platform

**Feature Branch**: `001-market-data-platform`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "A market data foundation for US stocks and ETFs. It keeps 10 years
of daily price history (and intraday bars for watchlist stocks) for the Russell 1000, the S&P 500,
the Nasdaq 100 and the main sector and asset ETFs. It applies splits and dividends. It uses the
official NYSE trading calendar, including holidays, early closes and daylight saving time. It keeps
point-in-time index membership to reduce survivorship bias. A daily refresh adds only new data.
Each data point records its source and retrieval time. Quality checks find gaps, stale prices and
bad values, and put bad data in quarantine with a reason. The owner can see the data status for
any symbol."

## Terms

- **Universe**: the set of symbols that the platform tracks.
- **Bar**: one price record for one symbol and one period. A bar has open, high, low, close and
  volume values.
- **Daily bar**: a bar for one full trading session.
- **Intraday bar**: a bar for a period shorter than one session, for example 5 minutes or 1 hour.
- **Corporate action**: an event that changes the price history of a stock, for example a split
  or a dividend.
- **Adjusted price**: a past price that is changed so that it is comparable with prices after a
  corporate action.
- **Raw price**: the price as it was traded on that day, with no adjustment.
- **Point-in-time membership**: the list of index members on a given past date, not today's list.
- **Survivorship bias**: an error that comes from data that contains only companies that still
  exist today.
- **Quarantine**: a holding area for data that failed a quality check. Other features do not use
  data in quarantine.
- **Provenance**: the source of a data point and the time the system got it.
- **Backfill**: the first load of the full price history.
- **Refresh**: a later load that adds only data that the system does not have yet.

## Clarifications

### Session 2026-12-15

- Q: Which data source must the platform use for the 10 years of daily bars? → A: Free
  sources only. One free broker data feed is the primary source. One free source is the
  fallback and the cross-check. Data for delisted stocks can be limited.
- Q: Free sources do not give the full history of Russell 1000 members. How must the platform
  get past index membership for each index? → A: Full 10-year history for the S&P 500 and the
  Nasdaq 100 from public change lists. The Russell 1000 starts from today's snapshot, and the
  system keeps a snapshot at each membership refresh. Russell 1000 dates before the first
  snapshot show the survivorship bias warning.
- Q: When another feature asks for daily prices and does not say which kind it wants, which
  prices must the platform give? → A: No default. Each request must name the kind (raw,
  split-adjusted, or adjusted for splits and dividends). The system rejects a request with no
  kind.
- Q: What must the platform do when a stock moves by a large amount in one day and no corporate
  action explains the move? → A: Mark each daily move larger than 25% (configurable). Compare it
  with the fallback source. Accept the bar with a note when the fallback agrees. Put the bar in
  quarantine when the fallback disagrees or has no data.
- Q: When today's refresh fails or is not complete, and another feature asks for prices, what
  must the platform do? → A: Give the last clean data. Each answer states the last complete
  session date and a "stale" flag when that date is earlier than the last session the market
  closed.

### Session 2026-12-15 (test review decisions)

Round 2 decisions Q32 to Q38 (proposals applied, owner may change them in decisions.md) changed
FR-008a, FR-009a, FR-019a, FR-020a, FR-021d and FR-028a.

The owner accepted all proposals in [decisions.md](./decisions.md) (Q1 to Q31). The
requirements now use EARS. The decisions changed FR-004, FR-005a, FR-006a, FR-009a, FR-010a,
FR-013b to FR-013f, FR-014, FR-015, FR-016a, FR-016b, FR-017, FR-017a, FR-019, FR-019a,
FR-020a, FR-021d, FR-023, FR-024, FR-025 to FR-025d, FR-027 to FR-029, FR-031, FR-032a,
FR-032b, FR-033 and two edge cases.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Load and keep clean daily history (Priority: P1)

The owner starts the platform for the first time. The platform loads 10 years of daily bars for
each symbol in the universe. It applies splits and dividends. It records the source and the
retrieval time for each bar. After the backfill, the owner has a clean daily history that other
features (market analysis, technical analysis, backtests) can use.

**Why this priority**: All other specs (002 to 012) need daily price history. Without it, no
analysis is possible. This story alone gives the phase 1 milestone.

**Independent Test**: Run a backfill against recorded vendor data for a small test universe.
Check that each symbol has a bar for each trading session in the period, that splits and
dividends give correct adjusted prices, and that each bar has a source and a retrieval time.

**Acceptance Scenarios**:

1. **Given** an empty data store and a universe of symbols, **When** the owner starts a backfill,
   **Then** the system stores daily bars for each symbol for the last 10 years, or from the
   listing date when the symbol is newer.
2. **Given** a stock that had a 4-for-1 split, **When** the owner asks for adjusted prices,
   **Then** all bars before the split date show prices divided by 4 and volume multiplied by 4.
3. **Given** a stock that paid a cash dividend, **When** the owner asks for adjusted prices,
   **Then** bars before the ex-dividend date are adjusted by the dividend factor, and the raw
   prices stay available without change.
4. **Given** any stored bar, **When** the owner looks at it, **Then** it shows its source and the
   time the system got it, in UTC.
5. **Given** a backfill that stops before it is complete, **When** the owner starts it again,
   **Then** the system continues from where it stopped and does not make duplicate bars.
6. **Given** a request for daily bars that does not name the price adjustment, **When** a
   feature sends it, **Then** the system rejects it and names the three allowed adjustments.

---

### User Story 2 - Use the official NYSE trading calendar (Priority: P1)

The platform knows which days are trading days and the open and close time of each session. It
knows the holidays, the early closes and the daylight saving time changes. All other features ask
the calendar. No feature assumes that each day is 09:30 to 16:00 Eastern time.

**Why this priority**: Gap checks, refresh schedules and backtests are wrong without a correct
calendar. The constitution requires it.

**Independent Test**: Ask the calendar for known dates (holidays, early closes, days of daylight
saving time change, special closures) and compare the answers with the published NYSE calendar.

**Acceptance Scenarios**:

1. **Given** a date that is an NYSE holiday, **When** a feature asks if the market is open,
   **Then** the calendar answers "closed".
2. **Given** the day after US Thanksgiving, **When** a feature asks for the session close,
   **Then** the calendar answers 13:00 Eastern time.
3. **Given** a session on the day after the change to daylight saving time, **When** a feature
   asks for the session open in UTC, **Then** the answer is 13:30 UTC, not 14:30 UTC.
4. **Given** an unplanned closure in the past (for example a national day of mourning), **When**
   a feature asks if the market was open, **Then** the calendar answers "closed".
5. **Given** two dates, **When** a feature asks for the trading sessions between them, **Then**
   the calendar gives the list of sessions with their open and close times.

---

### User Story 3 - Find bad data and put it in quarantine (Priority: P1)

After each backfill or refresh, the platform checks the data. It finds missing sessions, stale
prices, bad values and large moves that have no corporate action. It puts bad data in quarantine
with a reason. Other features use only data that passed the checks.

**Why this priority**: Bad data gives answers that look certain but are wrong. The constitution
requires quarantine. This story is necessary for the phase 1 milestone ("clean" history).

**Independent Test**: Load recorded data that contains known defects (a missing session, a
repeated price, a negative price, a high below the low, a 60% one-day drop with no split that
the fallback source does not show). Check
that the system finds each defect, puts it in quarantine with the correct reason, and does not
give it to other features.

**Acceptance Scenarios**:

1. **Given** a symbol with no bar for a session in which it traded, **When** the quality checks
   run, **Then** the system records a gap for that symbol and that session.
2. **Given** a bar where the high is lower than the low, or a price is zero or negative, **When**
   the quality checks run, **Then** the system puts the bar in quarantine with the reason
   "invalid OHLC values" or "non-positive price".
3. **Given** a symbol whose close did not change and whose volume was zero for 5 or more
   sessions in sequence, **When** the quality checks run, **Then** the system marks the data as
   stale.
4. **Given** a one-day price change larger than the configured limit (default 25%), no corporate
   action on that day, and a fallback source that disagrees or has no bar, **When** the quality
   checks run, **Then** the system puts the bar in quarantine with the reason "unexplained large
   move".
5. **Given** the same large move, and a fallback source that shows the same move within the
   configured tolerance, **When** the quality checks run, **Then** the system accepts the bar and
   records the note "large move confirmed by fallback source".
6. **Given** a bar in quarantine, **When** another feature asks for price history, **Then** the
   system does not give that bar, and it tells the feature that a bar is missing because of
   quarantine.
7. **Given** a bar in quarantine, **When** the owner reviews it and accepts it or replaces it
   with corrected data, **Then** the system records the decision, who made it and when.

---

### User Story 4 - Daily refresh adds only new data (Priority: P2)

After each trading session closes, the platform adds the new bars and the new corporate actions.
It does not load the full history again. When a new split or dividend arrives, the adjusted
prices change to match. A refresh that runs two times gives the same result as one run.

**Why this priority**: The data must stay current each day. But a one-time backfill (story 1)
already gives value for research.

**Independent Test**: Start from a stored history that ends on day N. Run a refresh with recorded
data for day N+1. Check that only day N+1 is added. Run the refresh again and check that nothing
changes.

**Acceptance Scenarios**:

1. **Given** a history that ends on the last session, **When** a refresh runs after the next
   session closes, **Then** the system adds only the bars for the new session.
2. **Given** a refresh that already ran for a session, **When** it runs again, **Then** the
   stored data does not change and the system reports "no new data".
3. **Given** a new split announced for a symbol, **When** the refresh records it, **Then** the
   adjusted history for that symbol changes, and the raw history stays the same.
4. **Given** a day that is not a trading day, **When** the refresh runs, **Then** it reports
   "market closed" and adds no bars.
5. **Given** a vendor that corrects a past bar, **When** the refresh gets the corrected value,
   **Then** the system keeps the old value and the new value, and records the time of the
   change.

---

### User Story 5 - Point-in-time index membership (Priority: P2)

The platform keeps the history of index members for the S&P 500, the Nasdaq 100 and the Russell
1000. For any past date, a feature can ask "which stocks were in this index on that date?". The
platform also keeps price history for stocks that left the index or that stopped trading.

**Why this priority**: Backtests (spec 009) and screens over the past need this to reduce
survivorship bias. Daily analysis of today's market (specs 002 and 003) does not need it first.

**Independent Test**: Load a recorded membership history with known additions and removals. Ask
for the members on dates before and after each change. Check the answers.

**Acceptance Scenarios**:

1. **Given** a stock that joined the S&P 500 on a known date, **When** a feature asks for the
   members on the day before that date, **Then** the answer does not include the stock.
2. **Given** a stock that was removed from an index and then delisted, **When** a feature asks
   for its price history, **Then** the system gives the history up to the last trading day when
   a source has it, or it reports "history not available" with a survivorship bias warning.
3. **Given** a data set for which the full membership history is not available, **When** a
   feature uses it, **Then** the system shows a survivorship bias warning.
4. **Given** a company that changed its ticker symbol, **When** a feature asks for its history
   by the new symbol, **Then** the system gives one continuous history across the change.

---

### User Story 6 - See the data status for a symbol (Priority: P2)

The owner asks for the status of any symbol. The platform shows the date range of the stored
history, the last refresh time, the source, the open gaps, the items in quarantine with their
reasons, the corporate actions and the index memberships. The owner can also see a summary of the
whole universe.

**Why this priority**: The owner must trust the data. This view shows problems early. It needs
the data from stories 1 and 3 first.

**Independent Test**: Load recorded data with known gaps and quarantine items for one symbol.
Ask for its status. Check that all facts are shown and correct.

**Acceptance Scenarios**:

1. **Given** a symbol in the universe, **When** the owner asks for its status, **Then** the
   system shows the first and last bar dates, the last refresh time in Eastern time, the source,
   the gap count, the quarantine count with reasons, the corporate actions and the index
   memberships.
2. **Given** a symbol that is not in the universe, **When** the owner asks for its status,
   **Then** the system says that the symbol is not tracked.
3. **Given** the full universe, **When** the owner asks for a summary, **Then** the system shows
   the number of symbols that are current, stale, with gaps and with quarantine items.

---

### User Story 7 - Intraday bars for watchlist stocks (Priority: P3)

For a small list of watchlist symbols, the platform keeps intraday bars (5-minute and 1-hour).
These bars use the same calendar, provenance and quality checks as daily bars.

**Why this priority**: Intraday data helps short-term technical analysis (spec 003). But the
roadmap uses daily data first. Intraday data is only for the watchlist.

**Independent Test**: Add 2 symbols to the watchlist. Load recorded intraday data for an early
close day and a normal day. Check that the bars stop at the early close and that the quality
checks run.

**Acceptance Scenarios**:

1. **Given** a symbol on the watchlist, **When** the refresh runs, **Then** the system stores
   5-minute and 1-hour bars for the regular session.
2. **Given** an early close day, **When** the system stores intraday bars, **Then** no bar starts
   after the early close time.
3. **Given** a symbol removed from the watchlist, **When** the next refresh runs, **Then** the
   system stops adding intraday bars for it and keeps the stored bars.

---

### Edge Cases

- A symbol has an IPO inside the 10-year window. The history starts on the listing date. The
  system does not record gaps before that date.
- A stock has a trading halt for one or more sessions. The system records the gap with the
  reason "halted" when the vendor gives this fact. It does not put the halt in quarantine.
- A reverse split (for example 1-for-10) arrives. Adjusted past prices go up and volume goes down.
- A special dividend is larger than 10% of the price. The adjustment uses the dividend factor. The
  large-move check does not flag the ex-dividend day.
- A spin-off changes the price of the parent stock. The system records the corporate action. When
  the vendor gives no adjustment factor, the system flags the day for review.
- Two vendors give different prices for the same bar. The system uses the configured primary
  source and records the difference.
- The primary vendor is not available or reaches its rate limit. The refresh uses the fallback
  source (FR-021b). When both sources fail, the refresh records the failure and tries again
  later. It does not write partial or empty bars. Requests get the last clean data with the
  "stale" flag (FR-032b).
- A refresh runs before the session closes. The system does not store a bar for a session that
  is not complete.
- The first early close after a daylight saving time change. The calendar gives the correct
  close time in UTC. (The clock changes on a Sunday, so no session falls on the change day.)
- A symbol changes its ticker, or two companies merge. The history follows the company, not the
  ticker text. After a merger, the surviving ticker shows only its own history.
- An ETF is in the universe but has no index membership. Membership checks do not apply to it.
- A vendor sends a bar with a time stamp that has no time zone. The system rejects the bar and
  records the reason.

## Requirements *(mandatory)*

### Functional Requirements

Each requirement uses one EARS pattern and "shall". "The system" is the market data platform.

**Universe**

- **FR-001** (ubiquitous): The system shall track a configured universe. The default universe is
  the members of the Russell 1000, the S&P 500 and the Nasdaq 100, and a configured list of sector
  and asset ETFs.
- **FR-002** (ubiquitous): The system shall read the universe definition, the ETF list and the
  watchlist from configuration, not from code.
- **FR-003** (ubiquitous): The system shall identify each security by a stable identifier that
  does not change when the ticker changes.

**Price history**

- **FR-004** (ubiquitous): The system shall store 10 years of daily bars for each symbol in the
  universe. The history starts at the first session on or after the window start, or at the
  listing date when it is later.
- **FR-005** (ubiquitous): The system shall keep raw prices. It shall give adjusted prices for
  splits only, or for splits and dividends. There is no default adjustment (FR-032a).
- **FR-005a** (event-driven): When the system adjusts a price, it shall round the result to 6
  decimal places, with half values rounded to the even digit.
- **FR-006** (ubiquitous): The system shall store prices as exact decimal values. It shall not use
  floating point values for stored prices.
- **FR-006a** (unwanted behavior): If a vendor price has more than 4 decimal places, then the
  system shall put the bar in quarantine with the reason "price has more than 4 decimals".
- **FR-007** (ubiquitous): The system shall store corporate actions (splits, reverse splits, cash
  dividends, special dividends, spin-offs, ticker changes, delistings and mergers) with their
  effective dates.
- **FR-008** (ubiquitous): The system shall keep the price history of symbols that were delisted
  or that left the universe, when a source gives it.
- **FR-008a** (unwanted behavior): If no source gives the history of a delisted symbol, then the
  system shall record the symbol as "history not available", and each member read and each bar
  read that includes the symbol shall say that its history is not available. The survivorship
  bias warning follows FR-015.
- **FR-009** (optional feature): Where a symbol is on the watchlist, the system shall store its
  5-minute bars for the regular session only.
- **FR-009a** (optional feature): Where a symbol is on the watchlist, the system shall build its
  1-hour bars from its 5-minute bars, with each hour counted from the session open. If a 5-minute
  bar of an hour is missing or in quarantine, then the system shall not build that 1-hour bar.

**Calendar**

- **FR-010** (ubiquitous): The system shall give the trading sessions of the NYSE, with the open
  and close time of each session. This includes holidays, early closes, unplanned closures and
  daylight saving time.
- **FR-010a** (ubiquitous): The system shall treat a session as closed from its close time,
  inclusive.
- **FR-011** (ubiquitous): Each feature shall get session times from the calendar. No feature
  shall use a fixed session time.
- **FR-012** (ubiquitous): The system shall store all time stamps in UTC with a time zone. It shall
  show time stamps to the owner in US Eastern time.

**Point-in-time membership**

- **FR-013** (ubiquitous): The system shall keep the history of index membership (additions and
  removals with dates) for the S&P 500, the Nasdaq 100 and the Russell 1000.
- **FR-013a** (ubiquitous): For the S&P 500 and the Nasdaq 100, the system shall build 10 years of
  membership history from public lists of index changes.
- **FR-013b** (event-driven): When the system refreshes Russell 1000 membership, it shall save a
  new dated snapshot, so that the history grows from the first snapshot.
- **FR-013c** (ubiquitous): The system shall record, for each index, the first date of full
  membership history.
- **FR-013d** (unwanted behavior): If a change list is not consistent with the current members,
  then the system shall stop the build, name the date and the ticker, and store nothing.
- **FR-013e** (event-driven): When a change list gives a date that is not a session, the system
  shall apply the change on the next session.
- **FR-013f** (unwanted behavior): If a snapshot has a ticker that the system does not know, then
  the system shall leave that ticker out and record a warning.
- **FR-014** (event-driven): When a feature asks which symbols were members of an index on a date,
  the system shall give the members on that date. A date that is not a session gives the members
  of the last session before it.
- **FR-015** (event-driven): When a feature asks for index members or a universe for a date before
  the first date of full membership history of an index (FR-013c), the system shall give a
  survivorship bias warning that names the index. For the Russell 1000, this includes all dates
  before the first snapshot.

**Refresh**

- **FR-016** (event-driven): When a backfill stops, the system shall let it continue from its last
  checkpoint without duplicate data.
- **FR-016a** (unwanted behavior): If a backfill resume finds no stopped backfill, then the system
  shall report "nothing to resume" and change nothing. If the configuration changed since the
  checkpoint, then the system shall stop the resume and report the change.
- **FR-016b** (unwanted behavior): If another ingest job is running, then the system shall not
  start a second one.
- **FR-017** (event-driven): When a refresh runs, the system shall add only the sessions and
  corporate actions that it does not have yet, including sessions that an earlier refresh missed.
- **FR-017a** (event-driven): When a refresh runs on a day with no session and no session is
  missing, the system shall report "market closed", add nothing, and make no vendor request.
- **FR-018** (event-driven): When a refresh runs again for the same session, the system shall not
  change the stored data.
- **FR-019** (state-driven): While a session or an intraday bar is not complete, the system shall
  not store a bar for it.
- **FR-019a** (ubiquitous): The system shall fetch a session only at or after its close plus the
  configured vendor delay.
- **FR-020** (event-driven): When a vendor corrects a past value, the system shall keep the old
  value and the new value, and shall record the time of the change.
- **FR-020a** (event-driven): When a refresh runs, the system shall fetch again a configured number
  of recent sessions, to find vendor corrections. The count goes back from the last stored session.
- **FR-021** (ubiquitous): The system shall obey the rate limits and terms of use of each data
  vendor.
- **FR-021a** (ubiquitous): The system shall use free data sources only in this spec. One
  configured source is the primary source. One configured source is the fallback source.
- **FR-021b** (unwanted behavior): If the primary source fails or has no bar for a session, then
  the system shall use the fallback source and shall record which source gave the bar.
- **FR-021c** (event-driven): When a refresh ends, the system shall compare the close of the
  primary source with the fallback source for a configured sample of symbols.
- **FR-021d** (unwanted behavior): If the difference is larger than the configured tolerance, then
  the system shall record the difference for review. The difference is a percentage of the
  primary close. A difference equal to the tolerance is inside it.

**Provenance**

- **FR-022** (ubiquitous): The system shall record, for each stored bar, corporate action and
  membership record, its source and the time the system got it.
- **FR-023** (event-driven): When a backfill, refresh or check runs, the system shall record a run
  ID, the configuration version, the data date, the start time, the end time, the result, and the
  counts of added, changed and quarantined records.

**Quality checks and quarantine**

- **FR-024** (event-driven): When a backfill or refresh ends, the system shall run the quality
  checks on daily and intraday bars.
- **FR-025** (ubiquitous): The quality checks shall find at least: missing sessions (gaps), stale
  prices, non-positive prices, invalid OHLC values (a high below the open, close or low; a low
  above the open or close), negative volume, bars on days the market was closed, time stamps
  without a time zone, and large one-day moves that no corporate action explains.
- **FR-025a** (event-driven): When a one-day move is larger than the configured limit (default 25%)
  and no corporate action explains it, the system shall compare the bar with the fallback source.
  The move is measured from the previous close adjusted for the actions of that day. After a gap
  or a quarantined bar, the base is the last readable close.
- **FR-025b** (event-driven): When the fallback source shows the same move (its close and its
  previous close) within the configured tolerance, the system shall accept the bar with the note
  "large move confirmed by fallback source". A difference equal to the tolerance is inside it.
- **FR-025c** (unwanted behavior): If the fallback source shows a different move or has no bar,
  then the system shall put the bar in quarantine with the reason "unexplained large move".
- **FR-025d** (unwanted behavior): If the primary source has a split and the fallback source has
  no record of it, then the system shall record a warning for review.
- **FR-026** (ubiquitous): The system shall read the limits of the checks (for example the size of
  a large move and the number of sessions for a stale price) from configuration.
- **FR-027** (unwanted behavior): If data fails a check, then the system shall keep it in
  quarantine, with the name of the check, the reason, the values and the time.
- **FR-028** (ubiquitous): The system shall not give quarantined data to other features.
- **FR-028a** (event-driven): When a request includes a quarantined record (a bar or a corporate
  action), the system shall tell the caller which records are left out.
- **FR-029** (event-driven): When the owner accepts or replaces a quarantined record, the system
  shall record the decision, the person, the time and a note. A replacement passes the same
  checks as vendor data.

**Data status**

- **FR-030** (event-driven): When the owner asks for the status of a symbol, the system shall show
  the first and last bar date, the last refresh time, the source, gaps, quarantine items with
  reasons, corporate actions and index memberships.
- **FR-031** (event-driven): When the owner asks for a summary of the universe, the system shall
  show the counts of current and stale symbols (by FR-032b), the counts of symbols with gaps,
  with quarantine items and with stale prices, and the result of the last run.

**Interface for other features**

- **FR-032** (ubiquitous): The system shall give other features one way to get daily bars,
  intraday bars, corporate actions, calendar sessions and point-in-time members.
- **FR-032a** (unwanted behavior): If a request for bars does not name the price adjustment (raw,
  split-adjusted, or adjusted for splits and dividends), then the system shall reject it with an
  error that states the three allowed values. The answer shall state the adjustment that it uses.
- **FR-032b** (unwanted behavior): If a symbol's last readable session is earlier than the last
  session that the market closed, and the request covers that session, then the system shall
  still answer with the last clean data and shall add a "stale" flag that names the symbol. Each
  answer states the last complete session date. A delisted symbol is not stale.
- **FR-032c** (ubiquitous): The system shall let another feature open a read-only reader for one
  block of work and close it at the end of the block, so that a writer can open the store after
  the block (added for spec 002, research R15 there).
- **FR-033** (ubiquitous): The system shall not return, for a request "as of" a past time,
  information that was not available at that time. A corporate action counts only when it was
  known and its ex-date session had opened at that time.
- **FR-034** (ubiquitous): The system shall keep each data vendor behind its own replaceable
  interface, so that the vendor can change and tests can use recorded data.

### Key Entities

- **Security**: a stock or ETF. It has a stable ID, the current ticker, the past tickers with
  dates, the type (stock or ETF), the exchange, the listing date and the delisting date.
- **Daily Bar**: one session of one security. It has the session date, open, high, low, close,
  volume, source, retrieval time and quality status.
- **Intraday Bar**: one period of one security. It has the start time (UTC), the period length,
  open, high, low, close, volume, source, retrieval time and quality status.
- **Corporate Action**: an event for a security. It has the type, the effective date, the ratio
  or amount, the source and the retrieval time.
- **Trading Session**: one NYSE session. It has the date, the open time, the close time and an
  early-close flag.
- **Index Membership**: a period in which a security was a member of an index. It has the index,
  the security, the start date, the end date, the source and the retrieval time.
- **Quarantine Item**: a record that failed a check. It has the record, the check name, the
  reason, the values, the time, the review decision, the reviewer and the review time.
- **Data Gap**: a missing session for a security. It has the security, the session date and the
  known reason (for example "halted") when there is one.
- **Ingestion Run**: one backfill or refresh. It has a run ID, the type, the configuration
  version, the start and end times, the result and the counts.
- **Universe**: a named set of securities from configuration, with a watchlist.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After the backfill, 99.5% or more of the expected symbol-sessions in the 10-year
  window have a clean daily bar. Each remaining symbol-session is a recorded gap or quarantine
  item with a reason.
- **SC-002**: The calendar gives the correct answer for 100% of the NYSE holidays, early closes
  and daylight saving time changes in the 10-year window and the current year.
- **SC-003**: Adjusted prices match a reference source within 0.01% for 100% of a test sample of
  50 symbols with splits or dividends.
- **SC-004**: The daily refresh for the full universe (about 1,100 symbols) is complete within 30
  minutes after the data is available from the vendor.
- **SC-005**: A refresh that runs a second time for the same session changes 0 records.
- **SC-006**: 100% of the known defects in a test data set are found and put in quarantine with
  the correct reason. Other features get 0 quarantined records.
- **SC-007**: The owner gets the status of any symbol in less than 2 seconds.
- **SC-008**: 100% of stored records show a source and a retrieval time.
- **SC-008a**: After a failed refresh, 100% of answers for the affected symbols carry the
  "stale" flag and the last complete session date. 0 answers are blocked.
- **SC-009**: For a test sample of index changes, the point-in-time member list is correct on
  100% of the dates before and after each change.

## Assumptions

- **D1 (data source)**: Closed on 2026-12-15. The platform uses free data sources only (see
  Clarifications and FR-021a). A paid source is not part of this spec. A later spec change can add
  one through the vendor interface (FR-034).
- **D2 (universe size)**: The universe is the Russell 1000, the S&P 500, the Nasdaq 100 and about
  50 sector and asset ETFs (about 1,100 symbols). The Russell 3000 comes later.
- **D3 (intraday data)**: Daily data comes first. Intraday bars are only for a watchlist of up to
  50 symbols. Intraday history depth is what the free source gives (usually 30 to 60 days).
- Point-in-time membership is complete for 10 years for the S&P 500 and the Nasdaq 100 only.
  Russell 1000 history starts at the first snapshot (FR-013b). Before that date, the system shows
  the survivorship bias warning (FR-015).
- Extended-hours (pre-market and after-hours) bars are out of scope for this spec.
- Options data is out of scope. Spec 006 covers it.
- Fundamental data and filings are out of scope. Spec 004 covers them.
- Macro data and cross-asset data that are not ETFs are out of scope. Spec 002 covers them.
- The owner is the only user. The owner uses a command line or a simple report for status in this
  spec. The web dashboard comes in spec 012.
- Scheduling of the refresh after the close uses the calendar. The full job scheduler comes in
  spec 012. In this spec, the owner or a simple schedule starts the refresh.
- The platform runs on the owner's local computer (D5 default).
