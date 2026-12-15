# Source: spec US7, FR-036 to FR-038, FR-037a, FR-037b, edge cases; research R8, R9;
# contracts/source-ports.md.

@sentiment
Feature: Sentiment
  The system tracks the VIX term structure and the put/call ratio.

  @TC-050 @unit @FR-036 @US7-AS1 @proposal-Q2
  Scenario Outline: The term structure compares the 30-day VIX with the 3-month VIX
    # Fails when the states are swapped, or the ratio is inverted.
    Given the 30-day VIX is <vix> and the 3-month VIX is <vix3m>
    When the sentiment view runs
    Then the term structure is "<state>" and the ratio is <ratio> within 0.000001

    Examples:
      | vix | vix3m | state         | ratio    |
      | 20  | 22    | contango      | 0.909091 |
      | 25  | 22    | backwardation | 1.136364 |
      | 22  | 22    | contango      | 1.000000 |

  @TC-051 @unit @FR-036 @EC-vix-missing @proposal-Q9
  Scenario Outline: A missing VIX index is named and the term structure uses the available pair
    # Fails when one missing index stops the sentiment view, or the wrong pair is compared.
    Given the VIX values 9D <v9d>, 30D 20, 3M <v3m> and 6M <v6m>
    When the sentiment view runs
    Then the term structure is "<state>" with the ratio <ratio> and the missing indexes "<missing>"
    And the posture input "VIX term structure" is <posture_input>

    Examples:
      | v9d     | v3m     | v6m     | state         | ratio    | missing    | posture_input      |
      | missing | 22      | 24      | contango      | 0.909091 | VIX9D      | a vote of +1       |
      | 18      | missing | 25      | contango      | 0.800000 | VIX3M      | a vote of +1       |
      | 18      | missing | missing | not_available | none     | VIX3M,VIX6M | missing and named |

  @TC-052 @unit @FR-037 @FR-038 @US7-AS2 @US7-AS3
  Scenario Outline: Extreme put/call values are flagged by percentile
    # Fails when the limits are inclusive or the flags are swapped.
    Given the put/call percentile is <pct> with 252 sessions of history
    When the sentiment view runs
    Then the flag is "<flag>"

    Examples:
      | pct  | flag          |
      | 90.1 | extreme fear  |
      | 90   | none          |
      | 10   | none          |
      | 9.9  | extreme greed |

  @TC-053 @unit @FR-037 @FR-037a @US7-AS4
  Scenario Outline: The percentile and the flag need 126 sessions of history
    # Fails when a short window gives a percentile or an extreme flag, or the moving average has the wrong length.
    Given a put/call series with <history> sessions whose last 10 values are 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3 and 1.5
    And 1.5 is the only value of 1.5 or higher in the series
    When the sentiment view runs
    Then the value is 1.5 and the 10-session average is 0.96 within 0.000001
    And the percentile is <pct>, the flag is "<flag>" and the notice "SHORT_HISTORY" is <notice>

    Examples:
      | history | pct         | flag         | notice  |
      | 125     | none        | none         | present |
      | 126     | 99.2 ± 0.1  | extreme fear | absent  |

  @TC-054 @integration @FR-037b @proposal-Q3
  Scenario: The history build continues when sentiment data is missing
    # Fails when missing put/call data stops the history build or the regime.
    Given put/call values exist only from "2019-10-04" back
    When the history build runs to "2021-01-04"
    Then the snapshots after "2019-10-04" have no put/call result and have a regime

  @TC-055 @api @FR-036 @FR-051 @source-ports
  Scenario: The Cboe VIX adapter reads the recorded history file
    # Fails when the date format or the column is wrong, or a bad row stops the read.
    Given a recorded "VIX3M_History.csv" with 3 good rows and 1 row with a bad close
    When the adapter reads the history of "VIX3M"
    Then it gives 3 closes with dates from the "MM/DD/YYYY" format and the CLOSE column
    And the bad row is logged and left out

  @TC-056 @api @FR-037 @source-ports
  Scenario Outline: The put/call file import stores all rows or none
    # Fails when a bad row is stored, or the import stores half a file.
    Given a put/call CSV with <rows>
    When I run "strikelens intel sources refresh --putcall <tmp>/pc.csv"
    Then <result>

    Examples:
      | rows                            | result                                                       |
      | 3 good rows                     | 3 values are stored with the source "pc.csv"                 |
      | 2 good rows and a bad row 3     | nothing is stored and the error names line 3, exit code 2    |

  @TC-057 @unit @FR-036 @FR-038 @proposal-Q13
  Scenario Outline: The VIX percentile uses a window of 252 sessions and can be extreme
    # Fails when the sentiment view uses the 756-session regime window or all values.
    Given 300 VIX values: the first 48 are 5, the next 251 are <middle> and the last is <last>
    When the sentiment view runs
    Then the VIX percentile is <pct> within 0.1 and the flag is "<flag>"

    Examples:
      | middle | last | pct  | flag          |
      | 20     | 15   | 0.0  | extreme greed |
      | 10     | 15   | 99.6 | extreme fear  |
