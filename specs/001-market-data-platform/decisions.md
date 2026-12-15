# Decisions: Market Data Platform

This file is the one place for open questions and owner decisions of this feature. Other files
refer to the IDs. They do not copy the text.

How to use it:

- When a question comes up, add a row with the status `open` and a proposal.
- When the owner decides, set the status to `decided`, write the answer, and change the files
  in "Changes" through Spec Kit. Then remove "Proposal (Qn)" from the blocked cases.
- Status values: `open`, `decided`, `done` (all changes are made).
- 2026-12-15: the owner accepted all proposals. Spec and plan files are changed. Status `done`
  is set after review round 2.

| ID | Question | Proposal | Changes | Blocks | Status |
|----|----------|----------|---------|--------|--------|
| Q1 | Is a difference of exactly 1.0% (FR-025a) or 0.5% (FR-021c) inside the tolerance? | Yes: "within" means ≤. | spec FR-021c, FR-025a | TC-157 | done |
| Q2 | EC-9 cannot occur: the clock changes on a Sunday. | Change EC-9 to "the first early close after a time change". | spec EC-9 | — | done |
| Q3 | Hour bars from the vendor start at the clock hour, before the open. Drop, keep, or build them from 5-minute bars? | Build from 5-minute bars that start at the open. | spec FR-009, research | TC-130 | done |
| Q4 | What happens to a vendor price with 5 or more decimals? | Quarantine with a reason. | spec FR-006 | — | done |
| Q5 | The primary has a split and the fallback has no record. | A `warning` finding. | research R3 | TC-050 | done |
| Q6 | Must the configuration reject a source that is not on a list of free sources? | No. Keep the rule in the docs. | spec FR-021a | — | done |
| Q7 | After a merger, which history does the surviving ticker show? | Its own history only. | spec EC-10 | — | done |
| Q8 | Is a session closed at exactly its close time? | Yes. | contracts calendar | TC-079 | done |
| Q9 | Is `intraday_days` in calendar days or sessions? | Calendar days. | contracts/config.md | TC-134 | done |
| Q10 | The spec says a missing adjustment gives an error that lists the 3 values. The contract says a plain `TypeError`. | Follow the spec: raise `InvalidRequestError` with the values. | contracts/read-api.md Rule 1 | TC-101, TC-102, TC-135 | done |
| Q11 | The data model blocks bad prices in the store, but quarantine must keep the bad values. | Store bad bars with `quality_status` `quarantined`. The store enforces only keys, enums and provenance. | data-model.md `daily_bar` | TC-040, TC-067, TC-084, TC-088 | done |
| Q12 | An action known before its ex-date can change prices too early. | Use an action when `known_at ≤ as_of` and the ex-date session has opened. | contracts/read-api.md Rule 4 | TC-034 | done |
| Q13 | In the summary, does "stale" mean old data or a frozen price? Are the groups exclusive? | "Current" and "stale" use freshness and are exclusive. Gaps, quarantine and stale price are flags. | spec FR-031 | TC-122, TC-161 | done |
| Q14 | Must a Saturday run fetch a missed Friday? Must a closed-day run ask for new corporate actions? | Yes to the first. No to the second. | spec US4-AS4, FR-017 | TC-091, TC-093 | done |
| Q15 | Which previous close is the base of the large-move check after an action, a gap or a quarantined bar? | The previous close adjusted for the day's action; after a gap, the last readable close. | spec FR-025, research R11 | TC-047 | done |
| Q16 | Must the fallback show the same move, or only the same close? | The same move. | spec FR-025a | TC-048 | done |
| Q17 | Does a stored quarantined bar count as `added`? | No. | data-model.md `ingestion_run` | TC-066, TC-159 | done |
| Q18 | Which rounding mode gives 6 decimals? | `ROUND_HALF_EVEN`. | research R4 | TC-036 | done |
| Q19 | Must the refresh wait `min_delay_minutes` after the close? | Yes. | plan, research R1 | TC-091 | done |
| Q20 | Which recent sessions does a refresh fetch again to find corrections? Which key sets it? | The last 5 sessions; key `refresh.recheck_sessions`. | contracts/config.md | TC-095, TC-181 | done |
| Q21 | Is the stale flag for each symbol? Does it apply to a range that ends early, or to a delisted symbol? | For each symbol. No for an early end. No for a delisted symbol. | spec FR-032b, read-api Rule 3 | TC-103, TC-114, TC-160 | done |
| Q22 | Were the real S&P 500 and Nasdaq 100 counts inside 500–505 and 100–103 for all 10 years? | Check the real history before the build. | research R6 | TC-111, TC-112 | done |
| Q23 | Typer gives exit code 2 for a usage error, but 2 means "run failed". | Use 64 for a usage error. | contracts/cli.md | TC-089 | done |
| Q24 | Constitution VI wants the data date in each run record. | Add `data_date` to `ingestion_run`. | data-model.md | — | done |
| Q25 | Is the plain string `"splits"` accepted as `SPLITS`? | Yes. | contracts/read-api.md | TC-102 | done |
| Q26 | The reason text of each check is not in one place. | Add one list to research R11. | research R11 | TC-046, TC-050, TC-088, TC-153 | done |
| Q27 | What does a resume do when there is nothing to resume, or the configuration changed? | Nothing to resume: message and exit 0. Changed configuration: stop with a message. | contracts/cli.md | TC-167 | done |
| Q28 | After an owner replace, is the new bar `clean`? | Yes. | data-model.md | TC-087 | done |
| Q29 | What must the membership build do with a change on a non-session date, or a snapshot with an unknown ticker? | Move the change to the next session. Reject the unknown ticker with a warning. | spec FR-013a, FR-013b | — | done |
| Q31 | Which reads give the survivorship warning? | `get_index_members` and `get_universe`. Also `HISTORY_NOT_AVAILABLE` on members with no history. | contracts/read-api.md Rule 5 | TC-115, TC-177 | done |
| Q32 | Which `last_complete_session` does a read of several symbols give? | The earliest date over the symbols that are not delisted. | data-model.md, read-api Rule 5a | TC-103 | done (proposal; owner may change) |
| Q33 | FR-008a and read-api Rule 5 disagree on the survivorship notice. | Only member and universe reads give `SURVIVORSHIP_BIAS`. Member and bar reads give `HISTORY_NOT_AVAILABLE` for a symbol with no history. | spec FR-008a, read-api Rule 5 | TC-115, TC-196 | done (proposal; owner may change) |
| Q34 | What makes history status complete, partial or not available? | Rule in data-model.md `security.history_status`. | data-model.md | TC-114, TC-182, TC-186 | done (proposal; owner may change) |
| Q35 | Is a fetch at exactly close plus the delay allowed? | Yes ("at or after"). | spec FR-019a | TC-091 | done (proposal; owner may change) |
| Q36 | From where are the recheck sessions counted? | Back from the last stored session. | spec FR-020a, config.md | TC-090, TC-095, TC-175 | done (proposal; owner may change) |
| Q37 | Which close is the base of the cross-check percentage? | The primary close. | spec FR-021d | TC-157 | done (proposal; owner may change) |
| Q38 | What does a read say about a quarantined corporate action? What is a 1-hour bar with a bad 5-minute bar? | A `QUARANTINED_ACTION` notice. No 1-hour bar is built for that hour. | spec FR-028a, FR-009a, read-api | TC-162, TC-197 | done (proposal; owner may change) |
| Q39 | TC-180 gave today's list "XYZ, ABC" with only "ABC removed" in 2020. By FR-013d that list is not consistent, so the build must stop. | Fixed in implement: the Given adds the 2022 re-add of ABC, as in TC-110. The expected values do not change. | spec FR-013d, FR-014 | TC-180 | done |
| Q40 | The real file formats of the change lists and the ETF holdings file are not recorded yet. | The parsers read a JSON change list (vendor date formats) and an iShares-style CSV. Fix the field names when task T008 records the real files. | research R6, contracts/config.md | TC-118, TC-173 | open (owner, T008) |
