# Source: spec US6, FR-032 to FR-035b, Terms "Credit-stress ratio", "Default limits"; research R4.

@posture
Feature: Cross-asset signals and the risk posture
  The system follows the dollar, bonds, gold, oil and the credit-stress ratio, and gives a
  risk posture from votes.

  @TC-040 @unit @FR-032 @US6-AS1
  Scenario: Each asset has a trend state and a change for each period
    # Fails when the change uses the wrong period or the asset uses a different trend rule.
    Given GLD closes 110 on the data date, 100 21 sessions before and 88 63 sessions before
    And GLD meets the uptrend rule
    When the cross-asset view runs
    Then GLD has the trend state "uptrend", the 21-session change 10.0% and the 63-session change 25.0%

  @TC-041 @unit @FR-032a
  Scenario: The credit-stress ratio is HYG divided by IEF
    # Fails when the ratio is inverted, so rising stress shows as falling.
    Given HYG closes 80.00 and IEF closes 100.00 on the data date
    And the ratio series meets the downtrend rule
    When the cross-asset view runs
    Then the credit-stress ratio is 0.8 within 1e-9 and its trend state is "downtrend"

  @TC-042 @unit @FR-032 @assumption-cross-asset
  Scenario: Oil from a macro series shows the date of its value
    # Fails when an older macro value looks like a value of the data date.
    Given oil uses the series DCOILWTICO and its last value is 71.20 on "2026-03-09"
    When the cross-asset view runs for "2026-03-10"
    Then oil is 71.20 with the value date "2026-03-09"

  @TC-043 @unit @FR-033 @proposal-Q14
  Scenario Outline: Each input votes by the default limits
    # Fails when a limit is inclusive, or a vote has the wrong sign.
    Given the input "<input>" has the value <value>
    When the votes are counted
    Then the vote of "<input>" is <vote>

    Examples:
      | input              | value         | vote |
      | trend state        | uptrend       | 1    |
      | trend state        | sideways      | 0    |
      | trend state        | downtrend     | -1   |
      | volatility state   | low           | 1    |
      | volatility state   | normal        | 0    |
      | volatility state   | high          | -1   |
      | breadth above 200  | 60.1          | 1    |
      | breadth above 200  | 60.0          | 0    |
      | breadth above 200  | 40.0          | 0    |
      | breadth above 200  | 39.9          | -1   |
      | credit-stress trend| uptrend       | 1    |
      | credit-stress trend| downtrend     | -1   |
      | VIX term structure | contango      | 1    |
      | VIX term structure | backwardation | -1   |

  @TC-044 @unit @FR-033 @US6-AS2 @US6-AS4
  Scenario Outline: The posture comes from the vote total
    # Fails when a limit is exclusive, or "neutral" is not the band between.
    Given 5 inputs with a vote total of <total>
    When the posture is given
    Then the posture is "<posture>"

    Examples:
      | total | posture  |
      | 3     | risk_on  |
      | 2     | risk_on  |
      | 1     | neutral  |
      | -1    | neutral  |
      | -2    | risk_off |

  @TC-045 @unit @FR-035 @US6-AS3
  Scenario Outline: The posture needs at least 3 inputs
    # Fails when missing inputs count as 0 votes, or the minimum is exclusive.
    Given <available> of the 5 inputs are available with a total of <total>
    When the posture is given
    Then the posture is "<posture>" and the missing inputs are named

    Examples:
      | available | total | posture       |
      | 3         | 2     | risk_on       |
      | 2         | 2     | not_available |

  @TC-046 @unit @FR-035a @FR-035 @US6-AS5
  Scenario Outline: Incomplete breadth does not vote and does not count as an input
    # Fails when an incomplete breadth result changes the posture or counts toward the minimum of 3.
    Given the breadth of SP500 is "incomplete" with 70% above the 200-session average
    And <others> other inputs are available with a total of <total>
    When the posture is given
    Then the breadth input has "no_vote" with the reason "incomplete"
    And the posture is "<posture>"

    Examples:
      | others | total | posture       |
      | 3      | 2     | risk_on       |
      | 2      | 2     | not_available |

  @TC-047 @unit @FR-034 @FR-005
  Scenario: The posture result lists each input, its value and its vote
    # Fails when the owner cannot see why the posture is what it is.
    Given the trend "uptrend", volatility "normal", breadth 65.0, credit-stress "downtrend" and term structure "contango"
    When the posture is given
    Then the posture is "risk_on" with total 2
    And the votes are trend +1, volatility 0, breadth +1, credit-stress -1, term structure +1
