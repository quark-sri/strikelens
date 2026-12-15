# Source: spec FR-024, FR-025, FR-025a, FR-027, FR-028, FR-029, SC-006, US3;
# data-model.md quality_item; research R11 reason texts; contracts/cli.md.

@quarantine
Feature: Quarantine and owner review
  Bad data stays in quarantine with its check, reason and values.
  The owner accepts or replaces it, with a note, and the system records who and when.

  @TC-084 @integration @FR-027
  Scenario: A quarantine item stores check, reason, values and time
    # Fails when the item lacks the values, so the owner cannot review it.
    Given the clock is frozen at "2026-03-10T22:00:00Z"
    And a vendor bar for AAA "2026-03-10" with H 9.0000 and L 10.0000
    When I ingest the bar and run the checks
    Then there is one open quality item with check "invalid_ohlc", severity "quarantine" and reason "invalid OHLC values"
    And the item has the four prices, found_at "2026-03-10T22:00:00Z" and the run ID
    And the bar is stored with quality status "quarantined"

  @TC-085 @unit @FR-029 @US3-AS7
  Scenario Outline: Quarantine item state transitions
    # Fails when a decided item can be decided again, or a note is not required.
    Given a quality item with status "<from>"
    When the <event>
    Then the status is "<to>"
    And the event is <outcome>

    Examples:
      | from     | event                         | to       | outcome  |
      | open     | owner accepts with a note     | accepted | accepted |
      | open     | owner replaces with a note    | replaced | accepted |
      | open     | a later run fixes it          | closed   | accepted |
      | open     | owner accepts with no note    | open     | rejected |
      | open     | owner replaces with no note   | open     | rejected |
      | accepted | owner accepts with a note     | accepted | rejected |
      | accepted | owner replaces with a note    | accepted | rejected |
      | replaced | owner accepts with a note     | replaced | rejected |
      | closed   | owner accepts with a note     | closed   | rejected |
      | closed   | owner replaces with a note    | closed   | rejected |

  @TC-086 @integration @FR-029 @US3-AS7
  Scenario: Owner accept records who, when and why, and makes the bar readable
    # Fails when the decision is not recorded, or the bar stays hidden.
    Given one open invalid-OHLC item for AAA "2026-03-10"
    And the user is "owner1"
    And the clock is frozen at "2026-03-11T14:00:00Z"
    When the owner accepts it with the note "vendor print confirmed on exchange site"
    Then the item is "accepted" by "owner1" at "2026-03-11T14:00:00Z" with the note
    And the bar has quality status "accepted_by_owner"
    And a read returns the bar

  @TC-087 @integration @FR-029 @FR-020
  Scenario: Owner replace keeps the old values
    # Fails when the old values are lost, or the replaced bar stays hidden.
    Given one open invalid-OHLC item for AAA "2026-03-10"
    And the user is "owner1"
    And the clock is frozen at "2026-03-11T14:00:00Z"
    When the owner replaces it with O 10.0000, H 10.5000, L 9.8000, C 10.2000, V 500000 and the note "corrected from exchange data"
    Then the bar has the new values, source "manual" and quality status "clean"
    And one bar revision has the old and the new values, changed at "2026-03-11T14:00:00Z"
    And the item is "replaced" by "owner1" at "2026-03-11T14:00:00Z" with the note
    And a read returns the new bar

  @TC-171 @integration @FR-029 @FR-025
  Scenario Outline: A replacement with bad values is rejected
    # Fails when the owner path skips the checks and makes bad data readable.
    Given one open invalid-OHLC item for AAA "2026-03-10"
    When the owner replaces it with <values> and a note
    Then the replace fails with check "<check>"
    And the item stays "open"
    And there is no bar revision
    And a read does not return the bar

    Examples:
      | values                  | check              |
      | H 9.0000 and L 10.0000  | invalid_ohlc       |
      | C 0.0000                | non_positive_price |

  @TC-088 @integration @SC-006 @FR-025 @FR-025a
  Scenario: All known defects in the fixture are found with the right reason
    # Fails when one check is not wired into the run, or a reason is wrong.
    Given the fixture "tests/fixtures/quality/defects.json" with these rows:
      | # | defect                                       | check          | severity   | reason                                   |
      | 1 | missing session                              | gap            | gap        | missing session                          |
      | 2 | halted session                               | gap            | gap        | halted                                   |
      | 3 | 5 sessions with the same close and V 0       | stale_price    | warning    | stale price                              |
      | 4 | C 0.0000                                     | non_positive_price | quarantine | non-positive price                   |
      | 5 | high below close                             | invalid_ohlc   | quarantine | invalid OHLC values                      |
      | 6 | high below low                               | invalid_ohlc   | quarantine | invalid OHLC values                      |
      | 7 | low above open                               | invalid_ohlc   | quarantine | invalid OHLC values                      |
      | 8 | V -1                                         | negative_volume | quarantine | negative volume                         |
      | 9 | bar on 2025-12-25                            | closed_day_bar | quarantine | bar on a closed day                      |
      | 10 | 30% move, fallback differs by 3%            | large_move     | quarantine | unexplained large move                   |
      | 11 | split 1/4, fallback 1/2                     | split_mismatch | quarantine | split ratio mismatch                     |
      | 12 | spin-off with no factor                     | action_review  | warning    | corporate action needs review            |
      | 13 | open 10.12345                               | too_many_decimals | quarantine | price has more than 4 decimals        |
      | 14 | time stamp "2026-03-09T04:00:00" with no zone | missing_timezone | quarantine | time stamp has no time zone          |
    And the fixture also has a 30% move that the recorded fallback response confirms
    When I load the fixture and run the checks
    Then the 14 findings match the table, with 0 extra findings
    And the values of finding 13 keep the original price "10.12345"
    And the confirmed bar is readable with quality status "confirmed_large_move" and its note
    And a read returns no quarantined bar

  @TC-089 @api @FR-029
  Scenario: Quarantine CLI list and accept
    # Fails when the CLI skips the note rule.
    Given a store with 2 open items and 1 accepted item
    When I run "strikelens data quarantine list --open --json"
    Then the list has 2 items with check, reason and values
    When I run "strikelens data quarantine accept <id> --note ok" for an open item
    Then the exit code is 0
    When I run "strikelens data quarantine accept <id>" with no note for the other open item
    Then the exit code is 64
    And that item stays open

  @TC-170 @api @FR-029
  Scenario: Quarantine replace through the CLI
    # Fails when the CLI has no replace path, or skips the note.
    Given one open invalid-OHLC item and a valid replacement file
    When I run "strikelens data quarantine replace <id> --file <path> --note corrected"
    Then the exit code is 0
    And the item is "replaced"
    And "strikelens data quarantine list --open --json" lists 0 items

  @TC-172 @api @FR-024
  Scenario: The check command runs all checks on demand
    # Fails when the command does not exist or runs only some checks.
    Given a store with one missing session and no open item for it
    When I run "strikelens data check --json"
    Then the exit code is 1
    And there is one run record with run type "quality"
    And there is one open gap item
