# Source: spec US8, FR-003, FR-004, FR-006, FR-007, FR-007b, FR-049 to FR-050a, SC-005, SC-006,
# SC-008; research R2, R13; data-model "snapshot".

@history
Feature: Snapshots, revisions and the history build
  The system stores one snapshot for each data date and configuration version, adds a
  revision when inputs change, and builds the history with the same rules as the daily run.

  @TC-100 @integration @FR-007 @EC-rerun
  Scenario: A second analysis with the same inputs changes nothing
    # Fails when a re-run writes a second snapshot or changes a stored value.
    Given the snapshot of "2026-03-09" revision 1 exists
    When the daily analysis runs again for "2026-03-09" with the same inputs
    Then the store has only revision 1 and its rows did not change
    And the run result is "no_change"

  @TC-101 @integration @FR-007b @EC-late-bars
  Scenario: Changed inputs add a revision and keep the first one
    # Fails when a late bar never reaches the snapshot, or the first revision is lost.
    Given the snapshot of "2026-03-09" revision 1 was made with 590 of 600 member bars
    And the 10 late bars arrive
    When the daily analysis runs again for "2026-03-09"
    Then revision 2 exists with coverage 100% and revision 1 did not change

  @TC-102 @integration @FR-049 @US8-AS1 @proposal-Q3
  Scenario: The history build makes one snapshot for each session after the warm-up
    # Fails when a session is skipped or a snapshot is made inside the warm-up.
    Given a spec 001 history of 400 sessions
    When the owner runs "strikelens intel history build"
    Then the store has one snapshot for each of the last 148 sessions and none for the first 252

  @TC-103 @integration @FR-049 @US8-AS2 @SC-005 @proposal-Q3
  Scenario: The history build gives the same results as the daily runs
    # Fails when the two code paths differ, for example in the regime state or the A-D line.
    Given a recorded market of 20 members and 300 sessions with no late inputs
    When I run the daily analysis for each of the last 30 sessions in order, in store A
    And I run the history build in store B
    Then the regime and the breadth of each of the 30 sessions are the same in A and B

  @TC-104 @integration @FR-049a @US8-AS5 @SC-005 @proposal-Q10
  Scenario Outline: Late inputs give a notice with their counts
    # Fails when a late input is hidden, or a normal evening bar counts as late.
    # The cutoff is the open of the next session, 2026-02-11T14:30:00Z.
    Given for session "2026-02-10" <inputs>
    When the history build makes the snapshot of "2026-02-10" on the spec 001 store builder through open_reader
    Then the notice "LATE_INPUT" is <notice>

    Examples:
      | inputs                                                                                                       | notice                                                |
      | a bar retrieved "2026-02-12T21:00:00Z", a quarantine decision of "2026-02-13T15:00:00Z" and a split known "2026-02-20T21:00:00Z" with ex-date "2026-02-10" | present with late bars 1, late decisions 1, late splits 1 |
      | all bars retrieved "2026-02-10T22:00:00Z"                                                                    | absent                                                |
      | a bar retrieved "2026-02-11T14:30:00Z"                                                                       | absent                                                |
      | a bar retrieved "2026-02-11T14:31:00Z"                                                                       | present with late bars 1, late decisions 0, late splits 0 |

  @TC-105 @integration @FR-049 @US8-AS7
  Scenario Outline: Breadth uses the company that was the member on each date
    # Fails when a member is read once by today's ticker owner.
    # Uses the spec 001 store builder and open_reader, not the fake reader.
    Given the spec 001 store with <case>
    When the history build runs
    Then breadth on "<date>" uses the closes of the security "<sid>"

    Examples:
      | case                                                                         | date       | sid      |
      | member OLD1 was renamed NEW1 on "2025-06-02"                                  | 2025-05-30 | sid-old1 |
      | member OLD1 was renamed NEW1 on "2025-06-02"                                  | 2025-06-02 | sid-old1 |
      | ticker REU left the index on "2024-01-02" and another company uses REU since "2025-01-02" | 2023-12-29 | sid-reu-a |

  @TC-106 @integration @FR-050 @US8-AS4
  Scenario: A rebuild with a new configuration keeps the old history
    # Fails when the rebuild deletes or overwrites the rows of the old version.
    Given a history for configuration version "cfg1"
    And the owner changes "confirm_sessions" to 5
    When the owner runs "strikelens intel history build --rebuild"
    Then the store has a history for "cfg2" and the rows of "cfg1" did not change

  @TC-107 @integration @FR-050a @proposal-Q3
  Scenario: A new configuration version builds its history first
    # Fails when the daily run of a new version has no regime replay or A-D base.
    Given a spec 001 history of 300 sessions ending "2026-03-09", a history for "cfg1", and the configuration changed to "cfg2"
    When the daily analysis runs for "2026-03-09"
    Then the store has 48 snapshots of "cfg2", one for each session after the warm-up up to "2026-03-09"

  @TC-108 @integration @FR-003 @SC-006
  Scenario: A snapshot uses no data from after its data date
    # Fails when a result reads a bar, a macro value or a VIX value that was not available on the data date.
    # Uses the spec 001 store builder and open_reader, so the real as_of rule is tested.
    Given store pair A has history up to "2026-03-09"
    And store pair B is a copy of A plus sentinel rows dated "2026-03-10": bars with closes 10 times higher, VIX 99 and a CPI release of 999.0
    When the daily analysis runs for "2026-03-09" with the frozen clock "2026-03-09T21:30:00Z" on A and on B
    Then the snapshot of B equals the snapshot of A in each result field
    And the macro reads use as of "2026-03-09T21:30:00Z"

  @TC-109 @integration @FR-006
  Scenario: Spec 001 notices pass to the results that use the input
    # Fails when a stale or quarantined input looks clean in the results.
    Given the spec 001 store builder with a stale XLE and a quarantined bar of a breadth member, read through open_reader
    When the daily analysis runs
    Then the rotation rank of XLE has "STALE_DATA" and the breadth result has "QUARANTINED_GAP"

  @TC-110 @integration @FR-004
  Scenario: Each run records its run ID, version, data date, times and result
    # Fails when a run has no record, so the owner cannot audit it.
    Given a fake source that moves the fake clock 2 seconds when the analysis calls it
    When the daily analysis runs for "2026-03-09" at "2026-03-09T21:30:00Z"
    Then an "intel_run" row has a ULID run ID, the config version, the data date "2026-03-09", the start "2026-03-09T21:30:00Z", the end "2026-03-09T21:30:02Z" and the result "ok"

  @TC-111 @integration @SC-008 @slow
  Scenario: The daily analysis of a full-size universe ends inside the SC-008 limit
    # Fails when the daily run reads too much data or loops in Python over each value.
    Given a synthetic store of 600 members and 300 sessions
    When the daily analysis runs for the last session
    Then it ends in less than 10 minutes, and the test records the measured time
    And the test reports a warning when the time is 60 seconds or more
