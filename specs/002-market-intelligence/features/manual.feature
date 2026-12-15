# Source: spec SC-007, Assumptions; research R5, R7, R8, R9; quickstart.md Part B.
# These checks need real sources or real data. They are not automated (constitution IV).

@manual
Feature: Manual checks with real sources

  @TC-160 @manual @FR-025a @research-R7
  Scenario: Real FRED vintages give real release dates
    When I run "strikelens intel sources refresh --macro"
    Then CPIAUCSL for "2026-10-01" has the release date of the November 2026 CPI release

  @TC-161 @manual @SC-007 @US8-AS1
  Scenario: The real 10-year regime history is stable and plausible
    When I run "strikelens intel history build" and "strikelens intel regime --history 2017-01-01 2026-12-31"
    Then fewer than 10% of the regime changes reverse within 5 sessions
    And March 2020 shows the volatility state "high"
    And the trend state becomes "downtrend" in early April 2020, after the 50-session average fell below the 200-session average (check the dates in the replay)

  @TC-162 @manual @research-R5 @FR-019
  Scenario: Real breadth coverage for each year (O-2)
    When I run "strikelens intel coverage --index SP500"
    Then I record the coverage of each year in decisions.md O-2

  @TC-163 @manual @research-R8
  Scenario: The real Cboe VIX files exist and parse
    When I run "strikelens intel sources refresh --vix"
    Then VIX9D, VIX, VIX3M and VIX6M each have values up to the last session
