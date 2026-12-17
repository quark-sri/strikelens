# Source: spec FR-001, FR-035b, FR-047, FR-051; research R1, R14; constitution II, VII.
# Lint cases run as a CI lint step. They are not in the pyramid.

@boundaries
Feature: Module boundaries and ports

  @TC-150 @lint @FR-001 @FR-035b @FR-047 @constitution-II
  Scenario: The marketintel package imports only allowed modules
    # Fails when the package reads the spec 001 store directly, calls an order or risk module, or uses an AI client.
    When the import lint runs on "src/strikelens/marketintel"
    Then it imports from spec 001 only "strikelens.marketdata.api", "strikelens.calendar" and "strikelens.core"
    And it imports no order, broker, risk or AI module
    And only "src/strikelens/cli/intel_schedule.py" imports the spec 001 refresh job

  @TC-151 @lint @FR-054
  Scenario: No fixed session time in the package
    # Fails when code uses 09:30 or 16:00 instead of the calendar.
    When the session-time lint runs on "src/strikelens/marketintel"
    Then it finds no literal session time

  @TC-152 @api @FR-051 @source-ports
  Scenario Outline: Each fake source acts like its real adapter
    # Fails when a fake hides a behavior of the real adapter, so tests pass with a broken adapter.
    Given the recorded response of "<source>"
    When the real adapter and the fake read the same data
    Then both give <result>

    Examples:
      | source                    | result                                     |
      | FRED CPI observations     | the same points                            |
      | FRED CPI vintages         | the same points                            |
      | FRED CPI release dates    | the same dates                             |
      | Cboe VIX3M                | the same points                            |
      | put/call CSV              | the same points                            |
      | FRED HTTP 500             | SourceError with the series ID "CPIAUCSL"  |
      | Cboe time-out             | SourceError with the series ID "VIX3M"     |

  @TC-153 @api @FR-019 @research-R5 @cli
  Scenario: The coverage command shows the coverage of each year
    # Fails when the owner cannot measure O-2 before the history build.
    Given members of SP500 in 2018 with 480 of 500 that have bars
    When I run "strikelens intel coverage --index SP500"
    Then the line of 2018 shows "96.0%"

  @TC-154 @integration @FR-001 @FR-003
  Scenario Outline: The fake spec 001 reader acts like the real read API
    # Fails when the fake ignores as_of, member dates or notices, so unit cases pass while the real reads look ahead.
    Given one spec 001 store built with a quarantined bar, a renamed ticker, a bar retrieved "2026-03-11T21:00:00Z" and a member change known "2026-03-13T21:00:00Z"
    When the fake reader and the real read API through open_reader answer the same bar, member and notice requests as of "<as_of>"
    Then both give the same bars, members and notices

    Examples:
      | as_of                |
      | 2026-03-10T21:30:00Z |
      | 2026-03-12T21:30:00Z |
      | 2026-03-16T21:30:00Z |
