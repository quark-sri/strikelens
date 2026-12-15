# Source: spec FR-005, FR-005a, FR-007, FR-028, FR-033, EC-3, EC-4, EC-5; research R4.
# Split notation: split_from/split_to. 1/4 is a 4-for-1 split.

@adjustment
Feature: Price adjustment
  The system keeps raw prices and adjusts them on read for splits, or for splits and dividends.
  Adjusted prices are exact decimals with 6 decimal places.

  @TC-030 @unit @FR-005 @US1-AS2
  Scenario: A 4-for-1 split adjusts past prices and volume
    # Fails when the factor applies on the ex-date, volume is not scaled, or floats are used.
    Given a split 1/4 with ex-date "2024-06-10"
    And a raw bar for "2024-06-07" with O 400.0000, H 404.0000, L 396.0000, C 400.0000, V 1000000
    And a raw bar for "2024-06-10" with C 100.5000, V 3000000
    When I adjust with "splits"
    Then the bar of "2024-06-07" is O 100.000000, H 101.000000, L 99.000000, C 100.000000, V 4000000
    And the bar of "2024-06-10" is C 100.500000, V 3000000
    And all prices are Decimal values
    And the raw bars did not change

  @TC-031 @unit @FR-005 @EC-3
  Scenario: A 1-for-10 reverse split raises past prices and lowers volume
    # Fails when the ratio is inverted for reverse splits.
    Given a reverse split 10/1 with ex-date "2025-02-03"
    And a raw bar for "2025-01-31" with C 2.0000, V 5000000
    When I adjust with "splits"
    Then the bar of "2025-01-31" is C 20.000000, V 500000

  @TC-032 @unit @FR-005 @US1-AS3
  Scenario Outline: A cash dividend uses the factor 1 - D / C_prev
    # Fails when the dividend changes volume, C_prev comes from the ex-date, or "splits" includes dividends.
    Given a cash dividend 1.000000 with ex-date "2024-03-01"
    And raw bars "2024-02-28" C 100.0000 V 1000000, "2024-02-29" C 100.0000, "2024-03-01" C 98.0000
    When I adjust with "<adjustment>"
    Then the close of "2024-02-28" is <close_28>
    And the close of "2024-03-01" is <close_01>
    And the volume of "2024-02-28" is 1000000

    Examples:
      | adjustment           | close_28   | close_01  |
      | splits_and_dividends | 99.000000  | 98.000000 |
      | splits               | 100.000000 | 98.000000 |
      | raw                  | 100.0000   | 98.0000   |

  @TC-033 @unit @FR-005 @FR-007 @EC-4
  Scenario: A special dividend larger than 10% uses the same factor
    # Fails when special dividends are skipped or treated as a split.
    Given a special dividend 15.000000 with ex-date "2024-05-01" and C_prev 100.0000
    And a raw bar before the ex-date with C 100.0000
    When I adjust with "splits_and_dividends"
    Then that close is 85.000000

  @TC-034 @unit @FR-033
  Scenario Outline: An action counts only when it is known and its ex-date session has opened
    # Fails when an announced future dividend leaks into past answers, or the known_at limit is "<".
    Given a cash dividend 1.000000 with ex-date "2024-03-01" known at "<known_at>"
    And the ex-date session opens at "2024-03-01T14:30:00Z"
    And raw bars "2024-02-28" C 100.0000 retrieved "2024-02-28T22:00:00Z" and "2024-02-29" C 100.0000 retrieved "2024-02-29T22:00:00Z"
    When I adjust the bar of "2024-02-28" with "splits_and_dividends" as of "<as_of>"
    Then its close is <close>

    Examples:
      | known_at             | as_of                | close      |
      | 2024-02-29T23:00:00Z | 2024-02-29T22:59:59Z | 100.000000 |
      | 2024-02-29T23:00:00Z | 2024-02-29T23:00:00Z | 100.000000 |
      | 2024-02-29T23:00:00Z | 2024-03-01T14:29:59Z | 100.000000 |
      | 2024-02-29T23:00:00Z | 2024-03-01T14:30:00Z | 99.000000  |
      | 2024-03-04T21:00:00Z | 2024-03-04T20:59:59Z | 100.000000 |
      | 2024-03-04T21:00:00Z | 2024-03-04T21:00:00Z | 99.000000  |

  @TC-035 @unit @FR-005
  Scenario Outline: A split and a dividend combine in the right order
    # Fails when a factor applies on or after its ex-date, or factors do not multiply.
    Given a cash dividend 0.500000 with ex-date "2024-03-01" and C_prev 50.0000
    And a split 1/2 with ex-date "2024-06-03"
    And raw closes "2024-02-28" 50.0000, "2024-04-01" 60.0000, "2024-06-03" 31.0000
    When I adjust with "<adjustment>"
    Then the closes are <closes>

    Examples:
      | adjustment           | closes                           |
      | splits_and_dividends | 24.750000, 30.000000, 31.000000  |
      | splits               | 25.000000, 30.000000, 31.000000  |

  @TC-036 @unit @FR-005a @FR-006
  Scenario Outline: Adjusted prices round to 6 decimals, half to even
    # Fails when values keep full precision, round to 4 places, use float, or round half up.
    Given a split <split> with an ex-date after a raw bar with C <raw>
    When I adjust with "splits"
    Then the close is <adjusted>

    Examples:
      | split | raw     | adjusted |
      | 1/3   | 10.0000 | 3.333333 |
      | 1/3   | 10.0001 | 3.333367 |
      | 1/8   | 10.0001 | 1.250012 |

  @TC-037 @unit @FR-005
  Scenario: Adjustment properties hold for random inputs
    # Fails when the function changes its input, adjusts bars after all actions, or uses a wrong factor product.
    Given generated bars with prices from 0.0001 to 10000.0000 and up to 5 splits and dividends, with a fixed seed
    When I adjust with each adjustment
    Then the raw input did not change
    And each bar on or after the last ex-date equals its raw bar
    And "splits" results do not depend on dividends
    And each adjusted price is within 0.0000005 of the raw price times the cumulative factor

  @TC-038 @unit @FR-005 @EC-5
  Scenario: A spin-off with no factor does not change prices
    # Fails when a missing factor is read as zero or one in a wrong formula.
    Given a spin-off with ex-date "2024-07-01" and no ratio or amount
    And a raw bar before the ex-date with C 80.0000
    When I adjust with "splits_and_dividends"
    Then that close is 80.000000

  @TC-152 @unit @FR-007 @EC-5
  Scenario Outline: A spin-off with no factor needs review
    # Fails when a spin-off with no factor is used or dropped silently.
    Given a corporate action: <action>
    When I run the action review check
    Then needs_review is <review>
    And the findings are <findings>

    Examples:
      | action                               | review | findings                                       |
      | spin-off with no ratio and no amount | true   | one warning "corporate action needs review"    |
      | spin-off with a ratio                | false  | none                                           |
      | cash dividend                        | false  | none                                           |

  @TC-162 @unit @FR-028 @FR-028a @FR-005
  Scenario: A quarantined corporate action is not used and not returned
    # Fails when a split with a wrong ratio still changes adjusted history.
    Given a raw bar for "2024-06-07" with C 400.0000
    And a split 1/4 with ex-date "2024-06-10" that is quarantined
    When I adjust with "splits"
    Then the close of "2024-06-07" is 400.000000
    And the actions given to a reader do not include the split
    And the result has a "QUARANTINED_ACTION" notice that names AAA and "2024-06-10"
