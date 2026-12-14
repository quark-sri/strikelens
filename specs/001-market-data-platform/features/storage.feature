# Source: spec FR-006, FR-006a, FR-018, FR-022, FR-027, SC-008; data-model.md.

@storage
Feature: Storage
  The store keeps exact prices, one row for each key, and provenance on each row.
  Bad values are stored in quarantine; the quality checks find them, not the store.

  @TC-039 @integration @FR-006
  Scenario: Sub-penny prices are stored and read exactly
    # Fails when a float column or a float conversion changes the value.
    Given an empty temporary store
    When I write a bar with O 0.1234, H 0.1300, L 0.0001, C 0.1234 and read it back
    Then the prices are exactly Decimal 0.1234, 0.1300, 0.0001 and 0.1234

  @TC-040 @integration @FR-006 @FR-007 @FR-018
  Scenario Outline: The store rejects a duplicate key
    # Fails when the schema has no keys, so a defect stores one bar two times.
    Given an empty temporary store with <first>
    When I insert <second>
    Then the insert fails
    And the table holds exactly 1 row

    Examples:
      | first                                          | second                                     |
      | a daily bar for sid 1 on "2026-03-09"          | another daily bar for sid 1 on "2026-03-09" |
      | a split for sid 1 with ex-date "2024-06-10"    | another split for sid 1 on "2024-06-10"     |

  @TC-151 @integration @SC-008 @FR-022
  Scenario Outline: The store rejects a row with no provenance
    # Fails when a write path can store a bar with no source or time.
    Given an empty temporary store
    When I insert a daily bar with no <field>
    Then the insert fails
    And the daily bar table is empty

    Examples:
      | field        |
      | source       |
      | retrieved_at |

  @TC-187 @unit @FR-006a
  Scenario Outline: A vendor price with more than 4 decimals is quarantined
    # Fails when extra decimals are cut off silently.
    Given a vendor bar whose <price> is <value> and whose other prices have 4 decimals
    When I run the "too_many_decimals" check
    Then the result is <result>

    Examples:
      | price | value   | result                                                      |
      | close | 1.2345  | no finding                                                  |
      | close | 1.23456 | quarantine with the reason "price has more than 4 decimals" |
      | open  | 1.23456 | quarantine with the reason "price has more than 4 decimals" |
      | high  | 1.23456 | quarantine with the reason "price has more than 4 decimals" |
      | low   | 1.23456 | quarantine with the reason "price has more than 4 decimals" |
