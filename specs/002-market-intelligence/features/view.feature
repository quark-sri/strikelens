# Source: spec User Story 9, FR-061 to FR-067, SC-010; contracts/view.md; plan Key Design Point 8;
# decisions Q21 to Q26.
# Page models are pure (unit): they take read API results and give tables, chart series, header
# fields and messages. The view reader `view/data.py` maps the store errors (unit, fake read
# APIs). The rendered pages run in Streamlit AppTest (ui) with the FakeClock and temporary
# stores. The owner checks the charts in a browser (manual, quickstart Part B).
# Named state "full day" (builders.py): a spec 001 store with SPY and the sector ETFs, and an
# intel store with one snapshot of 2026-03-10 (revision 2, run ID "01JRUN", version "cfg1") with
# each result table, the brief of brief day 2026-03-11 (versions 1 and 2, version 2 late), and
# two runs.

@view
Feature: Local read-only view

  @TC-171 @unit @FR-064 @US9-AS1 @proposal-Q21 @proposal-Q26
  Scenario Outline: Each page model has the header of its result and only its own notices
    # Fails when a page hides which run, version or revision its numbers come from, or shows a notice of another section.
    Given the read API results of the named state "full day" with the notice "STALE_DATA" for "SPY" on the regime and the notice "STALE_DATA" for "XLE" on the rotation
    When the page model of "<page>" is built for "2026-03-10"
    Then the header shows <header>
    And the notices are <notices>
    And the last line is "Not investment advice."

    Examples:
      | page        | header                                                                                          | notices                       |
      | Regime      | data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2               | "STALE_DATA" for "SPY" only   |
      | Rotation    | data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2               | "STALE_DATA" for "XLE" only   |
      | Market data | symbol "SPY", date range, last complete session "2026-03-10", the as-of time                    | the spec 001 notices of SPY   |
      | Brief       | brief day "2026-03-11", version 2, data date "2026-03-10", version "cfg1", run ID, late "yes"   | none                          |
      | Runs        | no header; each row has run ID, kind, trigger, configuration version, data date, times, result  | none                          |

  @TC-172 @unit @FR-065 @US9-AS2 @proposal-Q22
  Scenario Outline: A date with no snapshot gives a message and no tables
    # Fails when the page raises an error, or shows numbers of another date as if they were for the asked date.
    Given the intel store has <stored>
    When the view reader reads the "<page>" page for "2026-03-10"
    Then the page shows <message>
    And the page has no tables and no header of another date

    Examples:
      | page    | stored                                           | message                                                 |
      | Regime  | snapshots of "2026-03-06" and "2026-03-09"       | "no snapshot for 2026-03-10" and "latest: 2026-03-09"   |
      | Breadth | a snapshot of "2026-03-12" only                  | "no snapshot for 2026-03-10" and "latest: 2026-03-12"   |
      | Regime  | no snapshot                                      | "no snapshot yet"                                       |
      | Regime  | a snapshot of "2026-03-10" of version "cfg0" only | "no snapshot yet"                                       |

  @TC-173 @unit @FR-066 @US9-AS3 @proposal-Q23 @proposal-Q24
  Scenario Outline: A store error gives a message after one read
    # Fails when the page waits for a job, retries in a loop, makes more reads after the error, or shows a traceback.
    Given the <api> read API raises <error> on the first call
    When the view reader reads the "<page>" page for "2026-03-10"
    Then the page shows <message>
    And the read API functions were called 1 time in total
    And the page has no tables and no traceback text

    Examples:
      | page        | api      | error                 | message                                                              |
      | Regime      | spec 002 | StoreBusyError        | "store busy, try again"                                              |
      | Regime      | spec 002 | StoreUnavailableError | "no market intelligence store yet: run \"strikelens intel analyze\"" |
      | Market data | spec 001 | StoreBusyError        | "market data store busy, try again"                                  |
      | Market data | spec 001 | StoreUnavailableError | "no market data store yet: run \"strikelens data backfill\""         |

  @TC-174 @unit @FR-067
  Scenario Outline: The view address is local by default and the option overrides the port
    # Fails when the view listens on all addresses by default, or the option does not win over the file.
    Given the view configuration <view>
    When I build the start command of "strikelens intel view" <option>
    Then the server address is "<host>" and the port is <port>

    Examples:
      | view                               | option        | host      | port |
      | is not set                         | with no port  | 127.0.0.1 | 8502 |
      | sets host "0.0.0.0" and port 9000  | with no port  | 0.0.0.0   | 9000 |
      | is not set                         | "--port 8600" | 127.0.0.1 | 8600 |
      | sets port 9000                     | "--port 8600" | 127.0.0.1 | 8600 |

  @TC-179 @unit @FR-063 @proposal-Q22
  Scenario Outline: The date picker starts on the latest snapshot
    # Fails when the page opens on today and shows the no-snapshot message although data exists.
    Given the intel store has <stored>
    When the view reader gives the default date of the "Regime" page
    Then the default date is <default>

    Examples:
      | stored                                      | default        |
      | snapshots of "2026-03-06" and "2026-03-09"  | "2026-03-09"   |
      | no snapshot                                 | no date        |

  @TC-180 @unit @FR-063 @SC-010 @US9-AS1 @proposal-Q25
  Scenario Outline: Each page model holds the read API values, rounded as in the brief
    # Fails when a page maps a field wrong, rounds in another way, drops a row, or draws a chart from other data.
    Given the read API results of the named state "full day"
    When the page model of "<page>" is built for "2026-03-10"
    Then the tables hold <rows> rows, each value equal to <read> after the brief rounding, with DECIMAL values as stored
    And the chart series equal <chart>

    Examples:
      | page                    | read                                                                           | rows                         | chart                                                   |
      | Market data             | get_daily_bars of SPY with "splits"                                            | 1 for each session           | the closes of get_daily_bars                            |
      | Regime                  | get_regime, with a pending state "downtrend" count 2 and stale "no"            | 1 and 1 for each change      | the closes, the 50 and 200 averages and the regime bands of get_regime_history |
      | Regime                  | get_regime_changes                                                             | 1 for each change            | none                                                    |
      | Breadth                 | get_breadth of SP500 and of NDX                                                | 1 for each index             | the A-D line of get_breadth                             |
      | Brief                   | get_brief and list_briefs                                                      | 1 for each version           | none                                                    |
      | Rotation                | get_rotation of sector and of industry                                         | 1 for each symbol            | the score and momentum points of get_rotation           |
      | Macro                   | the macro items of get_snapshot and get_macro_events for 30 days as of usable_from | 1 for each item and event | none                                                    |
      | Cross-asset and posture | get_cross_asset and get_posture                                                | 1 for each asset and vote    | none                                                    |
      | Sentiment               | get_sentiment                                                                  | 1                            | the VIX term structure of get_sentiment                 |
      | Runs                    | list_runs                                                                      | 1 for each run               | none                                                    |

  @TC-181 @unit @FR-063 @US9-AS1
  Scenario Outline: The brief page shows the chosen version and its flags
    # Fails when the page ignores the chosen version or hides the late or stale flag.
    Given the brief of brief day "2026-03-11" has version 1 (late "no", stale "no") and version 2 (late "yes", stale "no")
    When the page model of "Brief" is built for brief day "2026-03-11" with <choice>
    Then the page shows <result>

    Examples:
      | choice        | result                                                 |
      | no version    | version 2 with late "yes", and the versions list 1, 2  |
      | version 1     | version 1 with late "no", and the versions list 1, 2   |
      | version 3     | "no brief version 3 for 2026-03-11"                    |

  @TC-175 @ui @FR-063 @FR-064 @SC-010 @US9-AS1 @US9-AS4
  Scenario Outline: Each built page shows its page model
    # Fails when a rendered page shows another value than its page model, an empty table, no header or no disclaimer.
    Given an intel store and a spec 001 store with the named state "full day" and the FakeClock at "2026-03-11T12:00:00Z"
    When the app opens the page "<page>" for "2026-03-10"
    Then each rendered table is not empty and equals the table of the page model
    And the rendered header equals the header of the page model
    And the page ends with "Not investment advice."

    Examples:
      | page                    |
      | Market data             |
      | Regime                  |
      | Breadth                 |
      | Brief                   |
      | Rotation                |
      | Macro                   |
      | Cross-asset and posture |
      | Sentiment               |
      | Runs                    |

  @TC-182 @ui @FR-063
  Scenario: The menu lists exactly the built pages
    # Fails when a finished story has no page in the menu, or the menu shows a page that is not built.
    Given the list of built pages in "view/app.py"
    When the app starts
    Then the menu lists exactly the built pages, in the order of contracts/view.md
    And each page of a finished story in tasks.md is in the list

  @TC-176 @ui @FR-062 @US9-AS5
  Scenario: Opening the pages changes nothing
    # Fails when the view writes to a store, takes the writer lock, runs a job or calls a source.
    Given an intel store and a spec 001 store with the named state "full day"
    When the app opens each page for "2026-03-10", then for "2026-03-09", then the brief page with version 1, then the regime page for "2026-03-12"
    Then the sha256 of both store files is unchanged
    And no lock file and no ".wal" file exists next to either store
    And no intel_run row was added
    And no HTTP request was made

  @TC-184 @integration @FR-066 @FR-060 @US9-AS3 @proposal-Q24
  Scenario: A page does not wait for a job, and a job can write while the view is open
    # Fails when the page blocks while a job holds the store, or a view connection blocks the job.
    Given a real intel store
    When a writer holds the intel store and the view reader reads the "Regime" page
    Then the page shows "store busy, try again" within 2 seconds
    When the writer closes and the view reader reads the "Regime" page, and then a job opens the intel store as a writer
    Then the job opens the store with no StoreBusyError

  @TC-185 @api @FR-061 @FR-067
  Scenario Outline: The view command starts the view on the configured address
    # Fails when the command does not start the server, prints no address, opens a store as a writer, or accepts a bad port.
    Given the view configuration <view> and a fake server launcher
    When I run "strikelens intel view"
    Then <result>

    Examples:
      | view                  | result                                                                                                       |
      | is not set            | the launcher gets the view app, host "127.0.0.1" and port 8502; it prints "http://127.0.0.1:8502"; exit code 0; no store is opened as a writer |
      | sets port 0           | exit code 3 and the message "<file>: view.port: must be from 1 to 65535"                                       |
      | sets port "abc"       | exit code 3 and the message names "view.port"                                                                |

  @TC-177 @lint @FR-062
  Scenario: The view package imports only the read APIs
    # Fails when the view reads a store directly, calls a source, or a page reads past the view reader.
    When the import lint runs on "src/strikelens/view"
    Then it imports from the project only "strikelens.marketintel.api", "strikelens.marketintel.domain", "strikelens.marketdata.api", "strikelens.config", "strikelens.core" and "strikelens.view"
    And it imports no "duckdb", "httpx", "requests", and no store, job or adapter module
    And only "src/strikelens/view/data.py" imports the read APIs

  @TC-178 @manual @FR-063 @SC-010 @US9-AS1
  Scenario: The owner checks each built page in a browser
    # Fails when a chart is empty, unreadable or does not match its table, or the view accepts a remote connection.
    Given the real stores after a daily run
    When the owner runs "strikelens intel view" and opens each built page
    Then each chart has data for the data date and agrees with its table
    And a browser on another computer cannot open the view
