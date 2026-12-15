# Source: spec FR-030, FR-031, US6, SC-007, EC-11; constitution (disclaimer); contracts/cli.md.

@status
Feature: Data status for the owner
  The owner sees the status of one symbol and a summary of the universe.
  Each report ends with the disclaimer.

  @TC-120 @api @FR-030 @US6-AS1
  Scenario: Symbol status shows all facts
    # Fails when a fact is missing or the time is in UTC.
    Given the clock is frozen at "2026-12-15T12:00:00Z"
    And AAA has bars from "2016-12-15" to "2026-12-14" from source "alpaca"
    And the last run ended at "2026-12-14T22:42:00Z"
    And AAA has 1 gap, 1 open item "unexplained large move" on "2024-08-05" and a split 1/4 on "2020-08-31"
    And AAA is a member of SP500 and R1000
    And full history starts on "2016-12-15" for SP500 and on "2026-12-16" for R1000
    When I run "strikelens data status AAA --json"
    Then the exit code is 0
    And the first bar is "2016-12-15" and the last bar is "2026-12-14"
    And the last refresh is "2026-12-14 17:42 ET" and the source is "alpaca"
    And it shows 1 gap and the open item with its date and reason
    And it shows the split with split_from 1 and split_to 4 (text "split 4:1")
    And it shows the indexes SP500 and R1000, with a SURVIVORSHIP_BIAS notice for R1000

  @TC-121 @api @US6-AS2
  Scenario: An untracked symbol is reported and does not fail
    # Fails when an untracked symbol fails the command.
    When I run "strikelens data status ZZZZ"
    Then the output is "ZZZZ is not tracked"
    And the exit code is 0

  @TC-182 @api @FR-030 @EC-11
  Scenario Outline: Status of a delisted symbol and of an ETF
    # Fails when status fails for a delisted symbol or an ETF.
    Given <setup>
    When I run "strikelens data status <symbol> --json"
    Then the exit code is 0
    And <shown>

    Examples:
      | symbol | setup                                        | shown                                                               |
      | GGG    | GGG is delisted on "2019-05-31" with complete history | it shows delisted "2019-05-31", last bar "2019-05-31" and history "complete" |
      | SPY    | SPY has bars to "2026-03-10" and no membership | it shows no indexes and no SURVIVORSHIP_BIAS notice                |

  @TC-161 @unit @FR-031 @US6-AS3
  Scenario: Summary groups
    # Fails when a symbol is counted in the wrong group.
    Given the last closed session is "2026-03-10"
    And the store state "summary_five_symbols" with these symbols:
      | symbol | last bar   | open items        |
      | AAA    | 2026-03-10 | none              |
      | BBB    | 2026-03-06 | none              |
      | CCC    | 2026-03-10 | a gap             |
      | DDD    | 2026-03-10 | a quarantine item |
      | EEE    | 2026-03-10 | a stale price     |
    When I compute the summary
    Then the counts are current 4, stale 1, with gaps 1, with quarantine 1 and with stale price 1

  @TC-122 @api @FR-031 @US6-AS3
  Scenario: The summary command shows the counts and the last run
    # Fails when the CLI does not use the summary rule.
    Given the clock is frozen at "2026-03-10T22:00:00Z"
    And the store state "summary_five_symbols" and a last refresh with result "partial"
    When I run "strikelens data summary --json"
    Then the counts are current 4, stale 1, with gaps 1, with quarantine 1 and with stale price 1
    And the last refresh result is "partial"

  @TC-185 @unit @constitution
  Scenario Outline: Each owner report ends with the disclaimer
    # Fails when one report has no disclaimer.
    When I render the text form of the "<report>" report
    Then the text ends with "Not investment advice."

    Examples:
      | report          |
      | status          |
      | summary         |
      | calendar        |
      | quarantine list |

  @TC-123 @api @slow @SC-007
  Scenario: The status of one symbol takes less than 2 seconds
    # Fails when status scans all symbols.
    Given a generated store with 1100 symbols and 2520 bars each
    When I time "data status" for one symbol in process
    Then it takes less than 2 seconds
