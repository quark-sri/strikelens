# Source: spec FR-010, FR-010a, FR-011, FR-012, US2, SC-002; research R5; published NYSE rules.

@calendar
Feature: NYSE trading calendar
  The calendar gives each session with its open and close in UTC,
  including holidays, early closes, unplanned closures and daylight saving time.

  @TC-070 @integration @FR-010 @US2-AS1 @SC-002
  Scenario Outline: Holidays are closed, including the known traps
    # Fails when the holiday list is incomplete or uses federal holiday rules.
    When I ask if "<date>" is a session
    Then the answer is <answer>

    Examples:
      | date       | answer | note                                         |
      | 2025-12-25 | no     | Christmas                                    |
      | 2026-01-01 | no     | New Year                                     |
      | 2025-12-26 | yes    | day after Christmas                          |
      | 2021-12-31 | yes    | New Year 2022 on Saturday is not observed    |
      | 2021-06-18 | yes    | Juneteenth starts in 2022                    |
      | 2022-06-20 | no     | Juneteenth 2022 observed on Monday           |
      | 2026-07-03 | no     | Independence Day 2026 observed on Friday     |
      | 2026-04-03 | no     | Good Friday                                  |

  @TC-071 @integration @FR-010 @US2-AS2
  Scenario Outline: Early closes are 13:00 ET in winter and in summer
    # Fails when early closes are not known, or one fixed UTC offset is used.
    When I ask for the open and close of "<date>"
    Then the close is "<close>"

    Examples:
      | date       | close                |
      | 2025-11-28 | 2025-11-28T18:00:00Z |
      | 2025-07-03 | 2025-07-03T17:00:00Z |

  @TC-072 @integration @FR-010 @FR-012 @US2-AS3
  Scenario Outline: The session open moves with daylight saving time
    # Fails when the time zone change is not applied.
    When I ask for the open of "<date>"
    Then the open is "<open>" in UTC with a time zone

    Examples:
      | date       | open   |
      | 2026-03-06 | 14:30Z |
      | 2026-03-09 | 13:30Z |
      | 2025-10-31 | 13:30Z |
      | 2025-11-03 | 14:30Z |

  @TC-073 @unit @FR-012
  Scenario Outline: Times show in US Eastern time to the owner
    # Fails when a fixed -5 hour offset is used, or naive values pass.
    When I convert "<utc>" to Eastern time
    Then the result is "<eastern>"

    Examples:
      | utc                  | eastern       |
      | 2026-03-06T14:30:00Z | 09:30 EST     |
      | 2026-03-09T13:30:00Z | 09:30 EDT     |
      | 2026-03-09T13:30:00  | InvalidRequestError (no time zone) |

  @TC-074 @integration @FR-010 @US2-AS4
  Scenario Outline: Unplanned closures are closed
    # Fails when only the regular holiday rules are used.
    When I ask if "<date>" is a session
    Then the answer is no

    Examples:
      | date       |
      | 2018-12-05 |
      | 2025-01-09 |

  @TC-075 @integration @FR-010 @US2-AS5
  Scenario: Sessions between two dates
    # Fails when the end date is excluded or weekends are included.
    When I ask for the sessions from "2025-11-26" to "2025-12-01"
    Then I get exactly these sessions:
      | date       | open   | close  | early close |
      | 2025-11-26 | 14:30Z | 21:00Z | no          |
      | 2025-11-28 | 14:30Z | 18:00Z | yes         |
      | 2025-12-01 | 14:30Z | 21:00Z | no          |

  @TC-076 @integration @FR-010
  Scenario: A configured extra closure is closed
    # Fails when the configuration list is ignored.
    Given "extra_closures" is "2026-06-15"
    Then "2026-06-15" is not a session
    And "2026-06-16" is a session

  @TC-077 @integration @SC-002
  Scenario: The calendar matches the NYSE table for 2016 to 2026
    # Fails when a package update changes an answer.
    Given the hand-typed file "tests/fixtures/calendar/xnys_known_dates.csv" with the row count in its header
    When I check each row
    Then the file has the row count of its header
    And 100% of the rows match the calendar

  @TC-078 @lint @FR-011
  Scenario: No code outside the calendar uses fixed session times
    # Fails when a feature hard-codes the regular session in ET or UTC.
    When I scan the source outside "calendar/" for fixed session times in ET or UTC
    Then there is no match

  @TC-079 @unit @FR-010 @FR-010a @FR-032b
  Scenario Outline: The last closed session changes at the close, inclusive
    # Fails when early closes are ignored, or the close instant is on the wrong side.
    Given the fake calendar has "2025-11-26" closing at "21:00Z" and "2025-11-28" closing at "18:00Z"
    When I ask for the last closed session at "<now>"
    Then the answer is "<session>"

    Examples:
      | now                  | session    |
      | 2025-11-28T17:59:59Z | 2025-11-26 |
      | 2025-11-28T18:00:00Z | 2025-11-28 |
      | 2025-11-29T12:00:00Z | 2025-11-28 |

  @TC-080 @api @FR-010 @FR-012
  Scenario: The calendar CLI shows ET and UTC and marks early closes
    # Fails when the CLI shows one time zone only or loses the early-close mark.
    When I run "strikelens data calendar --from 2025-11-26 --to 2025-12-01 --json"
    Then the exit code is 0
    And the output has 3 entries
    And "2025-11-28" has close "13:00" ET, "18:00" UTC and early close true

  @TC-155 @api @FR-010
  Scenario Outline: The fake calendar acts like the real calendar
    # Fails when the fake differs from the real calendar.
    Given the fake calendar and the real calendar
    When I ask both about "<date>"
    Then both give the same session answer, open, close, and last closed session one minute after the close

    Examples:
      | date       | note                                   |
      | 2025-12-25 | holiday                                |
      | 2025-11-28 | early close                            |
      | 2026-03-09 | first session after the March change   |
      | 2025-11-03 | first session after the November change |
      | 2025-01-09 | unplanned closure                      |
