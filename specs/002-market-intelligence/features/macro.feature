# Source: spec US5, FR-025 to FR-031b, FR-043, edge cases; research R7, R10; contracts/source-ports.md.
# Release dates are FRED "realtime_start" values. Times in ET unless stated.

@macro
Feature: Macro data, Fed dates and the events calendar
  The system keeps macro series with release dates and vintages, the yield curve and the
  calendar of Fed meetings and releases.

  @TC-060 @api @FR-025 @FR-030a @FR-051 @source-ports
  Scenario: The FRED adapter asks for vintages and gives release dates
    # Fails when a plain request is sent, so realtime_start is the refresh day (SA-6), or "." is not None.
    Given a recorded FRED response for CPIAUCSL with two vintages of "2026-11-01" and one "." value
    When the adapter reads the observations since "2026-10-01"
    Then the request has realtime_start "1776-07-04", realtime_end "9999-12-31" and observation_start "2026-10-01"
    And each point has the realtime_start of the response as its release date
    And the "." value is None
    And a release dates request for CPIAUCSL has include_release_dates_with_no_data "true"

  @TC-061 @unit @FR-026 @FR-027 @US5-AS2 @US5-AS3 @proposal-Q6
  Scenario Outline: The as-of read gives the value that was public at that time
    # Fails when a value appears before its release date, the Eastern date is not used, or a revision hides the first value.
    Given CPI has the release time 08:30 ET
    And CPI for "2026-11-01" was released on "2026-12-10" as 320.1 and revised on "2027-01-14" to 320.3
    And CPI for "2026-10-01" was released on "2026-11-12" as 319.8
    When I read CPI as of "<as_of>"
    Then the period is "<period>", the value is <value> and first release is <first>

    Examples:
      | as_of                | period     | value | first |
      | 2026-12-10T04:00:00Z | 2026-10-01 | 319.8 | true  |
      | 2026-12-10T13:29:00Z | 2026-10-01 | 319.8 | true  |
      | 2026-12-10T13:30:00Z | 2026-11-01 | 320.1 | true  |
      | 2026-12-10T14:00:00Z | 2026-11-01 | 320.1 | true  |
      | 2027-01-14T15:00:00Z | 2026-11-01 | 320.3 | false |

  @TC-062 @integration @FR-025 @US5-AS1
  Scenario: A macro refresh stores new values once, with source and retrieval time
    # Fails when each refresh adds duplicate rows, or the source and time are missing.
    Given a fake macro source with 3 new values of DGS10
    When the macro refresh runs two times
    Then the store has 3 rows for DGS10
    And each row has the source "fred" and the retrieval time of the frozen clock

  @TC-063 @integration @FR-025a @US5-AS7
  Scenario: The history build uses the first-release value of a later revised CPI
    # Fails when the history uses today's revised value (look-ahead).
    Given the frozen clock is "2027-01-20T21:30:00Z"
    And CPI for "2026-11-01" has the vintages 320.1 released "2026-12-10" and 320.3 released "2027-01-14"
    When the history build makes the snapshot of "2026-12-31"
    Then the snapshot uses CPI 320.1 for "2026-11-01"
    And the snapshot of "2027-01-15" uses CPI 320.3 for "2026-11-01"

  @TC-064 @integration @FR-027a @US5-AS8
  Scenario: A series with no vintages marks the snapshot "macro not point in time"
    # Fails when a revised value is used as if it was known on that date with no warning.
    Given the series DTWEXBGS has no vintages before "2025-01-06"
    When the history build makes the snapshot of "2024-06-03"
    Then the snapshot has the notice "MACRO_NOT_POINT_IN_TIME"
    And macro_point_in_time is false

  @TC-065 @unit @FR-028
  Scenario Outline: A yield curve spread is the difference of two yields
    # Fails when the order of the two yields is swapped, or a configured spread is missing.
    Given DGS10 is 4.10, DGS2 is 4.25 and DGS3MO is 4.30 on the data date
    When I compute the spread "<spread>"
    Then the spread is <value>

    Examples:
      | spread  | value |
      | 10Y-2Y  | -0.15 |
      | 10Y-3M  | -0.20 |

  @TC-066 @unit @FR-029 @US5-AS4 @proposal-Q15
  Scenario Outline: The inversion flag needs 5 sessions to start and to end
    # Fails when one session starts or ends the flag, or 0 counts as below zero.
    Given the spread "10Y-2Y" values of the last sessions are <values>
    When I compute the inversion state
    Then inverted is <inverted> and the sessions since the inversion started are <sessions>

    Examples:
      | values                                  | inverted | sessions |
      | -0.1,-0.1,-0.1,-0.1                     | false    | 0        |
      | -0.1,-0.1,-0.1,-0.1,-0.1                | true     | 5        |
      | -0.1,-0.1,-0.1,-0.1,-0.1,0,0.1,0.1,0.1  | true     | 9        |
      | -0.1,-0.1,-0.1,-0.1,-0.1,0,0,0,0,0      | false    | 0        |
      | -0.1,-0.1,-0.1,-0.1,0                   | false    | 0        |

  @TC-067 @unit @FR-028a @EC-bond-holiday
  Scenario: A session with no Treasury yield carries the last value with its date
    # Fails when a missing yield becomes 0 or stops the macro view.
    Given DGS10 is 4.05 on "2026-10-09" and has no value on "2026-10-12"
    When the macro view runs for "2026-10-12"
    Then DGS10 is 4.05 with the value date "2026-10-09" and the notice "YIELD_CARRIED"

  @TC-068 @unit @FR-031
  Scenario Outline: A release with no new value after its date is "delayed"
    # Fails when a late release stays "scheduled" or a released value shows "delayed".
    Given CPI is scheduled for "2026-10-15"
    And <arrival>
    When the events are checked on "<check_day>"
    Then the CPI release status is "<status>"

    Examples:
      | arrival                                            | check_day  | status    |
      | the value for "2026-09-01" arrived on "2026-10-15" | 2026-10-16 | released  |
      | no new value arrived                               | 2026-10-16 | delayed   |
      | no new value arrived                               | 2026-10-15 | scheduled |

  @TC-069 @integration @FR-030 @FR-031a @EC-unscheduled-fed
  Scenario: The Fed calendar file is loaded as data, and a later meeting goes to the next brief
    # Fails when a new meeting changes a written brief or the configuration version.
    Given the brief of "2026-03-16" is written
    And the owner adds an unscheduled Fed meeting on "2026-03-18" to the calendar file
    When the source refresh runs and the brief of "2026-03-17" is written
    Then the brief of "2026-03-16" did not change
    And the brief of "2026-03-17" lists the Fed meeting of "2026-03-18"
    And the configuration version did not change

  @TC-070 @unit @FR-030a @US5-AS5
  Scenario Outline: A release time comes from the configuration and follows daylight saving time
    # Fails when the time is fixed in UTC, or a series with no time gets a time.
    Given the series <series> has the release time <time> and a release on "<date>"
    When I build the event
    Then the event time is <utc>

    Examples:
      | series   | time  | date       | utc                  |
      | CPIAUCSL | 08:30 | 2026-01-13 | 2026-01-13T13:30:00Z |
      | CPIAUCSL | 08:30 | 2026-07-14 | 2026-07-14T12:30:00Z |
      | DGS10    | none  | 2026-07-14 | time not known       |

  @TC-071 @api @US5-AS5 @cli @proposal-Q7
  Scenario: The macro calendar command shows the next Fed meeting and the next release of each series
    # Fails when times are in UTC or a series is missing.
    Given a store with a Fed meeting on "2026-03-18" and releases of CPIAUCSL on "2026-03-11" and PCEPILFE on "2026-03-27"
    When I run "strikelens intel macro calendar" at "2026-03-09T14:00:00Z"
    Then it shows the Fed meeting "2026-03-18 14:00 ET", CPIAUCSL "2026-03-11 08:30 ET" and PCEPILFE "2026-03-27 08:30 ET"
    And it ends with "Not investment advice."

  @TC-072 @unit @FR-043 @FR-031b @US5-AS6
  Scenario: The events list covers the brief day and the next 5 sessions
    # Fails when the window counts calendar days, or an event has no source.
    Given the brief day is Monday "2026-03-09"
    And events on "2026-03-09", "2026-03-13", "2026-03-16" and "2026-03-17"
    When I select the events for the brief
    Then the events are "2026-03-09", "2026-03-13" and "2026-03-16", each with its source
    And the event of "2026-03-17" is not listed

  @TC-073 @unit @FR-043 @EC-unplanned-closure
  Scenario: A release on an unplanned closure day still shows in the next brief
    # Fails when an event on a closed day is dropped from the events list.
    Given an unplanned market closure on "2026-03-11" and a CPI release on "2026-03-11"
    And the brief day is "2026-03-10"
    When I select the events for the brief
    Then the events list has the CPI release of "2026-03-11" and the line "Market closed: 2026-03-11"

  @TC-074 @unit @FR-043
  Scenario: A holiday inside the window does not count as a session
    # Fails when the 5-session window counts the holiday.
    Given the brief day is "2026-11-23" and an event on "2026-12-01"
    When I select the events for the brief
    Then the event of "2026-12-01" is listed, because the window is "2026-11-23" to "2026-12-01"
