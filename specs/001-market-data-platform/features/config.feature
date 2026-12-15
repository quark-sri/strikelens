# Source: spec FR-002, FR-021, FR-021a, FR-023, FR-026; constitution III; contracts/config.md.

@config
Feature: Configuration
  The owner sets the universe, the sources and the check limits in one configuration file.
  The system stops at start-up when the file is not valid, and it never shows a secret.

  @TC-001 @integration @FR-002 @FR-023
  Scenario: A file with non-default values loads with a stable version
    # Fails when defaults are hard-coded, or the version includes a time stamp.
    Given a configuration file with "quality.large_move_pct" 30, "quality.stale_price_sessions" 7 and "history.daily_years" 12
    When I load the file two times
    Then the loaded values are 30, 7 and 12
    And both configuration versions are the same 64-character SHA-256 text
    And the file on disk did not change

  @TC-002 @unit @FR-023
  Scenario: A changed value gives a new configuration version
    # Fails when the version uses only some sections.
    Given the example configuration and a copy with "quality.large_move_pct" 30
    When I compute the version of each
    Then the two versions differ

  @TC-003 @unit @FR-002
  Scenario: An unknown key stops start-up
    # Fails when a typo is ignored and the default stays.
    Given the example configuration with the extra key "quality.large_move_percent" 20
    When I load the file
    Then loading fails
    And the message names the file, the field "quality.large_move_percent" and says the key is not allowed

  @TC-004 @api @FR-026
  Scenario: The CLI exits with code 3 on a configuration error and writes nothing
    # Fails when the system starts with a bad limit, or makes the store before the check.
    Given a configuration with "quality.large_move_pct" 0
    And no database file exists
    When I run "strikelens data refresh"
    Then the exit code is 3
    And the message names the file, "quality.large_move_pct" and "greater than 0"
    And no database file exists

  @TC-005 @unit @FR-021a
  Scenario: The primary and the fallback source must differ
    # Fails when the fallback can be the same failed source.
    Given a configuration with primary "alpaca" and fallback "alpaca"
    When I load the file
    Then loading fails and the message names "sources.fallback"

  @TC-006 @unit @FR-026
  Scenario Outline: Each percent limit is greater than zero
    # Fails when the check uses ">= 0", or one percent field has no check.
    Given a configuration with "<field>" <value>
    When I load the file
    Then loading <result>

    Examples:
      | field                                    | value | result               |
      | quality.large_move_pct                   | -0.5  | fails and names it   |
      | quality.large_move_pct                   | 0     | fails and names it   |
      | quality.large_move_pct                   | 0.01  | succeeds             |
      | quality.large_move_confirm_tolerance_pct | 0     | fails and names it   |
      | quality.large_move_confirm_tolerance_pct | 0.01  | succeeds             |
      | quality.cross_check.tolerance_pct        | -0.5  | fails and names it   |
      | quality.cross_check.tolerance_pct        | 0     | fails and names it   |
      | quality.cross_check.tolerance_pct        | 0.01  | succeeds             |

  @TC-007 @unit @FR-002 @FR-009
  Scenario Outline: The watchlist size limit
    # Fails when the limit is off by one.
    Given "watchlist_max" is 50
    And a watchlist of <count> symbols
    When I load the file
    Then loading <result>

    Examples:
      | count | result                              |
      | 50    | succeeds                            |
      | 51    | fails and names "universe.watchlist" |

  @TC-008 @unit @FR-004
  Scenario Outline: The history length limits
    # Fails when a range limit is not inclusive.
    Given a configuration with "history.daily_years" <years>
    When I load the file
    Then loading <result>

    Examples:
      | years | result             |
      | 0     | fails and names it |
      | 1     | succeeds           |
      | 20    | succeeds           |
      | 21    | fails and names it |

  @TC-009 @unit @constitution-III
  Scenario: A missing secret is named and no secret value is shown
    # Fails when an error or a log line dumps the environment or the settings.
    Given the environment has "TIINGO_API_TOKEN" set to "tok-test-123"
    And the environment has no "ALPACA_API_KEY_ID"
    When I load the secrets
    Then loading fails and the message names "ALPACA_API_KEY_ID"
    And the text "tok-test-123" is not in the error or in the log

  @TC-150 @unit @FR-021 @FR-021c
  Scenario Outline: The cross-check sample fits in the fallback daily limit
    # Fails when the sample can use up the fallback limit.
    Given "sources.tiingo.rate_limit_per_day" is 10
    And a cross-check sample of <count> symbols
    When I load the file
    Then loading <result>

    Examples:
      | count | result                                       |
      | 10    | succeeds                                     |
      | 11    | fails and names "quality.cross_check.sample" |
