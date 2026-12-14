# Source: spec FR-025 to FR-026, EC-1, EC-2, EC-4, EC-12, US3; research R11 (limits and reason texts).

@quality
Feature: Quality checks
  The checks find gaps, stale prices, bad values and unexplained large moves.
  Each finding has a check name, a severity and a reason.

  @TC-041 @unit @FR-025 @US3-AS1
  Scenario: A missing session is a gap
    # Fails when gaps are counted on calendar days.
    Given the sessions "2026-03-02, 2026-03-03, 2026-03-04"
    And bars for "2026-03-02" and "2026-03-04" only, for a symbol listed on "2016-01-04"
    When I run the "gap" check
    Then there is one finding "gap" with severity "gap" for "2026-03-03"

  @TC-061 @unit @FR-004 @EC-1
  Scenario Outline: A listing inside the window has no gaps before it
    # Fails when false gaps are recorded before the listing.
    Given the sessions "2020-06-11, 2020-06-12, 2020-06-15, 2020-06-16"
    And BBB is listed on "2020-06-15"
    And BBB has bars for <bars>
    When I run the "gap" check
    Then the gap findings are <gaps>

    Examples:
      | bars                     | gaps            |
      | 2020-06-15, 2020-06-16   | none            |
      | 2020-06-15               | one on 2020-06-16 |

  @TC-042 @unit @FR-025 @FR-026 @US3-AS3
  Scenario Outline: Stale price — 5 sessions in a row with the same close and volume 0
    # Fails when the count is off by one, volume or the close is ignored, or the limit is hard-coded.
    Given "stale_price_sessions" is <limit>
    And <sessions> sessions in a row with closes <closes> and volumes <volumes>
    When I run the "stale_price" check
    Then the result is <result>

    Examples:
      | limit | sessions | closes                                   | volumes         | result                |
      | 5     | 4        | all 12.0000                              | all 0           | no finding            |
      | 5     | 5        | all 12.0000                              | all 0           | one stale_price finding |
      | 5     | 5        | all 12.0000                              | one is 100      | no finding            |
      | 3     | 3        | all 12.0000                              | all 0           | one stale_price finding |
      | 5     | 5        | 12.0000, 12.0100, 12.0200, 12.0300, 12.0400 | all 0        | no finding            |

  @TC-043 @unit @EC-2
  Scenario: A halted session is a gap with the reason "halted"
    # Fails when a halt is quarantined or has no reason.
    Given the sessions "2026-03-02, 2026-03-03, 2026-03-04"
    And bars for "2026-03-02" and "2026-03-04" only
    And the vendor marks "2026-03-03" as halted
    When I run the "gap" check
    Then there is one finding with severity "gap" and reason "halted"
    And there is no finding with severity "quarantine"

  @TC-044 @unit @FR-025 @US3-AS2
  Scenario Outline: Non-positive price
    # Fails when the check uses "< 0", or checks only the close.
    Given a bar with <prices>
    When I run the "non_positive_price" check
    Then the result is <result>

    Examples:
      | prices              | result                                     |
      | C 0.0000            | quarantine with reason "non-positive price" |
      | L -0.0100           | quarantine with reason "non-positive price" |
      | all prices 0.0001   | no finding                                 |

  @TC-045 @unit @FR-025 @US3-AS2
  Scenario Outline: Invalid OHLC values
    # Fails when only high < low is checked, the open is ignored, or equal values are rejected.
    Given a bar with O <o>, H <h>, L <l>, C <c>
    When I run the "invalid_ohlc" check
    Then the result is <result>

    Examples:
      | o  | h    | l    | c  | result                                      |
      | 10 | 12   | 9    | 11 | no finding                                  |
      | 10 | 10   | 10   | 10 | no finding                                  |
      | 10 | 10.5 | 9    | 11 | quarantine with reason "invalid OHLC values" |
      | 11 | 12   | 10.5 | 10 | quarantine with reason "invalid OHLC values" |
      | 10 | 9    | 11   | 10 | quarantine with reason "invalid OHLC values" |
      | 12 | 11.5 | 10   | 11 | quarantine with reason "invalid OHLC values" |
      | 9  | 12   | 9.5  | 11 | quarantine with reason "invalid OHLC values" |

  @TC-046 @unit @FR-025
  Scenario Outline: Negative volume and a bar on a closed day
    # Fails when volume 0 is rejected, or an early-close day counts as closed.
    Given the fake calendar has "2025-12-25" closed and "2025-12-24" as an early-close session
    And a daily bar <bar>
    When I run the "<check>" check
    Then the result is <result>

    Examples:
      | bar                   | check           | result                                      |
      | with V -1             | negative_volume | quarantine with reason "negative volume"     |
      | with V 0              | negative_volume | no finding                                  |
      | dated "2025-12-25"    | closed_day_bar  | quarantine with reason "bar on a closed day" |
      | dated "2025-12-24"    | closed_day_bar  | no finding                                  |

  @TC-153 @unit @FR-025 @EC-12
  Scenario Outline: A time stamp with no time zone is a finding
    # Fails when a naive time is guessed as UTC.
    Given an intraday bar that starts at "<start>"
    When I run the "missing_timezone" check
    Then the result is <result>

    Examples:
      | start                     | result                                                |
      | 2025-03-03T14:30:00       | one finding with reason "time stamp has no time zone" |
      | 2025-03-03T14:30:00+00:00 | no finding                                            |

  @TC-047 @unit @FR-025 @FR-025a @EC-1 @EC-4
  Scenario Outline: Large move — limits at +25% and -25%, and the base of the move
    # Fails when the limit uses ">=", only up moves count, a first bar fails, or any action hides any move.
    Given the previous close is <previous>
    And the new close is <new> with <context>
    When I run the "large_move" check
    Then the bar is <result>

    Examples:
      | previous         | new      | context                                  | result      |
      | 100.0000         | 125.0000 | no action                                | not flagged |
      | 100.0000         | 125.0100 | no action                                | flagged     |
      | 100.0000         | 74.9900  | no action                                | flagged     |
      | 100.0000         | 75.0000  | no action                                | not flagged |
      | 100.0000         | 25.0000  | a split 1/4 on that day                  | not flagged |
      | 100.0000         | 70.0000  | a special dividend 30.000000 on that day | not flagged |
      | 100.0000         | 20.0000  | a split 1/2 on that day                  | flagged     |
      | none (listing)   | 50.0000  | the first bar after a listing            | not flagged |
      | 100.0000 (2 sessions back, gap between) | 130.0000 | no action          | flagged     |
      | 100.0000 (last readable; the next bar, 1000.0000, is quarantined) | 101.0000 | no action | not flagged |

  @TC-048 @unit @FR-025a @FR-025b @FR-025c @US3-AS4 @US3-AS5
  Scenario Outline: The fallback source decides between confirm and quarantine
    # Fails when the tolerance uses the fallback close as base, "no data" counts as agreement, or only closes are compared.
    Given a flagged bar with primary close 130.0000 and primary previous close 100.0000
    And the fallback has <fallback>
    When I run the large-move confirmation
    Then the result is <result>

    Examples:
      | fallback                                       | result                                                         |
      | close 131.2000 and previous close 100.0000     | confirmed_large_move with note "large move confirmed by fallback source" |
      | close 131.3000 and previous close 100.0000     | confirmed_large_move (exactly 1.0% is inside)                  |
      | close 131.4000 and previous close 100.0000     | quarantine with reason "unexplained large move"                |
      | close 131.3100 and previous close 100.0000     | quarantine with reason "unexplained large move"                |
      | close 131.2000 and previous close 128.0000     | quarantine with reason "unexplained large move"                |
      | close 130.0000 and previous close 101.0000     | confirmed_large_move (previous close exactly 1.0% away is inside) |
      | close 130.0000 and previous close 101.0100     | quarantine with reason "unexplained large move"                |
      | no bar                                         | quarantine with reason "unexplained large move"                |
      | an unavailable source                          | quarantine with reason "unexplained large move"                |

  @TC-049 @unit @FR-026
  Scenario Outline: The large-move limit comes from configuration
    # Fails when 25 is hard-coded, or the check is turned off.
    Given "large_move_pct" is 40
    And the previous close is 100.0000 and the new close is <new>
    When I run the "large_move" check
    Then the bar is <result>

    Examples:
      | new      | result      |
      | 130.0000 | not flagged |
      | 141.0000 | flagged     |

  @TC-050 @unit @FR-007 @FR-025d
  Scenario Outline: The split ratio is checked against the fallback source
    # Fails when a wrong split ratio passes and corrupts all adjusted history.
    Given the primary has a split 1/4 with ex-date "2024-06-10"
    And the fallback has <fallback>
    When I run the action cross-check
    Then the result is <result>

    Examples:
      | fallback            | result                                                        |
      | splitFactor 4.0     | no finding                                                    |
      | splitFactor 2.0     | the action is quarantined with reason "split ratio mismatch"  |
      | no record           | a warning "split not confirmed by fallback source"            |
