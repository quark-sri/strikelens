# Source: spec FR-016, FR-016a, FR-016b, FR-017 to FR-021d, FR-023, FR-024, SC-004, SC-005,
# US4, EC-6, EC-7, EC-8; contracts/cli.md, contracts/config.md; research R1, R8.

@refresh
Feature: Daily refresh
  The refresh adds only new sessions and corporate actions, keeps corrections,
  uses the fallback when the primary fails, and never writes partial data.

  @TC-090 @unit @FR-017 @FR-020a @US4-AS1
  Scenario: The refresh plans the new sessions and the recheck sessions
    # Fails when the plan fetches the full history, only today, or counts the recheck from today.
    Given the last stored session is "2026-03-06"
    And "refresh.recheck_sessions" is 5
    And the clock is frozen at "2026-03-10T22:00:00Z"
    When I plan the refresh
    Then the new sessions are "2026-03-09, 2026-03-10"
    And the recheck sessions are "2026-03-02, 2026-03-03, 2026-03-04, 2026-03-05, 2026-03-06"

  @TC-091 @unit @FR-019 @FR-019a @FR-017 @FR-017a @US4-AS4 @EC-8
  Scenario Outline: The refresh plan around the close, on early-close days and on closed days
    # Fails when an open session is fetched, a fixed 16:00 ET close is used, or a missed Friday is never fetched.
    Given "min_delay_minutes" is 15
    And "refresh.recheck_sessions" is 0
    And the last stored session is "<last>"
    And the clock is frozen at "<now>"
    When I plan the refresh
    Then the plan is <plan>

    Examples:
      | last       | now                  | plan                                 |
      | 2026-03-09 | 2026-03-10T19:00:00Z | nothing, result "no_new_data"        |
      | 2026-03-09 | 2026-03-10T20:14:00Z | nothing, result "no_new_data"        |
      | 2026-03-09 | 2026-03-10T20:15:00Z | fetch "2026-03-10"                   |
      | 2026-03-09 | 2026-03-10T20:16:00Z | fetch "2026-03-10"                   |
      | 2025-11-26 | 2025-11-28T18:14:00Z | nothing, result "no_new_data"        |
      | 2025-11-26 | 2025-11-28T18:16:00Z | fetch "2025-11-28"                   |
      | 2026-03-13 | 2026-03-14T15:00:00Z | nothing, result "market_closed"      |
      | 2026-03-12 | 2026-03-14T15:00:00Z | fetch "2026-03-13"                   |

  @TC-092 @integration @FR-018 @SC-005 @US4-AS2
  Scenario: A second refresh changes no data
    # Fails when a re-write changes retrieved_at or makes revisions for equal values.
    Given the store has bars up to "2026-03-09"
    And recorded data for "2026-03-10"
    And the clock is frozen at "2026-03-10T22:00:00Z"
    When I run the refresh
    And I copy all rows
    And I run the refresh again
    Then the first run added one bar for each symbol
    And the second run wrote one run record with result "no_new_data" and all counts 0
    And all other tables equal the copy, including retrieved_at

  @TC-093 @api @US4-AS4 @FR-017a
  Scenario: A closed day adds no bars
    # Fails when the refresh writes bars on a weekend or reports an error.
    Given the store has bars up to "2026-03-13"
    And the clock is frozen at "2026-03-14T15:00:00Z"
    When I run "strikelens data refresh"
    Then the output has "market closed"
    And the exit code is 0
    And the run result is "market_closed" with added 0
    And no vendor request was made

  @TC-095 @integration @FR-020 @FR-020a @US4-AS5
  Scenario: A vendor correction keeps the old and the new value
    # Fails when the old value is overwritten with no record.
    Given "refresh.recheck_sessions" is 5
    And AAA "2026-03-06" has close 50.0000 retrieved at "2026-03-06T22:00:00Z"
    And AAA "2026-02-27" has close 48.0000, 6 sessions back from the last stored session
    And at "2026-03-10T22:00:00Z" the source gives close 50.1000 for "2026-03-06" and close 48.5000 for "2026-02-27"
    When I run the refresh
    Then the bar of "2026-03-06" has close 50.1000
    And one bar revision has old close 50.0000, new close 50.1000 and changed_at "2026-03-10T22:00:00Z"
    And the bar of "2026-02-27" has close 48.0000 and no revision
    And the run counts changed 1

  @TC-096 @integration @FR-017 @US4-AS3
  Scenario: A new split changes adjusted history only
    # Fails when raw history is rewritten, or the action is stored two times.
    Given the clock is frozen at "2026-03-10T22:00:00Z"
    And BBB "2026-03-06" has raw close 80.0000
    And the refresh gets a new split 1/2 with ex-date "2026-03-10"
    When I run the refresh two times
    Then the "raw" close of "2026-03-06" is 80.0000
    And the "splits" close of "2026-03-06" is 40.000000
    And the split is stored once

  @TC-097 @integration @FR-021b @FR-024 @EC-7
  Scenario: When both sources fail, no bar data is written
    # Fails when empty or half-written bars are stored.
    Given the store has bars up to "2026-03-09"
    And both sources fail for all requests
    When I run the refresh
    Then no new rows are in the bar, action, revision and quality item tables
    And one new run record has result "failed" and an error text

  @TC-098 @integration @FR-021c @FR-021d @EC-6
  Scenario: The cross-check stores a warning for a large difference
    # Fails when the fallback value replaces the primary value, or the cross-check is not wired.
    Given the cross-check sample is "AAA" with tolerance 0.5
    And the primary close is 200.0000 and the fallback close is 201.2000
    When I run the refresh
    Then there is one warning for AAA with both values
    And the stored AAA close is still 200.0000

  @TC-157 @unit @FR-021c @FR-021d @EC-6
  Scenario Outline: Cross-check tolerance rule
    # Fails when the limit is off by one, only up differences count, or the wrong base is used.
    Given the tolerance is 0.5 and the primary close is 200.0000
    When the fallback close is <fallback>
    Then the result is <result>

    Examples:
      | fallback | result                   |
      | 201.2000 | a warning with both values |
      | 198.8000 | a warning with both values |
      | 200.8000 | no finding               |
      | 201.0000 | no finding               |
      | 199.0000 | no finding (0.5% of the primary close) |

  @TC-158 @unit @FR-018 @FR-020
  Scenario Outline: Revision rule for a value that comes again
    # Fails when equal values make a revision, or a volume-only change is lost.
    Given a stored bar O 50.0000, H 51.0000, L 49.0000, C 50.0000, V 1000
    When the new values are <new>
    Then the write is <write>

    Examples:
      | new                                  | write                         |
      | the same                             | none                          |
      | C 50.0001                            | a revision with old and new   |
      | V 1001 only                          | a revision with old and new   |
      | the same, from another source        | none                          |

  @TC-159 @unit @FR-023
  Scenario Outline: The run result comes from the counts
    # Fails when a run with quarantine or gaps reports "succeeded".
    Given a run with <planned>, added <added>, quarantined <quarantined>, gaps <gaps> and <error>
    When I compute the result
    Then the result is "<result>"

    Examples:
      | planned                | added | quarantined | gaps | error    | result        |
      | no session, closed day | 0     | 0           | 0    | no error | market_closed |
      | no session, open day   | 0     | 0           | 0    | no error | no_new_data   |
      | 1 session              | 10    | 0           | 0    | no error | succeeded     |
      | 1 session              | 9     | 1           | 0    | no error | partial       |
      | 1 session              | 9     | 0           | 1    | no error | partial       |
      | 1 session              | 0     | 0           | 0    | an error | failed        |

  @TC-163 @integration @FR-024
  Scenario: A refresh runs the quality checks by itself
    # Fails when checks run after a backfill but not after a refresh.
    Given the store has bars up to "2026-03-09"
    And recorded data for "2026-03-10" has one bar with close 0.0000
    When I run the refresh with no separate check command
    Then there is one open "non_positive_price" item
    And a read does not return the bar
    And the run result is "partial"

  @TC-165 @api @FR-016b
  Scenario: A second ingest job stops on the lock
    # Fails when two ingest jobs write at the same time.
    Given another ingest job holds the lock of the store
    When I run "strikelens data refresh"
    Then the exit code is 4
    And the message names the lock
    And no table has new rows

  @TC-166 @api @FR-023 @EC-7
  Scenario Outline: Refresh exit codes for partial and failed runs
    # Fails when the CLI exits 0 when the run is not clean.
    Given <situation>
    When I run "strikelens data refresh"
    Then the exit code is <code>

    Examples:
      | situation                                 | code |
      | recorded data with one bad bar            | 1    |
      | both sources fail for all requests        | 2    |

  @TC-167 @api @FR-016a
  Scenario Outline: Resume with nothing to resume, or after a configuration change
    # Fails when a resume with no checkpoint starts a full backfill, or resumes with other settings.
    Given <store>
    When I run "strikelens data backfill --resume"
    Then the output has "<message>"
    And the exit code is <code>
    And no data is written

    Examples:
      | store                                                              | message             | code |
      | a store with a finished backfill                                   | nothing to resume   | 0    |
      | a stopped backfill and a new "history.daily_years" value           | configuration changed | 3  |

  @TC-181 @integration @FR-021b
  Scenario: The fallback fills a gap during a refresh and closes the gap item
    # Fails when a filled gap stays open, or the fallback is never asked.
    Given AAA has an open gap item for "2026-03-06"
    And the primary has no bar for that date and the recorded fallback response has it
    And "refresh.recheck_sessions" is 5
    When I run the refresh
    Then the bar of "2026-03-06" is stored with source "tiingo"
    And the gap item has status "closed"

  @TC-183 @integration @FR-021b @EC-7
  Scenario: Both sources fail for one symbol only
    # Fails when one failed symbol fails the whole run, or the missing bar is not recorded.
    Given AAA and BBB have bars up to "2026-03-09"
    And recorded data for "2026-03-10" exists for AAA
    And both sources fail for BBB
    When I run the refresh
    Then the AAA bar is stored
    And there is no BBB bar and one open gap item for BBB "2026-03-10"
    And the run result is "partial"

  @TC-099 @integration @slow @SC-004
  Scenario: A refresh of 1100 symbols with fake adapters is fast
    # Fails when the refresh runs one query for each bar or scans the full history.
    Given a generated store of 1100 symbols with one session each
    And fake adapters with no wait
    When I refresh one new session
    Then the refresh ends in less than 5 minutes
