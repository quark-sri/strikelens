# Source: spec FR-019, FR-019a, FR-021, FR-021b, FR-022, FR-034, EC-7, EC-8, EC-12;
# research R1, R10; contracts/vendor-ports.md, contracts/config.md.

@adapters
Feature: Vendor adapters and ports
  Each vendor is behind its own port. Adapters never return a bar for an open session,
  obey the rate limits, retry with a limit, and record the source of each bar.

  @TC-051 @integration @FR-022 @FR-019a
  Scenario: The Alpaca adapter sends the right request and records provenance
    # Fails when the second page is lost, vendor-adjusted bars are asked for, or the delay rule is broken.
    Given the clock is frozen at "2026-03-10T22:00:00Z"
    And a recorded two-page daily bar response for AAA and BBB from "2026-03-02" to "2026-03-10"
    When the adapter fetches daily bars of "AAA, BBB" from "2026-03-02" to "2026-03-10"
    Then each request has "adjustment=raw", "feed=sip" and end "2026-03-10T21:45:00Z"
    And the result has all bars of both pages, with Decimal prices
    And each bar has source "alpaca" and retrieved_at "2026-03-10T22:00:00Z"

  @TC-052 @integration @FR-019 @EC-8 @EC-12
  Scenario Outline: An adapter never returns a bar for an open session or with a naive time stamp
    # Fails when a partial-day bar is returned, or a naive time is guessed.
    Given the clock is frozen at "<now>"
    And the recorded response has bars for <dates>
    When the adapter fetches daily bars of AAA for <range>
    Then the result is only the bar of "<returned>"
    And <naive>

    Examples:
      | now                  | dates                                                  | range                      | returned   | naive                                             |
      | 2026-03-10T19:00:00Z | 2026-03-06 with time "2026-03-06T04:00:00" (no zone), 2026-03-09, 2026-03-10 | 2026-03-06 to 2026-03-10 | 2026-03-09 | the 2026-03-06 bar is reported as "missing_timezone" |
      | 2025-11-28T17:59:00Z | 2025-11-26, 2025-11-28                                 | 2025-11-26 to 2025-11-28   | 2025-11-26 | no bar is reported as "missing_timezone"          |

  @TC-053 @unit @FR-021 @EC-7
  Scenario Outline: Retries stop after the limit
    # Fails when retries never stop, or a 429 is read as "no data".
    Given "max_retries" is 4, "backoff_seconds" is 2 and there is no jitter
    And the transport returns <responses>
    When I call through the retry helper
    Then <requests> requests are sent
    And the result is <result>

    Examples:
      | responses           | requests | result                                                          |
      | 429 each time       | 5        | SourceUnavailable after waits of 2, 4, 8 and 16 seconds          |
      | 429, 503, then 200  | 3        | the body of the 200 response                                     |

  @TC-054 @unit @FR-021
  Scenario: The rate limiter keeps requests inside the per-minute limit
    # Fails when a burst plus refill sends more requests in one minute than the vendor allows.
    Given "rate_limit_per_minute" is 3
    And the fake clock is at "00:00:00"
    When I take 10 tokens
    Then tokens 1 to 3 are granted at "00:00:00"
    And token 4 is not granted before "00:01:00"
    And no 60-second window has more than 3 grants

  @TC-154 @unit @FR-021
  Scenario: The rate limiter keeps requests inside the hourly and daily limits
    # Fails when only the per-minute limit is enforced.
    Given "rate_limit_per_hour" is 50 and "rate_limit_per_day" is 1000
    When I take 1001 tokens
    Then token 51 is not granted before "01:00:00"
    And no 60-minute window has more than 50 grants
    And no 24-hour window has more than 1000 grants

  @TC-055 @unit @FR-021b @EC-7
  Scenario Outline: A failed primary falls back and records the source
    # Fails when the source label stays "alpaca", or an empty bar is made when both fail.
    Given <situation>
    When I fetch the bar
    Then the result is <result>

    Examples:
      | situation                                             | result                                                  |
      | the primary fails and the fallback has the bar        | the fallback bar with source "tiingo" and fallback_used 1 |
      | the primary has no bar for "2024-03-05" and the fallback has it | the fallback bar with source "tiingo" and fallback_used 1 |
      | both sources fail                                     | SourceUnavailable and no bar                            |

  @TC-056 @integration @FR-034
  Scenario: The ingest service works with fake adapters only
    # Fails when the service depends on a concrete vendor class.
    Given a fake daily bar source with AAA "2026-03-09" O 10.0000, H 11.0000, L 9.5000, C 10.5000, V 1000
    And a fake corporate action source with no actions
    When I run one backfill step for AAA
    Then the store has one daily bar for AAA "2026-03-09" with exactly these values and source "fake"

  @TC-057 @lint @FR-034 @constitution-VII
  Scenario: Vendor and package imports stay in their own folders
    # Fails when vendor types leak into the core, also through an aliased import.
    Given ruff bans "httpx" outside "marketdata/adapters/" and "exchange_calendars" and "pandas" outside "calendar/"
    When I run "ruff check --select T20,TID251 src/"
    And I scan the core for the vendor field names "splitFactor", "divCash", "adjClose" and the Alpaca bar keys
    Then ruff reports no finding
    And the scan finds no match

  @TC-156 @api @FR-034 @FR-019 @FR-022
  Scenario Outline: The fake daily bar source acts like the Alpaca adapter
    # Fails when the fake differs from the real adapter.
    Given the clock is frozen at "2026-03-10T19:00:00Z"
    And the <source> has bars for AAA on "2026-03-09" and "2026-03-10"
    When it fetches daily bars of "AAA, ZZZZ" from "2026-03-09" to "2026-03-10"
    Then the result is only the AAA bar of "2026-03-09"
    And the prices are Decimal values and retrieved_at is UTC
    And ZZZZ gives no bar and no error

    Examples:
      | source                                   |
      | fake daily bar source                    |
      | Alpaca adapter with recorded responses   |
