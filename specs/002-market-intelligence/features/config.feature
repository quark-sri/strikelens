# Source: spec FR-002, FR-024, "Default limits"; contracts/config.md; constitution III.

@config
Feature: Configuration
  The system reads all limits from configuration and stops on a bad value.

  @TC-140 @unit @FR-002 @FR-024 @constitution-III
  Scenario Outline: A bad value stops the load with the file, the field and the reason
    # Fails when a bad value loads, or the message does not name the field.
    Given the example configuration text in memory with <change>
    When I parse the configuration
    Then the load fails with "<field>" in the message

    Examples:
      | change                                             | field                     |
      | the industry "ZZZZ" that is not in the universe    | industries                |
      | rotation weights that sum to 0.99                  | rotation.periods          |
      | vol_low_pct 75 and vol_high_pct 75                 | regime.vol_low_pct        |
      | the release time "8:30"                            | macro.series.4.release_time |
      | oil with both "etf" and "series"                   | cross_asset.oil           |
      | the window "high_low_window" 0                     | breadth.high_low_window   |
      | risk_on_total 0                                    | posture.risk_on_total     |
      | risk_off_total 0                                   | posture.risk_off_total    |
      | min_inputs 0                                       | posture.min_inputs        |
      | min_inputs 6                                       | posture.min_inputs        |
      | a rotation weight of 0                             | rotation.periods          |
      | rotation weights that sum to 1.000000002           | rotation.periods          |
      | greed_pct 90 and fear_pct 90                       | sentiment.greed_pct       |
      | dollar with the series "XYZ" that is not in macro.series | cross_asset.dollar  |

  @TC-145 @unit @FR-002
  Scenario Outline: Values on the valid side of each limit load
    # Fails when a valid limit value is rejected.
    Given the example configuration text in memory with <change>
    When I parse the configuration
    Then the load succeeds

    Examples:
      | change                                   |
      | min_inputs 1                             |
      | min_inputs 5                             |
      | rotation weights that sum to 1.0000000005 |

  @TC-141 @api @FR-002 @cli
  Scenario: A command with a bad configuration exits 3
    # Fails when a bad configuration exits 2 or gives a stack trace.
    Given a configuration file with "min_inputs" 9
    When I run "strikelens intel analyze"
    Then the exit code is 3 and the output is "<intel config path>: posture.min_inputs: must be from 1 to 5", with the path that the CLI fixture sets

  @TC-142 @api @FR-002 @contracts-config
  Scenario: The example configuration equals the spec defaults
    # Fails when a default in the code or the example file differs from the spec table.
    When I load "config/marketintel.example.yaml"
    Then each value equals the spec table "Default limits"

  @TC-143 @unit @FR-002 @research-R10
  Scenario Outline: Only result fields change the configuration version
    # Fails when a new Fed meeting or a path orphans the history (SA-4), or a rule change keeps the old version.
    Given the example configuration text in memory
    When I change <field>
    Then the configuration version changes is <changes>

    Examples:
      | field                                 | changes |
      | regime.confirm_sessions to 5          | true    |
      | industries by adding IGV              | true    |
      | store.path                            | false   |
      | macro.series CPIAUCSL release_time    | false   |
      | the Fed calendar file                 | false   |
      | schedule.check_seconds                | false   |
      | posture.risk_on_total to 3            | true    |
      | brief.minutes_before_open to 60       | false   |
      | view.port to 9000                     | false   |
      | view.host to 0.0.0.0                  | false   |

  @TC-144 @unit @FR-030 @contracts-config
  Scenario: A Fed calendar file with an end date before its start stops the load
    # Fails when a bad meeting enters the events list.
    Given Fed calendar text in memory with a meeting from "2027-01-27" to "2027-01-26"
    When I parse the Fed calendar
    Then the load fails with "fed_calendar.yaml: meetings.0.end" in the message
