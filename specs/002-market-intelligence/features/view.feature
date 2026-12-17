# Source: spec User Story 9, FR-061 to FR-067, SC-010; contracts/view.md; plan Key Design Point 8;
# decisions Q21 to Q26 and Q28 to Q31.
# Page models are pure (unit): they take read API results and give tables, chart series, header
# fields and messages. The view reader `view/data.py` maps the store errors (unit, fake read
# APIs). The rendered pages run in Streamlit AppTest (ui) with the FakeClock and temporary
# stores. The owner checks the charts in a browser (manual, quickstart Part B).
# Named state "full day" (builders.py): a spec 001 store with the bars of SPY and the sector
# ETFs for each session from 2026-01-27 to 2026-03-10 (fewer than 252 sessions, so the range of
# decisions Q30 starts at 2026-01-27), and an intel store with one snapshot of 2026-03-10
# (revision 2, run ID "01JRUN", version "cfg1") with each result table, the brief of brief day
# 2026-03-11 for data date 2026-03-10 (run ID "01JBRF"; version 1: late "no", stale "no";
# version 2: late "yes", stale "yes"), and two runs. The FakeClock is at 2026-03-11T12:00:00Z.

@view
Feature: Local read-only view

  @TC-171 @unit @FR-064 @US9-AS1
  Scenario Outline: Each page model has the header of its result and only its own notices
    # Fails when a page hides which run, version or revision its numbers come from, or shows a notice of another section.
    Given the read API results of the named state "full day" with the notice "STALE_DATA" for "SPY" on the regime and the notice "STALE_DATA" for "XLE" on the rotation
    When the page model of "<page>" is built for "2026-03-10"
    Then the header shows <header>
    And the notices are <notices>
    And the last line is "Not investment advice."

    Examples:
      | page        | header                                                                                          | notices                       |
      | Regime                  | data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2 | "STALE_DATA" for "SPY" only |
      | Rotation                | data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2 | "STALE_DATA" for "XLE" only |
      | Breadth                 | data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2 | none                        |
      | Macro                   | data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2 | none                        |
      | Cross-asset and posture | data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2 | none                        |
      | Sentiment               | data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2 | none                        |
      | Market data             | symbol "SPY", from "2026-01-27" to "2026-03-10", last complete session "2026-03-10", as of "2026-03-11T12:00:00Z" | the spec 001 notices of SPY |
      | Brief                   | brief day "2026-03-11", version 2, data date "2026-03-10", configuration version "cfg1", run ID "01JBRF", late "yes", stale "yes" | none |
      | Runs        | no header; each row has run ID, kind, trigger, configuration version, data date, times, result  | none                          |

  @TC-172 @unit @FR-065 @US9-AS2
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

  @TC-186 @unit @FR-065 @US9-AS1
  Scenario: A section that is not available shows its reason with the header
    # Fails when the page shows an empty table, fails, or hides the header when one section of the snapshot is not available.
    Given the read API results of the named state "full day" with the sentiment section not available with the reason "VIX source failed"
    When the page model of "Sentiment" is built for "2026-03-10"
    Then the page shows "sentiment: not available" and "VIX source failed"
    And the header shows data date "2026-03-10", run ID "01JRUN", configuration version "cfg1", revision 2
    And the page has no tables

  @TC-173 @unit @FR-066 @US9-AS3
  Scenario Outline: A store error gives a message after one read
    # Fails when the page waits for a job, retries in a loop, makes more reads after the error, or shows a traceback.
    Given the <api> read API raises <error> on the first call, and the store file <file>
    When the view reader reads the "<page>" page for "2026-03-10"
    Then the page shows <message>
    And the read API functions were called 1 time in total
    And the page has no tables and no traceback text

    Examples:
      | page        | api      | error                 | file           | message                                                              |
      | Regime      | spec 002 | StoreBusyError        | exists         | "store busy, try again"                                              |
      | Regime      | spec 002 | StoreUnavailableError | does not exist | "no market intelligence store yet: run \"strikelens intel analyze\"" |
      | Market data | spec 001 | StoreUnavailableError | exists         | "market data store busy or unreadable, try again"                    |
      | Market data | spec 001 | StoreUnavailableError | does not exist | "no market data store yet: run \"strikelens data backfill\""         |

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

  @TC-179 @unit @FR-063
  Scenario Outline: The date picker starts on the latest snapshot
    # Fails when the page opens on today and shows the no-snapshot message although data exists.
    Given the intel store has <stored>
    When the view reader gives the default date of the "Regime" page
    Then the default date is <default>

    Examples:
      | stored                                      | default        |
      | snapshots of "2026-03-06" and "2026-03-09"  | "2026-03-09"   |
      | no snapshot                                 | no date        |
      | a snapshot of version "cfg0" only           | no date        |

  @TC-180 @unit @FR-063 @SC-010 @US9-AS1
  Scenario Outline: Each page model holds the read API values, rounded as in the brief
    # Fails when a page maps a field wrong, rounds in another way, drops a row, or draws a chart from other data.
    Given the read API results of the named state "full day"
    When the page model of "<page>" is built for "2026-03-10"
    Then the tables hold <rows> rows, each value equal to <read> after the brief rounding, with DECIMAL values as stored
    And the first row has the literal values of the named state, written in the test
    And the chart series equal <chart>

    Examples:
      | page                    | read                                                                           | rows                         | chart                                                   |
      | Market data             | get_daily_bars of SPY with "splits" from "2026-01-27" to "2026-03-10"           | 1 for each session           | the closes of get_daily_bars                            |
      | Regime                  | get_regime, with a pending state "downtrend" count 2 and stale "no"            | 1                            | the closes of get_daily_bars of SPY from "2026-01-27" to "2026-03-10", the 50 and 200 averages, and the regime bands of get_regime_history for the same range |
      | Regime                  | get_regime_changes                                                             | 1 for each change            | none                                                    |
      | Breadth                 | get_breadth of SP500 and of NDX from "2026-01-27" to "2026-03-10"              | 2 (1 for each index; one snapshot) | the A-D line of get_breadth                             |
      | Brief                   | list_briefs and get_brief of the brief for data date "2026-03-10"              | 1 for each version           | none                                                    |
      | Rotation                | get_rotation of sector and of industry                                         | 1 for each symbol            | the score and momentum points of get_rotation           |
      | Macro                   | the macro items of get_snapshot and get_macro_events for 30 days as of usable_from | 1 for each item and event | none                                                    |
      | Cross-asset and posture | get_cross_asset and get_posture                                                | 1 for each asset and vote    | none                                                    |
      | Sentiment               | get_sentiment                                                                  | 1                            | the VIX term structure of get_sentiment                 |
      | Runs                    | list_runs                                                                      | 1 for each run               | none                                                    |

  @TC-181 @unit @FR-063 @US9-AS1
  Scenario Outline: The brief page shows the chosen version and its flags
    # Fails when the page ignores the chosen version or hides the late or stale flag.
    Given the brief of brief day "2026-03-11" for data date "2026-03-10" has version 1 (late "no", stale "no") and version 2 (late "yes", stale "yes")
    When the page model of "Brief" is built for data date <date> with <choice>
    Then the page shows <result>

    Examples:
      | date         | choice     | result                                                              |
      | "2026-03-10" | no version | version 2 with late "yes" and stale "yes", and the versions list 1, 2 |
      | "2026-03-10" | version 1  | version 1 with late "no" and stale "no", and the versions list 1, 2   |
      | "2026-03-10" | version 3  | "no brief version 3 for 2026-03-11"                                 |
      | "2026-03-09" | no version | "no brief for data date 2026-03-09"                                 |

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
    Given the expected page list, written in the test as a literal and updated by each page task
    When the app starts
    Then the menu lists exactly the pages of the expected list, in its order

  @TC-176 @ui @FR-062 @US9-AS5
  Scenario: Opening the pages changes nothing
    # Fails when the view writes to a store, takes the writer lock, runs a job or calls a source.
    Given an intel store and a spec 001 store with the named state "full day"
    When the app opens each page for "2026-03-10", then for "2026-03-09", then the brief page with version 1, then the regime page for "2026-03-12"
    Then the sha256 of both store files is unchanged
    And no lock file and no ".wal" file exists next to either store
    And no intel_run row was added
    And no HTTP request was made

  @TC-184 @integration @FR-066 @FR-060 @US9-AS3
  Scenario: A page does not wait for a job, and a job can write while the view is open
    # Fails when the page blocks while a job holds the store, or a view connection blocks the job.
    Given a real intel store and a real spec 001 store
    When a writer holds the intel store and the view reader reads the "Regime" page
    Then the page shows "store busy, try again" within 2 seconds
    When a writer holds the spec 001 store and the view reader reads the "Market data" page
    Then the page shows "market data store busy or unreadable, try again" within 2 seconds
    When the writers close, the view reader reads the "Regime" page and the "Market data" page, and then a job opens the intel store as a writer and a spec 001 refresh opens the spec 001 store as a writer
    Then both jobs open their store with no lock error

  @TC-185 @api @FR-061 @FR-067
  Scenario Outline: The view command starts the view on the configured address
    # Fails when the command does not start the server, prints no address, opens a store as a writer, or accepts a bad port.
    Given the view configuration <view> and a fake server launcher
    When I run "strikelens intel view"
    Then <result>

    Examples:
      | view                  | result                                                                                                       |
      | is not set            | the launcher gets the view app, host "127.0.0.1" and port 8502; it prints "http://127.0.0.1:8502"; exit code 0; no store is opened as a writer |
      | sets port 0           | exit code 3 and the message "marketintel.yaml: view.port: must be from 1 to 65535"                           |
      | is not set, and the option "--port 0" is given | exit code 3 and a message that names "--port" and "must be from 1 to 65535"   |

  @TC-187 @unit @FR-063
  Scenario: The tables and charts show at most 252 sessions
    # Fails when a page shows every stored session, or cuts the range at the wrong end.
    Given a spec 001 store with the bars of SPY for 260 sessions up to "2026-03-10"
    When the page model of "Market data" is built for "2026-03-10"
    Then the table and the chart hold 252 rows
    And the first row is the 252nd session back from "2026-03-10", and the last row is "2026-03-10"

  @TC-188 @unit @FR-067
  Scenario Outline: The view host and port values are checked
    # Fails when a good address is rejected, or a bad host or port starts the view.
    Given the view configuration text <value>
    When the view settings are read <option>
    Then <result>

    Examples:
      | value                 | option        | result                                                           |
      | "view: {port: 1}"     | with no port  | the port is 1                                                    |
      | "view: {port: 65535}" | with no port  | the port is 65535                                                |
      | "view: {port: 65536}" | with no port  | ConfigError "marketintel.yaml: view.port: must be from 1 to 65535" |
      | "view: {port: abc}"   | with no port  | ConfigError that starts with "marketintel.yaml: view.port: "      |
      | is empty              | "--port 0"    | an error that names "--port" and "must be from 1 to 65535"        |
      | is empty              | "--port 65536" | an error that names "--port" and "must be from 1 to 65535"       |
      | "view: {host: localhost}" | with no port | the host is "localhost"                                        |
      | "view: {host: '::1'}" | with no port  | the host is "::1"                                                |
      | "view: {host: my host}" | with no port | ConfigError that starts with "marketintel.yaml: view.host: "    |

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
