# Source: spec FR-009, FR-009a, FR-019, FR-020, FR-025, FR-028, FR-032a, US7; contracts/config.md.

@intraday
Feature: Intraday bars for watchlist stocks
  The system stores 5-minute bars for watchlist symbols in the regular session,
  builds 1-hour bars from them, and uses the same checks and rules as daily bars.

  @TC-130 @integration @FR-009 @US7-AS1
  Scenario: Intraday bars only for watchlist symbols
    # Fails when the full universe is fetched intraday.
    Given the clock is frozen at "2025-11-26T22:00:00Z"
    And the watchlist is "AAA, NVDA" and the universe also has SPY
    And recorded 5-minute responses for "2025-11-26"
    When I run "refresh --intraday"
    Then intraday bars exist for AAA and NVDA only
    And each has 78 bars of 5 minutes, from "14:30Z" to "20:55Z"
    And each has 7 bars of 1 hour, and the first starts at "14:30Z"

  @TC-190 @unit @FR-009a
  Scenario Outline: 1-hour bars are built from 5-minute bars from the open
    # Fails when hour bars follow the clock hour and start before the open.
    Given the 5-minute bars of a session that opens at "<open>" and closes at "<close>"
    When I build the 1-hour bars
    Then the first hour bar starts at "<open>"
    And there are <count> hour bars, and the last one ends at "<close>"
    And each hour bar has the first open, the highest high, the lowest low, the last close and the summed volume of its 5-minute bars

    Examples:
      | open   | close  | count |
      | 14:30Z | 21:00Z | 7     |
      | 14:30Z | 18:00Z | 4     |

  @TC-197 @unit @FR-009a
  Scenario Outline: No 1-hour bar is built when one of its 5-minute bars is not readable
    # Fails when an hour bar is built from 11 bars, or from a quarantined bar.
    Given the 5-minute bars of the hour "15:30Z" to "16:30Z" on "2025-11-26"
    And the bar at "15:45Z" is <state>
    When I build the 1-hour bars
    Then the hour bar that starts at "15:30Z" is <result>
    And the other hour bars are built

    Examples:
      | state       | result    |
      | clean       | built     |
      | missing     | not built |
      | quarantined | not built |

  @TC-131 @unit @FR-009 @US7-AS2
  Scenario Outline: No intraday bar starts before the open or at or after an early close
    # Fails when the regular 21:00Z close is used on early-close days.
    Given the session "2025-11-28" opens at "14:30Z" and closes at "18:00Z"
    When I filter a 5-minute bar that starts at "<start>"
    Then the bar is <result>

    Examples:
      | start  | result   |
      | 14:25Z | rejected |
      | 14:30Z | kept     |
      | 17:55Z | kept     |
      | 18:00Z | rejected |

  @TC-176 @unit @FR-019
  Scenario Outline: An intraday bar that is still in progress is not stored
    # Fails when a partial bar is stored and never corrected.
    Given the clock is frozen at "2025-11-26T19:57:00Z"
    When I filter a 5-minute bar that starts at "<start>"
    Then the bar is <result>

    Examples:
      | start  | result   |
      | 19:50Z | kept     |
      | 19:55Z | rejected |

  @TC-132 @integration @FR-009 @US7-AS2
  Scenario: An early-close day has 42 five-minute bars
    # Fails when the session filter is not wired into the write path.
    Given the clock is frozen at "2025-11-28T22:00:00Z"
    And a recorded 5-minute response for AAA on "2025-11-28" that also has after-hours bars
    When I run "refresh --intraday"
    Then 42 bars of 5 minutes are stored, and the last starts at "17:55Z"

  @TC-133 @integration @US7-AS3
  Scenario: A symbol removed from the watchlist keeps its bars
    # Fails when removal deletes data or the symbol is still fetched.
    Given the clock is frozen at "2025-12-01T22:00:00Z"
    And NVDA has stored intraday bars for "2025-11-28"
    And NVDA is removed from the watchlist
    When I run "refresh --intraday" for "2025-12-01"
    Then no request is made for NVDA and no new NVDA bars are stored
    And the old NVDA bars do not change

  @TC-134 @unit @FR-009
  Scenario: Intraday depth follows configuration, in calendar days
    # Fails when the depth is hard-coded.
    Given "intraday_days" is 30
    And the clock is frozen at "2026-03-10T22:00:00Z"
    And AAA has no stored intraday bars
    When I plan the first intraday load
    Then the load starts on "2026-02-09", the first session on or after "2026-02-08"

  @TC-135 @api @FR-032a @FR-009
  Scenario Outline: Intraday reads need an adjustment and apply splits
    # Fails when intraday reads skip the adjustment rules.
    Given AAA has 5-minute bars on "2024-06-07" with close 400.0000
    And a split 1/4 with ex-date "2024-06-10"
    When I read the 5-minute bars of AAA for "2024-06-07" with <adjustment>
    Then <result>

    Examples:
      | adjustment          | result                                                                       |
      | no adjustment       | the read fails with "InvalidRequestError" and the message contains "raw", "splits" and "splits_and_dividends" |
      | adjustment "splits" | the close is 100.000000                                                       |

  @TC-164 @integration @FR-028 @FR-025 @US7 @FR-028a
  Scenario: A bad intraday bar is quarantined and hidden
    # Fails when intraday bars skip the checks, or bad bars are served.
    Given the clock is frozen at "2025-11-26T22:00:00Z"
    And a recorded 5-minute response for AAA on "2025-11-26" where the "15:00Z" bar has its high below its low
    When I run "refresh --intraday"
    And I read the 5-minute bars of AAA for "2025-11-26" with adjustment "raw"
    Then there is one open "invalid_ohlc" item
    And I get 77 bars and a QUARANTINED_GAP notice

  @TC-175 @integration @FR-020 @FR-009
  Scenario: An intraday correction keeps the old value
    # Fails when intraday corrections overwrite with no record.
    Given the clock is frozen at "2025-11-28T22:00:00Z"
    And AAA has a stored 5-minute bar at "2025-11-26T15:00Z" with close 10.0000
    And the source now gives close 10.0500 for that bar
    When I run the intraday refresh
    Then the bar has close 10.0500
    And one revision has old close 10.0000, new close 10.0500 and changed_at "2025-11-28T22:00:00Z"
