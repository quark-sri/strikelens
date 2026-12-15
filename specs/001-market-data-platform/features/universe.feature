# Source: spec FR-001, FR-003, US5-AS4, EC-10, EC-11; data-model.md ticker_history.

@universe
Feature: Universe and security identity
  The universe is the union of index members, ETFs and the watchlist.
  Each security keeps one identity when its ticker changes.

  @TC-020 @unit @FR-001
  Scenario: The universe joins members, ETFs and the watchlist without duplicates
    # Fails when duplicates stay, or the watchlist or the ETFs are left out.
    Given on "2026-03-02" the members are SP500 "AAA, BBB", NDX "BBB, CCC" and R1000 "AAA, DDD"
    And the ETFs are "SPY, QQQ"
    And the watchlist is "AAA, SPY, WWW"
    When I resolve the universe for "2026-03-02"
    Then the universe is exactly "AAA, BBB, CCC, DDD, SPY, QQQ, WWW"

  @TC-021 @unit @FR-001 @EC-11
  Scenario: A configured index list limits the universe and ETFs need no membership
    # Fails when the index list is ignored, or ETFs are dropped.
    Given on "2026-03-02" the members are SP500 "AAA, BBB", NDX "BBB, CCC" and R1000 "AAA, DDD"
    And the ETFs are "SPY, QQQ"
    And the watchlist is "AAA, SPY"
    And the configured indexes are "SP500"
    When I resolve the universe for "2026-03-02"
    Then the universe is exactly "AAA, BBB, SPY, QQQ"
    And no SURVIVORSHIP_BIAS notice comes from an ETF

  @TC-022 @unit @FR-003
  Scenario Outline: A re-used ticker resolves to the right security on each date
    # Fails when the latest owner is used for past dates, or a period limit is on the wrong side.
    Given "ABC" is sid 1 from "2016-12-15" to "2018-05-01" exclusive
    And "ABC" is sid 2 from "2022-01-03"
    When I resolve "ABC" on "<date>"
    Then the result is <sid>

    Examples:
      | date       | sid   |
      | 2017-06-01 | sid 1 |
      | 2018-04-30 | sid 1 |
      | 2018-05-01 | none  |
      | 2020-01-02 | none  |
      | 2022-01-02 | none  |
      | 2022-01-03 | sid 2 |
      | 2022-06-01 | sid 2 |

  @TC-023 @unit @FR-003
  Scenario Outline: Overlapping ticker periods are rejected
    # Fails when two securities own one ticker, or one security has two tickers on one date.
    Given <existing>
    When I add <new>
    Then the change is rejected
    And the ticker history does not change

    Examples:
      | existing                                             | new                                |
      | "ABC" is sid 1 from "2016-12-15" with no end         | "ABC" as sid 2 from "2020-01-02"   |
      | "ABC" is sid 1 from "2016-12-15" to "2020-01-02"     | "ABD" as sid 1 from "2019-06-03"   |

  @TC-024 @integration @FR-003 @US5-AS4 @EC-10
  Scenario: A ticker change keeps one continuous history
    # Fails when history is keyed by the ticker text.
    Given the clock is frozen at "2022-06-13T22:00:00Z"
    And sid 7 is "OLDCO" until "2022-06-09" and "NEWCO" from "2022-06-09"
    And sid 7 has raw daily bars from "2022-06-06" to "2022-06-13" under both tickers
    When I read the daily bars of NEWCO from "2022-06-06" to "2022-06-13" with adjustment "raw"
    Then I get 6 bars, all with sid 7 and symbol "NEWCO"
    And there are no notices
