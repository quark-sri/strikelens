# Source: spec FR-028, FR-032, FR-032a, FR-032b, FR-033; contracts/read-api.md.
# Decisions: ../decisions.md (Q10, Q12, Q21, Q25, Q31).

@read-api
Feature: Read API for other features
  Other features read market data only through the read API.
  The API never returns quarantined data, never calls a vendor,
  and tells the caller when data is old, missing or not known at a past time.

  # Each scenario uses the default frozen time of the conventions (2026-03-10T22:00:00Z)
  # unless it sets its own. The global HTTP router blocks all vendor calls.

  @TC-100 @api @FR-028 @US3-AS6 @FR-028a
  Scenario: A quarantined bar is not returned and the caller is told
    # Fails when the bar leaks, or it disappears with no notice.
    Given the clock is frozen at "2026-03-06T22:00:00Z"
    And AAA has daily bars from "2026-03-02" to "2026-03-06"
    And the AAA bar of "2026-03-04" is quarantined
    When I read the daily bars of AAA from "2026-03-02" to "2026-03-06" with adjustment "raw"
    Then I get bars for "2026-03-02, 2026-03-03, 2026-03-05, 2026-03-06"
    And the only notice is "QUARANTINED_GAP" for symbols "AAA" and dates "2026-03-04"

  @TC-101 @api @FR-032
  Scenario: The read API has all its functions and never calls a vendor
    # Fails when a function is missing or different, or a read triggers a vendor fetch.
    Given a store with the standard fixture data
    When I call each read function with fixture inputs
    Then each function has the parameters of contracts/read-api.md
    And "adjustment" is a keyword-only parameter
    And each call returns its result type with the expected fixture value
    And no HTTP request was made

  @TC-102 @api @FR-032a @US1-AS6
  Scenario: A read with no adjustment is rejected and the error names the allowed values
    # Fails when a default adjustment exists, or the caller is not told the allowed values.
    When I read the daily bars of AAA from "2026-03-02" to "2026-03-06" with no adjustment
    Then the read fails with "InvalidRequestError"
    And the error message contains "raw", "splits" and "splits_and_dividends"

  @TC-102 @api @FR-032a @FR-012
  Scenario Outline: A bad read request is rejected
    # Fails when the API accepts a request that breaks a contract rule.
    When I read daily bars with <request>
    Then the read fails with "InvalidRequestError"
    And the error message contains "<text>"

    Examples:
      | request                                  | text                 |
      | adjustment "adjusted"                    | splits_and_dividends |
      | as_of "2026-03-09T12:00:00" with no zone | time zone            |
      | start "2026-03-06" and end "2026-03-02"  | start                |

  @TC-192 @api @FR-032a
  Scenario: The result names the adjustment that was asked for
    When I read the daily bars of AAA from "2026-03-02" to "2026-03-06" with adjustment "splits"
    Then the result adjustment is "splits"

  @TC-193 @api @FR-032a
  Scenario: A plain string adjustment is accepted
    When I read the daily bars of AAA with the plain string adjustment "splits"
    Then the result adjustment is "splits"

  @TC-191 @api @FR-032
  Scenario: An unknown symbol gives a notice, not an error
    # Fails when one unknown symbol fails the whole call.
    Given AAA has daily bars from "2026-03-02" to "2026-03-06"
    When I read the daily bars of "AAA, ZZZZ" from "2026-03-02" to "2026-03-06" with adjustment "raw"
    Then I get the AAA bars
    And the notices include "UNKNOWN_SYMBOL" for symbols "ZZZZ"

  @TC-103 @api @FR-032b @SC-008a
  Scenario Outline: After a failed refresh, the answer has a stale flag and still has data
    # Fails when stale data looks current, or the call fails.
    Given AAA has clean daily bars up to "<aaa_last>"
    And BBB has clean daily bars up to "<bbb_last>", and its "2026-03-10" bar is <bbb_10_state>
    When I read the daily bars of "AAA, BBB" from "2026-03-02" to "2026-03-10" with adjustment "raw"
    Then the read does not fail
    And the last complete session is "<last_complete>"
    And the notices are "<notices>"

    Examples:
      | aaa_last   | bbb_last   | bbb_10_state | last_complete | notices                     |
      | 2026-03-09 | 2026-03-09 | not stored   | 2026-03-09    | STALE_DATA for AAA and BBB  |
      | 2026-03-10 | 2026-03-10 | clean        | 2026-03-10    | none                        |
      | 2026-03-10 | 2026-03-09 | quarantined  | 2026-03-09    | QUARANTINED_GAP, STALE_DATA for BBB |

  @TC-194 @api @FR-032b
  Scenario: The stale flag names only the symbols that are old
    # The rule rows (request end, delisted symbol) are in the unit case TC-160.
    Given AAA has clean daily bars up to "2026-03-10"
    And BBB has clean daily bars up to "2026-03-09"
    When I read the daily bars of "AAA, BBB" from "2026-03-02" to "2026-03-10" with adjustment "raw"
    Then the notices include "STALE_DATA" for symbols "BBB" only

  @TC-160 @unit @FR-032b
  Scenario Outline: The stale rule for one symbol
    # Fails when the stale flag is global, or every delisted symbol is called stale.
    Given the last closed session is "2026-03-10"
    And <symbol> has its last readable session on "<last_readable>"
    And <symbol> is <listing>
    When I compute the notices for a request that ends "<request_end>"
    Then STALE_DATA for <symbol> is "<stale>"

    Examples:
      | symbol | last_readable | listing              | request_end | stale |
      | AAA    | 2026-03-10    | listed               | 2026-03-10  | no    |
      | BBB    | 2026-03-09    | listed               | 2026-03-10  | yes   |
      | CCC    | 2026-03-09    | listed               | 2026-03-06  | no    |
      | GGG    | 2019-05-31    | delisted 2019-05-31  | 2026-03-10  | no    |

  @TC-104 @api @FR-033 @FR-020
  Scenario Outline: An as-of read returns only what was known at that time
    # Fails when corrections or later bars leak into past answers.
    Given the clock is frozen at "2026-03-11T12:00:00Z"
    And AAA has a bar for "2026-03-06" with close "50.0000" retrieved at "2026-03-06T22:00:00Z"
    And that bar was corrected to close "50.1000" at "2026-03-10T22:00:00Z"
    And AAA has a bar for "2026-03-09" with close "51.0000" retrieved at "2026-03-09T22:00:00Z"
    When I read the daily bars of AAA from "2026-03-06" to "2026-03-09" with adjustment "raw" as of "<as_of>"
    Then the close of "2026-03-06" is "<close_06>"
    And the close of "2026-03-09" is "<close_09>"

    Examples:
      | as_of                | close_06 | close_09 |
      | 2026-03-06T21:59:59Z | none     | none     |
      | 2026-03-09T21:59:59Z | 50.0000  | none     |
      | 2026-03-10T21:59:59Z | 50.0000  | 51.0000  |
      | 2026-03-10T22:00:00Z | 50.1000  | 51.0000  |

  @TC-168 @api @FR-033
  Scenario Outline: Corporate actions as of a past time
    # Fails when actions that were not yet known are returned.
    Given AAA has a cash dividend "1.000000" with ex-date "2024-03-01" known at "2024-02-29T23:00:00Z"
    When I read the corporate actions of AAA for 2024 as of "<as_of>"
    Then I get <result>

    Examples:
      | as_of                | result       |
      | 2024-02-29T22:59:59Z | no action    |
      | 2024-02-29T23:00:00Z | the dividend |

  @TC-169 @api @FR-033 @FR-028
  Scenario Outline: A bar that the owner accepted later is hidden in earlier as-of reads
    # Fails when a later owner decision leaks into past answers.
    Given the clock is frozen at "2026-03-11T15:00:00Z"
    And the AAA bar of "2026-03-10" was quarantined at "2026-03-10T22:00:00Z"
    And the owner accepted it at "2026-03-11T14:00:00Z"
    When I read the daily bars of AAA for "2026-03-10" with adjustment "raw" as of "<as_of>"
    Then I get <result>

    Examples:
      | as_of                | result                                |
      | 2026-03-11T13:59:59Z | no bar and a QUARANTINED_GAP notice   |
      | 2026-03-11T14:00:00Z | the bar                               |

  @TC-198 @api @FR-032c
  Scenario: A short reader closes the store at the end of its block
    # Fails when the reader keeps the store open, so a writer is blocked after the block.
    Given a store file on disk with daily bars of AAA from "2026-03-02" to "2026-03-06"
    When I read the daily bars of AAA inside an open_reader block on that file
    Then I get bars for "2026-03-02,2026-03-03,2026-03-04,2026-03-05,2026-03-06"
    And after the block a writer can open the store file
