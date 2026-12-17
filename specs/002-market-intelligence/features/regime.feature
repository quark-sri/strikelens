# Source: spec US1, FR-005, FR-007a, FR-008 to FR-012, "Default limits"; research R2, R4.
# Unit cases give the measure inputs directly. Default limits unless the case sets them.

@regime
Feature: Market regime
  The system classifies the trend state and the volatility state of the benchmark, with a
  confirmation rule, and shows the reasons.

  @TC-001 @unit @FR-008 @US1-AS1 @US1-AS6 @US1-AS7
  Scenario Outline: The trend rule is a decision table on close, averages and slope
    # Fails when ">" becomes ">=", a flat 200-session average counts as rising, or one condition is skipped.
    Given the benchmark close is <close>, the 50-session average is <sma50> and the 200-session average is <sma200>
    And the 200-session average 20 sessions before was <sma200_prev>
    When the trend rule runs
    Then the raw trend state is "<state>"

    Examples:
      | close | sma50 | sma200 | sma200_prev | state     |
      | 105   | 102   | 100    | 98          | uptrend   |
      | 95    | 97    | 100    | 102         | downtrend |
      | 105   | 102   | 100    | 100         | sideways  |
      | 105   | 100   | 100    | 98          | sideways  |
      | 95    | 101   | 100    | 102         | sideways  |
      | 95    | 100   | 100    | 102         | sideways  |
      | 100   | 102   | 100    | 98          | sideways  |
      | 105   | 99    | 100    | 98          | sideways  |
      | 95    | 97    | 100    | 100         | sideways  |
      | 100   | 97    | 100    | 102         | sideways  |

  @TC-002 @unit @FR-005 @US1-AS1
  Scenario: The trend result lists each rule with its value and limit
    # Fails when the reasons are missing, or show a rule without its value.
    Given the benchmark close is 105, the 50-session average is 102 and the 200-session average is 100
    And the 200-session average 20 sessions before was 98
    When the trend rule runs
    Then the reasons are "close_above_sma200" 105 vs 100 passed, "sma50_above_sma200" 102 vs 100 passed, "sma200_rising" 2 vs 0 passed

  @TC-003 @unit @FR-008 @research-R4
  Scenario Outline: A simple moving average needs N closes
    # Fails when the average uses fewer closes than N, or leaves out the data date.
    Given the closes <closes> ending on the data date
    When I take the <n>-session average
    Then the average is <result>

    Examples:
      | closes         | n | result |
      | 10,11,12,13,14 | 3 | 13.0   |
      | 13,14          | 3 | none   |

  @TC-004 @unit @FR-009 @research-R4
  Scenario: Realized volatility is the annualized sample deviation of 20 log returns
    # Fails when ddof 0 is used, simple returns are used, or the factor is not the square root of 252.
    Given 21 closes that go up 10% and down by the same factor in turn
    When I take the 20-session realized volatility
    Then the value is 1.5523 within 0.0001
    # Simple returns give 1.5547 and ddof 0 gives 1.5130, so both faults fail the case.

  @TC-005 @unit @FR-009 @research-R4
  Scenario Outline: The percentile counts the values that are lower than today's value
    # Fails when equal values count as lower, or the data date is left out of the window.
    Given the window values <window> where the last value is the data date
    When I take the percentile
    Then the percentile is <pct>

    Examples:
      | window      | pct |
      | 10,20,40,30 | 50  |
      | 30,30,30,30 | 0   |
      | 10,20,30,40 | 75  |

  @TC-006 @unit @FR-009 @US1-AS2 @US1-AS8
  Scenario Outline: The volatility state uses the 25th and 75th percentile limits
    # Fails when a limit is excluded from "normal", or the limits are swapped.
    Given the realized volatility percentile is <pct> and no VIX is used
    When the volatility rule runs
    Then the raw volatility state is "<state>"

    Examples:
      | pct  | state  |
      | 24.9 | low    |
      | 25   | normal |
      | 75   | normal |
      | 75.1 | high   |

  @TC-007 @unit @FR-009a
  Scenario Outline: With the VIX, the volatility state is the higher of the two states
    # Fails when the VIX replaces realized volatility, or the lower state wins.
    Given the realized volatility percentile is <rv_pct> and the VIX percentile is <vix_pct>
    When the volatility rule runs
    Then the raw volatility state is "<state>"

    Examples:
      | rv_pct | vix_pct | state  |
      | 10     | 90      | high   |
      | 50     | 10      | normal |
      | 10     | 20      | low    |

  @TC-008 @unit @FR-009b @US1-AS5
  Scenario: A missing VIX value gives the realized-volatility state and a notice
    # Fails when a missing VIX stops the regime or is treated as 0.
    Given the realized volatility percentile is 80 and no VIX value for the data date
    When the volatility rule runs
    Then the raw volatility state is "high"
    And the result has the notice "VIX_NOT_AVAILABLE"

  @TC-009 @unit @FR-009a
  Scenario: The VIX is not used when the configuration turns it off
    # Fails when the "Where" condition of FR-009a is ignored.
    Given "use_vix" is false, the realized volatility percentile is 10 and the VIX percentile is 90
    When the volatility rule runs
    Then the raw volatility state is "low"

  @TC-010 @unit @FR-010 @FR-011 @US1-AS3
  Scenario Outline: The confirmation rule needs 3 sessions
    # Fails when a state is confirmed early, the count does not reset, or a change is not recorded.
    Given the confirmed trend state is "uptrend"
    When the raw trend states of the next sessions are <raw>
    Then the confirmed trend state is "<confirmed>", the pending state is "<pending>" with count <count>
    And the count of recorded regime changes is <changes>

    Examples:
      | raw                         | confirmed | pending  | count | changes |
      | sideways                    | uptrend   | sideways | 1     | 0       |
      | sideways,sideways           | uptrend   | sideways | 2     | 0       |
      | sideways,sideways,sideways  | sideways  | none     | 0     | 1       |
      | sideways,uptrend            | uptrend   | none     | 0     | 0       |
      | sideways,downtrend          | uptrend   | downtrend| 1     | 0       |

  @TC-011 @unit @FR-010a
  Scenario: A stale session does not change the pending count
    # Fails when a stale session adds to the count or resets it.
    Given the confirmed trend state is "uptrend" and the pending state is "sideways" with count 2
    When the next session is stale
    Then the pending state is "sideways" with count 2

  @TC-012 @unit @FR-011 @US1 @proposal-Q5
  Scenario: A regime change records the old regime, the new regime, the date and the reasons
    # Fails when the change has no reasons or the wrong date.
    Given the confirmed regime is "uptrend, low" and the raw trend is "sideways" for 3 sessions ending "2026-03-12"
    When the regime runs for "2026-03-12"
    Then a regime change is recorded with old "uptrend, low", new "sideways, low", date "2026-03-12" and the reasons of the trend rule
    And the regime start date is "2026-03-12"

  @TC-013 @unit @FR-012 @US1-AS4
  Scenario Outline: A bad benchmark bar keeps the last regime and marks it stale
    # Fails when the regime is classified from a stale, missing or quarantined bar.
    # A missing bar gives STALE_DATA by the spec 001 rule FR-032b (last readable session before the data date).
    Given the last regime is "uptrend, normal" with data date "2026-03-09"
    And the benchmark bar of "2026-03-10" is <problem>
    When the regime runs for "2026-03-10"
    Then the regime is "uptrend, normal" with the flag "stale" and the last data date "2026-03-09"
    And the result has the notice "<notice>"

    Examples:
      | problem     | notice          |
      | stale       | STALE_DATA      |
      | quarantined | QUARANTINED_GAP |
      | missing     | STALE_DATA      |

  @TC-014 @integration @FR-010a @SC-005
  Scenario: The daily regime is a replay and does not depend on the stored earlier snapshot
    # Fails when the daily run reads the pending count from the previous stored row.
    Given a store with snapshots for 30 sessions where the replay gives "uptrend" with pending "sideways" count 2 on session 29
    And the stored regime row of session 29 is changed to pending "sideways" count 0
    And the raw trend state of session 30 is "sideways"
    When the daily analysis runs for session 30 with new inputs
    Then the confirmed trend state of session 30 is "sideways" and a regime change is recorded on session 30

  @TC-015 @unit @FR-007a @research-R2 @EC-benchmark-split
  Scenario Outline: A scale factor on all closes up to the data date does not change a measure
    # Fails when a measure uses absolute price levels, so a split after the data date moves past results.
    # One test: a hypothesis property (derandomized, fixed max_examples) with one @example for each row.
    Given a close series of 300 sessions that is at least 1% away from each limit of the measure
    And the same series with all closes up to the data date multiplied by a factor from 2 to 10
    When I run the "<measure>" measure on both series at the data date
    Then the numeric results agree within a relative tolerance of 1e-9 and the states are the same

    Examples:
      | measure              |
      | trend                |
      | volatility           |
      | new high and new low |
      | advance and decline  |
      | RS                   |

  @TC-016 @unit @FR-009 @proposal-Q3
  Scenario Outline: The volatility percentile has the short-history notice until its window is full
    # Fails when the notice is always on, or never on.
    Given <count> realized volatility values up to the data date
    When the volatility rule runs
    Then a volatility state is given and the notice "SHORT_HISTORY" is <notice>

    Examples:
      | count | notice  |
      | 755   | present |
      | 756   | absent  |

  @TC-017 @unit @FR-010 @FR-011
  Scenario Outline: The volatility state has its own confirmation, also at the same time as the trend
    # Fails when the volatility state changes at once, or one machine resets the other.
    Given the confirmed regime is "uptrend, normal"
    When the raw states of the next sessions are <raw>
    Then the confirmed regime is "<confirmed>"
    And the trend pending count is <trend_count> and the volatility pending count is <vol_count>
    And the count of recorded regime changes is <changes>

    Examples:
      | raw                                                              | confirmed         | trend_count | vol_count | changes |
      | uptrend/high, uptrend/high                                       | uptrend, normal   | 0           | 2         | 0       |
      | uptrend/high, uptrend/high, uptrend/high                         | uptrend, high     | 0           | 0         | 1       |
      | sideways/high, sideways/high                                     | uptrend, normal   | 2           | 2         | 0       |
      | sideways/high, sideways/high, sideways/high                      | sideways, high    | 0           | 0         | 1       |

  @TC-018 @unit @FR-010a @proposal-Q11
  Scenario: The first state after the warm-up is confirmed at once
    # Fails when the first regime stays "pending" with no confirmed state.
    Given the warm-up ends and the first raw regime is "sideways, normal"
    When the replay runs for the first session after the warm-up
    Then the confirmed regime is "sideways, normal" with no pending state and no regime change

  @TC-019 @unit @FR-009a @proposal-Q12
  Scenario: The VIX percentile in the regime uses a window of 756 sessions
    # Fails when the regime uses the 252-session sentiment window for the VIX.
    Given 800 VIX values: the first 44 are 30, the next 504 are 5, the next 251 are 20 and the last is 15
    When the volatility rule runs
    Then the VIX percentile is 66.7 within 0.1
