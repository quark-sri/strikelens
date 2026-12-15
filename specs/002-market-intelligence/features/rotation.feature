# Source: spec US4, FR-020 to FR-024, Terms "RS", "RS score", "RS momentum", "Rotation quadrant",
# "Default limits"; research R4, R6.

@rotation
Feature: Sector and industry rotation
  The system ranks sectors and industries by RS score and gives each a quadrant.

  @TC-030 @unit @FR-020
  Scenario Outline: RS is the ratio of price relatives
    # Fails when RS is r_symbol / r_benchmark, which breaks when the benchmark return is negative or 0.
    Given the symbol return is <sym> and the benchmark return is <bench> over one period
    When I compute RS
    Then RS is <rs> within 0.000001

    Examples:
      | sym   | bench | rs       |
      | 0.10  | 0.05  | 1.047619 |
      | -0.05 | -0.10 | 1.055556 |
      | 0.00  | 0.00  | 1.000000 |
      | -0.10 | 0.00  | 0.900000 |

  @TC-031 @unit @FR-021 @US4-AS1
  Scenario: The RS score is the weighted mean over the periods
    # Fails when the weights are not used or are applied to the wrong period.
    Given RS 1.10 for 21 sessions, 1.00 for 63, 0.90 for 126 and 1.00 for 252
    When I compute the RS score with the default weights
    Then the RS score is 1.02 within 0.000001

  @TC-032 @unit @FR-023 @US4-AS3
  Scenario: A period with too little history is left out and the weights are scaled
    # Fails when a missing period counts as 0 or as 1, or the weights are not scaled to 1.
    Given RS 1.10 for 21 sessions, 1.00 for 63 and 0.90 for 126, and only 200 sessions of history
    When I compute the RS score with the default weights
    Then the weights used are 0.50, 0.25 and 0.25
    And the RS score is 1.025 within 0.000001
    And the periods left out are "252" with the notice "PERIOD_LEFT_OUT"

  @TC-033 @unit @FR-022 @US4-AS2
  Scenario Outline: The quadrant comes from the RS score and the RS momentum
    # Fails when a boundary value goes to the wrong side, or two quadrants are swapped.
    Given the RS score is <score> and the RS momentum is <momentum>
    When I assign the quadrant
    Then the quadrant is "<quadrant>"

    Examples:
      | score | momentum | quadrant  |
      | 1.05  | 0.01     | leading   |
      | 1.05  | -0.01    | weakening |
      | 0.95  | -0.01    | lagging   |
      | 0.95  | 0.01     | improving |
      | 1.00  | 0.00     | leading   |
      | 0.999 | 0.00     | improving |
      | 1.00  | -0.0001  | weakening |

  @TC-034 @unit @FR-021 @FR-022 @proposal-Q1
  Scenario: Ranks and rank changes
    # Fails when rank 1 is the lowest score, the change has the wrong sign, or a tie is not stable.
    Given the RS scores XLK 1.08, XLU 1.02, XLF 1.02, XLB 0.99 and XLE 0.97 today, in this input order
    And the ranks 5 sessions before were XLE 1, XLF 2, XLB 3, XLK 4, and XLU had no rank
    When I rank the sectors
    Then the ranks are XLK 1, XLF 2, XLU 3, XLB 4, XLE 5
    And the rank changes are XLK +3, XLF 0, XLB -1, XLE -4, XLU none

  @TC-035 @unit @FR-021a
  Scenario: The RS momentum is the score minus the score 10 sessions before
    # Fails when the momentum uses a different period or the wrong sign.
    Given the RS score is 1.03 today and 1.05 ten sessions before
    When I compute the RS momentum
    Then the RS momentum is -0.02 within 0.000001

  @TC-036 @unit @FR-021 @FR-024
  Scenario: Sectors and industries are ranked in separate lists
    # Fails when industries and sectors share one rank list.
    Given the sectors XLK 1.05 and XLE 0.95 and the industries SMH 1.10 and KRE 0.90 from the configuration
    When I rank the groups
    Then the sector ranks are XLK 1 and XLE 2, and the industry ranks are SMH 1 and KRE 2

  @TC-037 @unit @FR-005 @US4-AS4
  Scenario: A rank shows the RS of each period and the weight of each period
    # Fails when a rank has no inputs, so the owner cannot check it.
    Given RS 1.10 for 21 sessions, 1.00 for 63, 0.90 for 126 and 1.00 for 252
    When I compute the rank of XLK
    Then the result shows the RS 21:1.10, 63:1.00, 126:0.90 and 252:1.00 with the weights 0.40, 0.20, 0.20 and 0.20

  @TC-038 @unit @FR-023 @proposal-Q16
  Scenario Outline: A symbol with fewer than 22 sessions has no RS score and no rank
    # Fails when an empty set of periods gives a score of 0 or a division error, or the limit is off by one.
    Given a sector with <sessions> closes whose last close is 5% above the close 21 sessions before, and a flat benchmark
    When I rank the sectors
    Then the result is <result>

    Examples:
      | sessions | result                                                                    |
      | 21       | no RS score, no rank and the notice "PERIOD_LEFT_OUT" for all periods      |
      | 22       | the RS score 1.05 from the 21-session period with the weight 1.0           |

  @TC-039 @unit @FR-021a @proposal-Q16
  Scenario: The RS momentum uses the stored score of 10 sessions before as it was
    # Fails when the earlier score is computed again with today's weights.
    Given 10 sessions before, the RS was 1.04 for 21, 63 and 126 sessions, the 252-session period was left out, and the stored score was 1.04
    And with today's history, the 252-session RS of that date would be 1.00, which gives a recomputed score of 1.032
    And the RS score today is 1.06 with all periods
    When I compute the RS momentum
    Then the RS momentum is 0.02 within 0.000001
