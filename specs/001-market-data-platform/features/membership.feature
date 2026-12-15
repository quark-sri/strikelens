# Source: spec FR-008, FR-008a, FR-013 to FR-015, US5, SC-009, EC-11; research R6;
# contracts/read-api.md Rule 5, contracts/cli.md.

@membership
Feature: Point-in-time index membership
  The system knows which symbols were in each index on each date,
  and warns when a date is before the full history of an index.

  @TC-110 @unit @FR-013 @FR-013a @FR-014 @US5-AS1
  Scenario Outline: A change list builds periods with the right limits, including a re-add
    # Fails when the backward build applies a change on the wrong side of its date.
    Given today's list contains "XYZ" and "ABC"
    And the changes are: "2020-09-21" XYZ added and ABC removed; "2022-03-21" ABC added
    When I build the periods and ask for the members on "<date>"
    Then ABC is <abc> and XYZ is <xyz>

    Examples:
      | date       | abc | xyz |
      | 2020-09-18 | in  | out |
      | 2020-09-21 | out | in  |
      | 2022-03-18 | out | in  |
      | 2022-03-21 | in  | in  |

  @TC-180 @unit @FR-014
  Scenario Outline: Members on a date that is not a session
    # Fails when a weekend date fails or gives an empty list.
    Given today's list contains "XYZ" and "ABC"
    And the changes are: "2020-09-21" XYZ added and ABC removed; "2022-03-21" ABC added
    When I build the periods and ask for the members on "<date>"
    Then I get the members of "2020-09-18" and no error

    Examples:
      | date       |
      | 2020-09-19 |
      | 2020-09-20 |

  @TC-111 @unit @FR-013a
  Scenario Outline: Member-count check for the S&P 500
    # Fails when a broken change list is stored as history.
    Given a change list that gives <count> members on one date
    When I build the SP500 history
    Then the build <result>

    Examples:
      | count | result                                     |
      | 499   | stops with the date and the count          |
      | 500   | succeeds                                   |
      | 505   | succeeds                                   |
      | 506   | stops with the date and the count          |

  @TC-112 @unit @FR-013a
  Scenario Outline: Member-count check for the Nasdaq 100
    # Fails when the S&P 500 range is used for the Nasdaq 100.
    Given a change list that gives <count> members on one date
    When I build the NDX history
    Then the build <result>

    Examples:
      | count | result                            |
      | 99    | stops with the date and the count |
      | 100   | succeeds                          |
      | 103   | succeeds                          |
      | 104   | stops with the date and the count |

  @TC-178 @unit @FR-013d
  Scenario: An inconsistent change list stops the build
    # Fails when a broken change list is stored as history.
    Given today's list does not contain "QQQX"
    And a change on "2021-06-21" says QQQX was added
    When I build the history
    Then the build stops with an error that names "2021-06-21" and "QQQX"
    And nothing is stored

  @TC-188 @unit @FR-013e
  Scenario: A change on a date that is not a session applies on the next session
    # Fails when a weekend change date is lost or applied on the wrong day.
    Given today's list contains "XYZ"
    And a change on Saturday "2020-09-19" says XYZ was added
    When I build the periods
    Then the XYZ period starts on "2020-09-21"

  @TC-113 @integration @FR-013b @FR-013c
  Scenario: Russell 1000 snapshots grow the history
    # Fails when a new snapshot replaces the history.
    Given the clock is frozen at "2026-12-23T00:00:00Z"
    And a snapshot on "2026-12-15" with "AAA, DDD"
    And a snapshot on "2026-12-22" with "AAA, EEE"
    When I load the first snapshot and then the second
    Then after the first load, full history starts on "2026-12-15" with method "snapshots"
    And after the second load, the DDD period ends on "2026-12-22" and the EEE period starts on "2026-12-22"
    And the AAA period does not change
    And there are two snapshot records

  @TC-179 @unit @FR-013b @FR-018
  Scenario: Loading the same snapshot two times changes nothing
    # Fails when a repeated load opens duplicate periods.
    Given the periods after the snapshot of "2026-12-15" with "AAA, DDD"
    When I merge the same snapshot again
    Then the periods do not change

  @TC-189 @unit @FR-013f
  Scenario: A snapshot with an unknown ticker leaves it out with a warning
    # Fails when an unknown ticker makes a new security or stops the load.
    Given the clock is frozen at "2026-12-23T00:00:00Z"
    And a snapshot on "2026-12-22" with "AAA, ZZZQ" and ZZZQ is not known
    When I merge the snapshot
    Then AAA is a member and ZZZQ is not
    And there is one warning that names "ZZZQ"

  @TC-114 @integration @FR-008 @US5-AS2
  Scenario: A delisted member keeps its history
    # Fails when delisted symbols are dropped from the store.
    Given the clock is frozen at "2026-03-10T22:00:00Z"
    And GGG left the SP500 on "2019-05-20" and was delisted, with source history to "2019-05-31"
    When I read the daily bars of GGG from "2019-05-01" to "2019-06-30" with adjustment "raw"
    Then I get bars up to "2019-05-31"
    And GGG is delisted on "2019-05-31" with history status "complete"
    And there are no notices

  @TC-115 @integration @FR-008a @US5-AS2
  Scenario: A bar read of a delisted symbol with no source history says so
    # Fails when the missing history is silent, which adds survivorship bias.
    Given HHH was an SP500 member until "2018-03-19" and no source has its bars
    When I read the daily bars of HHH from "2018-01-02" to "2018-03-16" with adjustment "raw"
    Then I get 0 bars and only the notice "HISTORY_NOT_AVAILABLE" for HHH
    And HHH has history status "not_available"

  @TC-196 @integration @FR-008a @FR-015 @US5-AS2
  Scenario: A member read names the member with no history
    # Fails when a member with no history is silent, or the coverage warning shows on a covered date.
    Given HHH was an SP500 member until "2018-03-19" and no source has its bars
    And SP500 full history starts on "2016-12-15"
    When I ask for the SP500 members on "2018-03-01"
    Then HHH is a member
    And the notices are only "HISTORY_NOT_AVAILABLE" for HHH

  @TC-116 @integration @FR-013 @EC-11
  Scenario: ETFs and index members together in a point-in-time universe
    # Fails when ETFs need a membership record.
    Given the configured indexes are "SP500" and the ETFs are "SPY", with no watchlist
    And the SP500 members on "2020-09-18" are "AAA, BBB", with full history from "2016-12-15"
    When I ask for the default universe on "2020-09-18"
    Then the universe is exactly "AAA, BBB, SPY"
    And there are no notices

  @TC-195 @unit @FR-015 @FR-013c @US5-AS3
  Scenario Outline: Survivorship notice rule at the first date of full history
    # Fails when the warning is missing for old dates or shows on covered dates.
    Given the clock is frozen at "2026-12-23T00:00:00Z"
    And full history starts on "2016-12-15" for SP500 and on "2026-12-15" for R1000
    When I compute the members notice for <index> on "<date>"
    Then the result is <result>

    Examples:
      | index | date       | result                              |
      | SP500 | 2016-12-14 | a SURVIVORSHIP_BIAS notice          |
      | SP500 | 2016-12-15 | no notice                           |
      | R1000 | 2026-12-14 | a SURVIVORSHIP_BIAS notice          |
      | R1000 | 2026-12-15 | no notice                           |

  @TC-117 @api @FR-015 @US5-AS3
  Scenario: The members read gives the survivorship notice and rejects an unknown index
    # Fails when the notice rule is not wired into the read API, or an unknown index passes.
    Given the clock is frozen at "2026-12-23T00:00:00Z"
    And full history starts on "2026-12-15" for R1000
    When I ask for the R1000 members on "2026-12-14"
    Then the notices include "SURVIVORSHIP_BIAS" naming "R1000"
    When I ask for the DJIA members on "2026-12-15"
    Then the read fails with "InvalidRequestError"

  @TC-177 @unit @FR-015 @US5-AS3
  Scenario Outline: A universe that uses the Russell 1000 also warns
    # Fails when a backtest universe uses R1000 before its coverage with no warning.
    Given the clock is frozen at "2026-12-23T00:00:00Z"
    And full history starts on "2016-12-15" for SP500 and on "2026-12-15" for R1000
    And the configured indexes are "<indexes>"
    When I compute the notices of the universe on "<date>"
    Then the result is <result>

    Examples:
      | indexes      | date       | result                                     |
      | SP500, R1000 | 2026-12-14 | one SURVIVORSHIP_BIAS notice naming R1000  |
      | SP500, R1000 | 2026-12-15 | no notice                                  |
      | SP500        | 2026-12-14 | no notice                                  |

  @TC-118 @integration @SC-009
  Scenario: Members are correct around each change in the fixture
    # Fails when a parser reads dates in the wrong format.
    Given recorded SP500 and NDX change lists with 20 dated changes
    And the hand-typed expected member sets in "tests/fixtures/membership/expected_members.json"
    When I ask for the members on the session before and on the date of each change
    Then 40 of 40 answers equal the expected sets

  @TC-173 @api @FR-013 @FR-013a
  Scenario: The membership CLI loads the change lists
    # Fails when the command does not exist or does not store the periods.
    Given recorded change-list responses
    When I run "strikelens data membership refresh"
    Then the exit code is 0
    And there is one run record with run type "membership"
    And the SP500 members on a fixture date equal the expected set
