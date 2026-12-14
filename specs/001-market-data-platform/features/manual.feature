# Source: spec SC-001, SC-004, FR-007; quickstart.md Part B.
# These checks need the real vendors. They are not automated (constitution IV).

@manual
Feature: Manual checks with real sources

  @TC-140 @manual @SC-001
  Scenario: Real backfill coverage is 99.5% or more
    Given the real vendor keys are set
    When I run a full backfill and then "strikelens data summary"
    Then clean bars divided by expected symbol-sessions is 99.5% or more

  @TC-141 @manual @SC-004
  Scenario: The real daily refresh ends within 30 minutes
    Given the full universe is loaded
    When I start "strikelens data refresh" at the close plus "min_delay_minutes"
    Then the run ends within 30 minutes

  @TC-142 @manual @FR-007
  Scenario: Real NVDA splits appear in status
    When I run "strikelens data status NVDA"
    Then it shows a split 1/4 on "2021-07-20" and a split 1/10 on "2024-06-10"
