# Source: spec FR-004, FR-007, FR-008, FR-016, FR-021b, FR-022, FR-023, FR-024, SC-001,
# SC-003, SC-008, US1, EC-5, EC-10; data-model.md.

@backfill
Feature: Backfill of daily history
  A backfill loads 10 years of daily bars and corporate actions for the universe,
  records provenance and a run record, and runs the quality checks at the end.

  @TC-060 @unit @FR-004 @US1-AS1
  Scenario Outline: The backfill window is 10 years from today
    # Fails when the window uses days of 365, excludes the start date, or fails on a non-session start.
    Given "daily_years" is 10 and the fake calendar has the sessions of 2016 and 2026
    And AAA was listed in 2010
    And the clock is frozen at "<now>"
    When I plan a backfill for AAA
    Then the plan runs from "<first>" to "<last>"

    Examples:
      | now                  | first      | last       |
      | 2026-12-15T23:00:00Z | 2016-12-15 | 2026-12-15 |
      | 2026-12-17T23:00:00Z | 2016-12-19 | 2026-12-17 |

  @TC-062 @integration @FR-007 @EC-5
  Scenario: A spin-off with no factor is stored and flagged during a backfill
    # Fails when the review check is not wired into the backfill.
    Given the clock is frozen at "2026-12-15T23:00:00Z"
    And recorded corporate actions with a spin-off for CCC with ex-date "2024-07-01" and no ratio
    When I run a backfill for CCC
    Then the store has one corporate action for CCC with needs_review true
    And there is one open warning for that action found at "2026-12-15T23:00:00Z"

  @TC-063 @integration @FR-016 @US1-AS5
  Scenario: A stopped backfill continues with no duplicates
    # Fails when the resume starts again from the beginning, or skips the failed batch.
    Given the clock is frozen at "2026-12-15T23:00:00Z"
    And 4 symbols in 4 batches, and the fake source fails in batch 3
    When I run the backfill and it stops
    And I run the backfill with "--resume"
    And I run a clean backfill in a second store
    Then the first run has result "failed" and a checkpoint after batch 2
    And the resume run fetches only batches 3 and 4
    And both stores have the same bars (sid, date, OHLCV, source)
    And no sid and date appears two times

  @TC-064 @integration @FR-021b
  Scenario: A primary failure for one symbol is filled by the fallback
    # Fails when one bad symbol fails the whole run.
    Given recorded primary data for AAA and BBB
    And the primary returns 503 for CCC
    And recorded fallback data for CCC with 10 bars
    When I run a backfill for "AAA, BBB, CCC"
    Then the 10 CCC bars have source "tiingo"
    And the AAA and BBB bars have source "alpaca"
    And the run counts fallback_used 10

  @TC-065 @integration @FR-022 @FR-012 @SC-008 @US1-AS4
  Scenario: Each stored record has a source and a UTC retrieval time
    # Fails when one write path forgets provenance.
    Given a fixture backfill, an intraday refresh, a change-list load and a snapshot load are done
    When I read all rows of each data table
    Then each table has rows
    And each row has a source and a retrieved_at in UTC

  @TC-066 @integration @FR-023
  Scenario: Each run records its ID, version, data date, times, result and counts
    # Fails when counts are not kept, or a run with quarantine reports "succeeded".
    Given the clock starts at "2026-12-15T23:00:00Z" and moves to "2026-12-15T23:05:00Z"
    And a fixed test configuration with a known version
    And a fixture of 2 symbols with 10 bars each, one of them bad
    When I run a backfill
    Then there is one run record with a 26-character ULID run ID and run type "backfill"
    And its configuration version is the known version
    And it started at "23:00:00Z", ended at "23:05:00Z" and has the data date of the last session
    And its result is "partial" with counts added 19 and quarantined 1

  @TC-067 @integration @FR-024 @FR-027
  Scenario: Quality checks run at the end of each backfill
    # Fails when checks run only on demand.
    Given a fixture with one bar whose high is below its low
    When I run a backfill with no separate check command
    Then the bar is stored with quality status "quarantined"
    And there is one open quality item for it
    And a read does not return the bar

  @TC-068 @integration @SC-001
  Scenario: Each expected symbol-session is a bar, a gap or a quarantine item
    # Fails when a missing bar is neither stored nor recorded.
    Given a fixture of 4 symbols over 60 sessions with 2 missing bars and 1 bad bar
    When I run a backfill and the checks
    Then the 240 expected symbol-sessions are 237 readable bars, 2 gap items and 1 quarantine item

  @TC-069 @integration @SC-003
  Scenario: Adjusted closes match the recorded reference for 50 symbols
    # Fails when a factor rule differs from the reference method.
    Given recorded raw bars, actions and reference adjusted closes (Tiingo adjClose) for 50 symbols
    When I compute the "splits_and_dividends" closes
    Then each close is within 0.01% of the reference

  @TC-174 @integration @FR-007 @EC-10
  Scenario: Ticker changes, delistings and mergers are stored with their dates
    # Fails when actions that are not splits or dividends are dropped.
    Given recorded actions: a ticker change OLDCO to NEWCO on "2022-06-09", a delisting of GGG on "2019-05-31" and a merger of MMM into NNN on "2023-10-02"
    When I run a backfill for these symbols
    Then the store has these three actions with their types and dates
    And the ticker history of OLDCO changes on "2022-06-09"
    And GGG is delisted on "2019-05-31"
    And NNN shows only its own history
    And no adjusted price changes

  @TC-186 @unit @FR-008 @FR-008a
  Scenario Outline: History status is complete, partial or not available
    # Fails when a partial history is shown as complete.
    Given PPP was an SP500 member from "2017-01-03" to "2019-05-20"
    And the source history of PPP is <history>
    When I compute the history status
    Then the status is "<status>"

    Examples:
      | history                       | status        |
      | from 2016-12-15 to 2019-05-31 | complete      |
      | from 2018-02-01 to 2019-05-31 | partial       |
      | none                          | not_available |
