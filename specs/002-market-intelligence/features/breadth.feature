# Source: spec US2, FR-007a, FR-013 to FR-019, Terms "Advancing", "New high", "Default limits";
# research R4, R5. Closes are split-adjusted.

@breadth
Feature: Market breadth
  The system measures breadth over the point-in-time members of each breadth index.

  @TC-020 @unit @FR-013 @FR-013a @US2-AS1 @US2-AS6 @SC-004
  Scenario: Members are counted once as advancing, declining or unchanged
    # Fails when a member with no bar or no previous close is counted, or equal closes count as advancing.
    Given the members AAA, BBB, CCC, DDD and EEE on "2026-03-10"
    And the closes of "2026-03-09" and "2026-03-10" are:
      | member | previous | data date |
      | AAA    | 10.00    | 11.00     |
      | BBB    | 10.00    | 9.00      |
      | CCC    | 10.00    | 10.00     |
      | DDD    | 10.00    | none      |
      | EEE    | none     | 12.00     |
    When the breadth measures run for "2026-03-10"
    Then advancing is 1, declining is 1 and unchanged is 1
    And left out with no previous close is 1, left out with no bar on the data date is 1, and left out in total is 2
    And members is 5 and covered is 4

  @TC-021 @unit @FR-014 @US2-AS2
  Scenario: A stock that joined the index later is not counted
    # Fails when breadth uses today's member list instead of the list on the data date.
    Given the fake spec 001 reader has the SP500 members AAA and BBB on "2026-03-10", and FFF joins on "2026-03-11"
    And AAA closes 10.00 then 11.00, BBB closes 10.00 then 9.00, and FFF closes 20.00 then 22.00 on "2026-03-09" and "2026-03-10"
    When the breadth measures run for SP500 on "2026-03-10"
    Then members is 2, advancing is 1, declining is 1 and unchanged is 0

  @TC-022 @unit @FR-015
  Scenario: The advance-decline line is the sum of daily net counts from the base date
    # Fails when the line starts from a wrong base or adds advancing only.
    Given the daily net counts +3, -1 and +2 from the first session after the warm-up
    When I build the advance-decline line
    Then its values are 3, 2 and 4

  @TC-023 @integration @FR-015 @FR-050a
  Scenario: A missing date is filled before the advance-decline line is summed
    # Fails when a hole in the stored net counts makes the line jump.
    Given stored breadth for sessions 1 to 10 except session 6
    When the daily analysis runs for session 11
    Then session 6 has a breadth result
    And the line of session 11 equals the sum of the net counts of sessions 1 to 11

  @TC-024 @unit @FR-016 @US2-AS3 @SC-004
  Scenario: A member with too little history is left out of that average only
    # Fails when the member is left out of all measures, the left-out count is missing, or "equal" counts as "above".
    Given 4 members AAA, BBB, CCC and DDD with closes above all their averages
    And CCC closes exactly at its 20-session average
    And DDD has 150 sessions of history
    When the breadth measures run
    Then the percent above the 20-session average is 75 with 0 left out
    And the percent above the 50-session average is 100 with 0 left out
    And the percent above the 200-session average is 100 with 1 left out

  @TC-025 @unit @FR-017 @US2-AS5 @proposal-Q4
  Scenario Outline: New highs and new lows use the closes of the previous 252 sessions
    # Fails when an equal close counts as a new high, the data date is in its own window, or short history counts.
    Given a member with <history> previous sessions, the highest previous close 50.00 and the lowest previous close 30.00
    And its close on the data date is <close>
    When the breadth measures run
    Then the member is "<result>"

    Examples:
      | history | close | result         |
      | 252     | 50.01 | new high       |
      | 252     | 50.00 | neither        |
      | 252     | 29.99 | new low        |
      | 252     | 30.00 | neither        |
      | 251     | 50.01 | left out       |

  @TC-026 @unit @FR-018 @US2-AS4
  Scenario Outline: Breadth is incomplete below 95% coverage
    # Fails when the limit is exclusive or the coverage is not shown.
    Given 1000 members and <covered> members with a clean bar on the data date
    When the breadth measures run
    Then the coverage ratio is <coverage> and incomplete is <incomplete>

    Examples:
      | covered | coverage | incomplete |
      | 950     | 0.950    | false      |
      | 949     | 0.949    | true       |

  @TC-027 @unit @FR-019 @US2-AS7 @US8-AS3
  Scenario Outline: Breadth has the survivorship warning only when history is not complete
    # Fails when only the membership date is checked, missing member bars are ignored, or the warning is always on.
    Given the fake spec 001 reader with <case>
    When the breadth measures run for SP500 on "2018-05-01"
    Then the notice "SURVIVORSHIP_BIAS" is <notice> and the coverage ratio is <coverage>

    Examples:
      | case                                                                          | notice  | coverage |
      | a date before the first date of full SP500 membership history, all bars       | present | 1.000    |
      | full membership history, and 12 of 500 members with no bars from any source   | present | 0.976    |
      | full membership history and all 500 members with bars                         | absent  | 1.000    |

  @TC-028 @unit @FR-007a @research-R2 @EC-benchmark-split
  Scenario: All price reads ask spec 001 for split-adjusted bars
    # Fails when a read uses raw or dividend-adjusted prices.
    Given a fake spec 001 reader that records each request
    When the daily analysis runs
    Then each daily bar request has the adjustment "splits"

  @TC-029 @unit @FR-018 @EC-all-unchanged
  Scenario: A stale vendor feed makes breadth incomplete
    # Fails when stale bars count as clean, so breadth shows "all unchanged" as a real market.
    Given 500 members whose bars of the data date all have the spec 001 notice "STALE_DATA"
    When the breadth measures run
    Then the coverage ratio is 0.000 and incomplete is true
    And advancing, declining and unchanged are 0
