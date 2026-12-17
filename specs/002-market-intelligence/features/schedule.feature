# Source: spec FR-052 to FR-060, US3-AS8, US3-AS9, SC-001, "Default limits"; research R11, R15.
# The spec 001 vendor delay in these cases is 20 minutes. Unit cases use FakeCalendar with named
# states; integration cases use the real calendar. The loop uses the Sleeper port and a stop
# condition (proposal Q18), and steps run through the step-runner port (proposal Q18).

@schedule
Feature: Automatic schedule
  A small calendar-aware loop runs the after-close chain and the brief, and recovers from
  missed jobs and failures.

  @TC-130 @unit @FR-052 @FR-053 @FR-054 @EC-dst
  Scenario Outline: The job times come from the calendar
    # Fails when a session time is fixed, an early close is ignored, or a holiday gets jobs.
    When I plan the jobs of "<day>"
    Then the after-close job is at "<after_close>" and the brief job is at "<brief>"

    Examples:
      | day        | after_close          | brief                |
      | 2026-03-10 | 2026-03-10T20:20:00Z | 2026-03-10T12:00:00Z |
      | 2026-11-27 | 2026-11-27T18:20:00Z | 2026-11-27T13:00:00Z |
      | 2026-03-09 | 2026-03-09T20:20:00Z | 2026-03-09T12:00:00Z |
      | 2026-11-02 | 2026-11-02T21:20:00Z | 2026-11-02T13:00:00Z |
      | 2026-12-25 | none                 | none                 |

  @TC-131 @unit @FR-055
  Scenario Outline: Due and missed jobs run in order
    # Fails when a missed after-close job is skipped, or the brief runs before the analysis.
    Given the job records of "<records>"
    When the plan is checked at "<now>"
    Then the jobs to run are "<jobs>"

    Examples:
      | records                         | now                  | jobs                     |
      | after-close of 2026-03-09 done  | 2026-03-10T12:00:30Z | brief                    |
      | none                            | 2026-03-10T12:00:30Z | after-close of 2026-03-09, brief |
      | after-close and brief done      | 2026-03-10T12:30:00Z | none                     |

  @TC-132 @integration @SC-001 @FR-053 @FR-055 @proposal-Q18
  Scenario: A 20-session trial writes each brief on time
    # Fails when a brief is late, missing, or written on a holiday.
    Given recorded data and a frozen clock that runs from "2026-11-17" to "2026-12-15"
    When the schedule loop runs through the period, and the Sleeper moves the fake clock to each planned job time
    Then a brief exists for each of the 20 session days, written at or before its brief time
    And no brief exists for "2026-11-26" or a weekend

  @TC-133 @integration @FR-056
  Scenario Outline: The analysis runs when the spec 001 refresh fails
    # Fails when a refresh problem stops the chain, so no snapshot and a stale brief.
    Given the spec 001 refresh <problem>
    When the after-close job runs
    Then the analysis runs and its results carry "STALE_DATA" for the symbols with no new bar
    And the refresh step is recorded with the result "<result>"

    Examples:
      | problem                   | result |
      | fails                     | failed |
      | finds the lock held (4)   | failed |

  @TC-134 @integration @FR-057 @US3-AS9 @SC-009
  Scenario: A failed source gives notices and the analysis continues
    # Fails when a FRED outage stops the analysis or the brief.
    Given the FRED source raises an error and the Cboe source works
    When the after-close job runs
    Then the snapshot exists, the macro section has the notice "SOURCE_FAILED" and the sentiment section is "ok"
    And the oil and dollar signals have the notice "SOURCE_FAILED", and the gold, bonds and credit-stress signals have none

  @TC-135 @integration @FR-058 @proposal-Q18
  Scenario: A step that runs too long is stopped and the chain continues
    # Fails when a hanging call blocks the loop, so the brief never runs.
    Given a fake step runner and a scripted source refresh step with a duration of 11 minutes
    When the after-close job runs
    Then the source step is recorded as "timed_out" with the notice "STEP_TIMED_OUT"
    And the analysis step runs

  @TC-136 @integration @FR-059 @EC-manual-hold @proposal-Q8 @proposal-Q18 @proposal-Q19
  Scenario: The brief is written when a manual history build runs
    # Fails when a manual history build at brief time means no brief.
    Given "busy_retry_seconds" is [1, 2, 4, 8] and the Sleeper moves the fake clock
    And a fake store-lock holder holds the intel store for 5 seconds in each 10 seconds from the brief time of "2026-03-10", like a manual history build
    And the snapshot of "2026-03-06" exists, no snapshot of "2026-03-09" exists, and the scripted analysis step that the brief job starts has a duration of 60 minutes
    When the brief job runs
    Then the brief of "2026-03-10" is written at "2026-03-10T12:30:07Z" after 3 StoreBusyError retries of the stale-brief write, with stale true, late false and the line "Missing data date: 2026-03-09"

  @TC-137 @integration @FR-060 @research-R15
  Scenario: Two schedule days run in one process
    # Fails when a reader kept open from day 1 blocks the spec 001 writer on day 2 (SA-1).
    Given one schedule process with a real spec 001 store from the store builder, read through open_reader
    When the after-close jobs of "2026-03-09" and "2026-03-10" run
    Then the spec 001 refresh opens the store as a writer on both days
    And between the steps, the test opens the spec 001 file and the intel file as a writer, and both opens succeed

  @TC-138 @integration @US3-AS8 @FR-055 @FR-045
  Scenario: After the computer was off, the missed analysis runs and the brief is late
    # Fails when missed jobs are skipped until the next day.
    Given the schedule was not running from "2026-03-09T19:00:00Z" to "2026-03-10T14:00:00Z"
    When the schedule starts at "2026-03-10T14:00:00Z"
    Then it runs the after-close job of "2026-03-09" and then writes the brief of "2026-03-10" with the flag "late"

  @TC-139 @api @cli @FR-054
  Scenario: The schedule command shows the next job in Eastern time
    # Fails when the owner sees UTC times or no next job.
    Given the after-close job of "2026-03-09" is recorded as done
    When I run "strikelens intel schedule run" at "2026-03-10T10:00:00Z" with the stop condition max_checks 1
    Then it prints "Next job: brief 2026-03-10 08:00 ET"

  @TC-170 @integration @FR-058 @proposal-Q18
  Scenario: The real step runner stops a hanging step after its time-out
    # Fails when the real worker cannot stop a step, or a thread leaks into later tests.
    Given the real step runner with a time-out of 0.1 seconds and a step that waits for a test event
    When the step runs
    Then the runner gives "timed_out" within 1 second, and the cancel token of the step is set
    And the test sets the event, the step tries to open the intel store and gets StepCancelled, and the worker ends
    And the test opens the intel file as a writer at once
