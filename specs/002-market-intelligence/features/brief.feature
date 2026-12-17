# Source: spec US3, FR-039 to FR-047, SC-002, SC-003, SC-009, edge cases; contracts/brief.md.
# Brief time = session open - 90 minutes. Wait = 30 minutes. Frozen clock in each case.

@brief
Feature: Daily market brief
  The system writes a short brief before the open from the stored snapshot.

  @TC-080 @unit @FR-040 @FR-041 @US3-AS4
  Scenario: The brief has the header, the seven sections and the disclaimer
    # Fails when a section, the run ID, the config version, the data date or the disclaimer is missing.
    Given a snapshot of "2026-03-09" with run ID "01JRUN" and config version "cfg1"
    When I render the brief for "2026-03-10"
    Then the header shows the data date "2026-03-09", the run "01JRUN" and the config "cfg1"
    And the sections are Regime, Breadth, Sector and industry rotation, Macro and events, Cross-asset and risk posture, Sentiment, Data quality in this order
    And the last line is "Not investment advice."

  @TC-081 @unit @FR-042 @US3-AS3 @SC-009
  Scenario: A P1 snapshot gives a brief with "Not available" sections
    # Fails when a missing section stops the brief or shows an empty table.
    Given a snapshot with only the regime, breadth and data-quality results
    When I render the brief
    Then the rotation, macro, cross-asset and sentiment sections each show one line "Not available: <reason>"
    And the regime, breadth and data-quality sections show their results

  @TC-082 @unit @FR-040 @SC-002 @proposal-Q17
  Scenario: The brief stays inside the word and line limits
    # Fails when a long list makes a section longer than 10 lines or the brief longer than 800 words.
    Given the largest fixture snapshot, whose macro section has 3 lines of macro values and 14 events in the events window
    When I render the brief
    Then each section has 10 lines or fewer
    And the macro section shows 6 events and the line "(+8 more)"
    And the brief has 800 words or fewer

  @TC-083 @unit @SC-003 @proposal-Q17
  # 61.25 is a tie: round half up gives 61.3, round half to even gives 61.2.
  Scenario: Each number in the brief matches the snapshot
    # Fails when the brief rounds in a different way, recomputes or mixes up a value.
    Given a snapshot with pct_above_200 61.25, XLK RS score 1.0234, DGS10 4.1 with value date "2026-03-06" and VIX ratio 0.909091
    When I render the brief
    Then the brief contains "61.3% above 200-session average", "XLK 1.02", "DGS10 4.10% (2026-03-06)" and "VIX 30D/3M 0.91"

  @TC-084 @unit @FR-043 @EC-early-close @EC-long-weekend
  Scenario Outline: The brief states early closes and the days since the last session
    # Fails when an early close is not listed, or the gap after a long weekend is hidden.
    Given the brief day is "<day>" and the last complete session is "<last>"
    When I render the brief
    Then the brief shows "<text>"

    Examples:
      | day        | last       | text                                |
      | 2026-11-27 | 2026-11-25 | Early close today: 13:00 ET         |
      | 2026-11-23 | 2026-11-20 | Early close 2026-11-27: 13:00 ET    |
      | 2026-01-20 | 2026-01-16 | 4 days since the last session       |

  @TC-085 @integration @FR-039 @FR-053 @US3-AS1 @EC-dst
  Scenario Outline: The brief is written at the brief time for the last complete session
    # Fails when the brief time is fixed in UTC, or the wrong data date is used.
    Given the snapshot of "<data_date>" exists
    When the clock reaches "<time>" on "<day>"
    Then the brief of "<day>" is written for the data date "<data_date>" and is not late

    Examples:
      | day        | time                 | data_date  |
      | 2026-01-13 | 2026-01-13T13:00:00Z | 2026-01-12 |
      | 2026-07-14 | 2026-07-14T12:00:00Z | 2026-07-13 |
      | 2026-03-09 | 2026-03-09T12:00:00Z | 2026-03-06 |
      | 2026-11-02 | 2026-11-02T13:00:00Z | 2026-10-30 |

  @TC-086 @integration @FR-044 @US3-AS2 @EC-unplanned-closure
  Scenario Outline: No brief on a day with no session
    # Fails when a brief is written on a holiday, a weekend or an unplanned closure.
    Given <closure>
    When the brief job runs on "<day>"
    Then no brief exists for "<day>"
    And the run result is "market_closed"

    Examples:
      | closure                                        | day        |
      | the real calendar                              | 2026-12-25 |
      | the real calendar                              | 2026-12-26 |
      | an unplanned closure on "2026-03-11"           | 2026-03-11 |

  @TC-087 @integration @FR-039a @FR-039b @US3-AS7 @proposal-Q19
  Scenario Outline: The brief waits up to 30 minutes for a missing snapshot
    # Fails when the brief does not wait, waits too long, or a stale brief does not name the missing date.
    Given no snapshot of "2026-03-09" exists at the brief time of "2026-03-10", and the snapshot of "2026-03-06" exists
    And the scripted analysis step makes the snapshot of "2026-03-09" with a duration of <minutes> minutes
    When the brief job runs
    Then an analysis run for "2026-03-09" is recorded at "2026-03-10T12:00:00Z"
    And the brief uses the data date "<data_date>", stale is <stale> and the missing data date is <missing>

    Examples:
      | minutes | data_date  | stale | missing                                  |
      | 29      | 2026-03-09 | false | none, written at "2026-03-10T12:29:00Z" with late false |
      | 30      | 2026-03-09 | false | none, written at "2026-03-10T12:30:00Z" with late false |
      | 31      | 2026-03-06 | true  | 2026-03-09, with the line "Missing data date: 2026-03-09", written at "2026-03-10T12:30:00Z" with late false |

  @TC-088 @integration @FR-045
  Scenario Outline: A brief written after the open is marked late
    # Fails when a late brief looks like an on-time brief, or a brief at the open is late.
    Given the snapshot of "2026-03-09" exists
    When the brief job runs at "<time>"
    Then the brief of "2026-03-10" has late <late> and the write time "<et>"

    Examples:
      | time                 | late  | et       |
      | 2026-03-10T13:30:00Z | false | 09:30 ET |
      | 2026-03-10T13:31:00Z | true  | 09:31 ET |

  @TC-089 @integration @FR-046a @US3-AS6
  Scenario Outline: A second brief run adds a version only when the snapshot changed
    # Fails when a re-run replaces the first brief or loses its late flag.
    Given the brief of "2026-03-10" version 1 is written late from snapshot revision 1
    And <change>
    When the brief job runs again
    Then the brief versions are <versions> and version 1 still has the flag "late"

    Examples:
      | change                          | versions |
      | the snapshot did not change     | 1        |
      | snapshot revision 2 now exists  | 1, 2     |

  @TC-090 @api @FR-046 @US3-AS5 @cli
  Scenario: A past brief is shown as it was written
    # Fails when a past brief is rendered again from new data.
    Given the brief of "2026-03-10" is stored and the snapshot of "2026-03-09" has a later revision
    When I run "strikelens intel brief show --day 2026-03-10"
    Then the output is the stored content of version 1

  @TC-091 @api @FR-039 @cli
  Scenario Outline: The brief write command exit codes
    # Fails when a stale or late brief exits 0, or a closed day is an error.
    Given <state>
    When I run "strikelens intel brief write --day <day>"
    Then the exit code is <code> and the output contains "<text>"

    Examples:
      | state                                                  | day        | code | text           |
      | the snapshot exists with all sections ok, before open  | 2026-03-10 | 0    | Market brief   |
      | the snapshot exists with all sections ok, after open   | 2026-03-10 | 1    | LATE           |
      | no snapshot after the wait                             | 2026-03-10 | 1    | STALE          |
      | any state                                              | 2026-12-25 | 0    | market closed  |

  @TC-092 @integration @FR-046a @FR-039b
  Scenario: A real snapshot after a stale brief gives a version that is not stale
    # Fails when version 2 keeps the stale flag, or version 1 loses it.
    Given the brief of "2026-03-10" version 1 is stale with the missing data date "2026-03-09"
    And the snapshot of "2026-03-09" now exists
    When the brief job runs again
    Then version 2 uses the data date "2026-03-09" with stale false, and version 1 is still stale
