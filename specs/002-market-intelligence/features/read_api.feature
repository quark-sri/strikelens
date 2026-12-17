# Source: spec FR-048, FR-048a, FR-060; contracts/read-api.md; research R15.

@read-api
Feature: Read API for other features
  Other features read the results through one typed interface.

  @TC-120 @api @FR-048 @FR-007b
  Scenario Outline: The read gives the latest revision, or the one known at a time
    # Fails when an old revision is returned, or "known_at" leaks a later revision.
    Given the snapshot of "2026-03-09" has revision 1 made at "2026-03-09T21:30:00Z" and revision 2 made at "2026-03-10T21:30:00Z"
    When a feature calls get_snapshot for "2026-03-09" with known_at <known_at>
    Then the revision is <revision>

    Examples:
      | known_at             | revision |
      | none                 | 2        |
      | 2026-03-10T00:00:00Z | 1        |
      | 2026-03-09T21:30:00Z | 1        |
      | 2026-03-09T21:29:59Z | none     |

  @TC-121 @api @FR-048a @US8-AS6 @EC-dst
  Scenario Outline: A snapshot is usable from the next session open
    # Fails when "usable_from" is the data date close, which lets a backtest look ahead, or the made-time is missing.
    Given the snapshot of "<data_date>" was made at "2026-12-01T21:30:00Z"
    When a feature calls get_snapshot for "<data_date>"
    Then usable_from is "<usable_from>" and created_at is "2026-12-01T21:30:00Z"

    Examples:
      | data_date  | usable_from          |
      | 2026-03-09 | 2026-03-10T13:30:00Z |
      | 2026-11-25 | 2026-11-27T14:30:00Z |
      | 2026-03-06 | 2026-03-09T13:30:00Z |
      | 2026-10-30 | 2026-11-02T14:30:00Z |

  @TC-122 @api @FR-048
  Scenario: A date with no snapshot gives None and no error
    # Fails when a missing date raises an exception, or a near date is returned.
    Given snapshots exist for "2026-03-06" and "2026-03-09"
    When a feature calls get_regime for "2026-03-08"
    Then the answer is None

  @TC-123 @api @FR-048 @FR-011
  Scenario: Range reads are in date order
    # Fails when a range read misses a date, or regime changes are not listed.
    Given snapshots for 10 sessions with one regime change on session 6
    When a feature calls get_regime_history, get_breadth and get_regime_changes for the 10 sessions
    Then the regime history and the breadth have 10 rows in date order
    And the regime changes have 1 row for session 6

  @TC-124 @api @FR-027
  Scenario: A naive datetime is rejected
    # Fails when a datetime with no time zone is read as local time.
    When a feature calls get_macro_value for "CPIAUCSL" with a datetime that has no time zone
    Then the call raises "InvalidRequestError"

  @TC-125 @api @FR-060 @research-R15
  Scenario Outline: Store errors are typed
    # Fails when a busy or missing store gives None, which looks like "no data".
    Given "busy_retry_seconds" is [0] and <state>
    When a feature calls get_regime for "2026-03-09"
    Then the call raises "<error>"

    Examples:
      | state                                                              | error                 |
      | a writer connection in the test holds the store                    | StoreBusyError        |
      | the store file does not exist                                      | StoreUnavailableError |

  @TC-126 @api @FR-048
  Scenario: The configuration versions are listed with their date ranges
    # Fails when a backtest cannot find the version of an older history.
    Given histories for "cfg1" from "2017-01-03" to "2026-03-06" and "cfg2" from "2017-01-03" to "2026-03-09"
    When a feature calls list_config_versions
    Then it gives "cfg1" and "cfg2" with these first and last data dates

  @TC-127 @api @FR-048 @FR-031a
  Scenario Outline: Macro events as of a time give only the events known then
    # Fails when an unscheduled meeting appears in a backtest before it was known.
    Given an unscheduled Fed meeting on "2026-03-18" retrieved at "2026-03-16T20:00:00Z"
    When a feature calls get_macro_events for March 2026 as of "<as_of>"
    Then the meeting of "2026-03-18" is <listed>

    Examples:
      | as_of                | listed                |
      | 2026-03-16T12:00:00Z | not in the answer     |
      | 2026-03-16T20:00:00Z | in the answer         |
