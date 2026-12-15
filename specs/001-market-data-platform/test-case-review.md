# Test Case Review: Market Data Platform

**Date**: 2026-12-15 · **Rounds**: 2 · **Verdict**: ACCEPT
**Reviewers**: testcase-reviewer, domain-oracle-reviewer, test-automation-architect (independent subagents)

Round 1 gave ESCALATE (spec issues). The owner decided Q1 to Q31. Round 2 ran on the Gherkin
feature files. Its majors are fixed as the reviewers proposed, and its spec issues are decided as
Q32 to Q38 (proposals applied; the owner may change them). No round 3 ran: the fixes apply the
reviewers' own proposals. The round 1 record follows the round 2 section.

## Round 2

All round 1 blockers and majors are closed (each reviewer checked).

| ID | Reviewer | Severity | Scenario | Finding | Fix | Status |
|----|----------|----------|----------|---------|-----|--------|
| TA-12 | architect | major | all | pytest-bdd tags fail `--strict-markers`. | Convention: `pytest_bdd_apply_tag` maps tags to `tc` and `req` markers. | fixed (index conventions; a setup task) |
| TA-13 | architect | major | all | Unit and integration scenarios have no binding filter and no traceability check. | Convention: bind only `@api`/`@ui`; a CI traceability script. | fixed (index conventions; a setup task) |
| TR2-1 | testcase | major | TC-037 | The property was inverted. | adjusted ≈ raw × factor. | fixed |
| TR2-2, DO-3 | both | major | TC-090, TC-091, TC-095 | Plans ignored the recheck sessions. No row at close + delay. No row outside the recheck window. | New and recheck sessions asserted apart; recheck 0 in TC-091; 20:15:00Z row; 6th-session row (Q35, Q36). | fixed |
| TR2-3, DO-1 | both | major | TC-103 | `last_complete_session` for several symbols was not defined. | Q32: the earliest date. Given reworded. | fixed |
| TR2-4, DO-2 | both | major | TC-115 | FR-008a and Rule 5 disagreed. Two behaviors in one scenario. | Q33. Split into TC-115 (bars) and TC-196 (members). | fixed |
| TR2-5 | testcase | major | TC-175 | No clock; `changed_at` not asserted. | Clock 2025-11-28T22:00Z; literal `changed_at`. | fixed |
| TR2-6 | testcase | major | TC-186, TC-114, TC-182 | No rule for history status. | Q34: rule in data-model.md. | fixed |
| TR2-7, DO-9, TA-20 | all | major | index | Traceability, gaps and status out of date. | Table made from the tags; gaps and status updated. | fixed |
| TR2-8 | testcase | major | TC-113, TC-117, TC-177, TC-189, TC-195, TC-169 | Clock earlier than the data. | Clocks set in each scenario. | fixed |
| TR2-9, DO-5 | both | major | TC-088, TC-187 | FR-006a not wired in the run; open/high/low not checked. | TC-088 rows 13 and 14; original value kept; TC-187 rows. | fixed |
| DO-4 | oracle | major | TC-047 | No base row after a quarantined bar. | Row added. | fixed |
| DO-6 | oracle | major | TC-162 | A quarantined action was left out silently. | Q38: `QUARANTINED_ACTION` notice; `@FR-028a` tags. | fixed |
| TA-14 | architect | minor | TC-122, TC-180, TC-021, TC-043 | Data from another scenario. | Data in the scenario or a named builder state. | fixed |
| TA-16 | architect | minor | read-api | Background clock set again. | Background removed. | fixed |
| TA-17, TR2-10 | both | minor | TC-102, TC-103 | One ID on several scenarios. | New IDs TC-191 to TC-194. | fixed |
| TA-18 | architect | minor | TC-117, TC-103 | Rule rows on api. | Rule rows to unit TC-195; one api scenario each. | fixed |
| TA-19 | architect | minor | TC-001, TC-057, TC-078 | File and lint cases counted as unit. | TC-001 to integration; TC-057 and TC-078 tagged `@lint`. | fixed |
| DO-7, DO-8, DO-10 | oracle | minor | TC-157, TC-048, TC-130 | Missing boundary rows and 1-hour wiring. | Rows added (Q37); 1-hour assert; TC-197 for a bad 5-minute bar. | fixed |
| TR2-11 | testcase | minor | TC-052, TC-089, TC-170, TC-174 | Mixed behaviors, placeholder steps. | TC-052 fixed. The others change in implement (CLAUDE.md "BDD levels"). | partly fixed |
| TA-15 | architect | minor | outlines with whole-step placeholders | Steps cannot be reused. | Change in implement. | deferred |
| TR2-12, TR2-13 | testcase | minor | TC-066, TC-098, TC-158, TC-021, TC-033, TC-035 | Literal values and oracle details. | TC-120 and TC-135 fixed; the others in implement. | partly fixed |

Pyramid after round 2: see [test-cases.md](./test-cases.md). Unit is below its range for the
reason given there (the calendar cases); the architect accepted this reason.

## Round 1

## Summary

Findings after merge (duplicates between reviewers are counted once).

| Severity | Found | Fixed | Open (owner decision) |
|----------|-------|-------|------|
| blocker | 4 | 2 | 2 |
| major | 24 | 18 | 6 |
| minor | 24 | 22 | 2 |

## Final test pyramid

| Layer | Cases | Share | Target | In range |
|-------|-------|-------|--------|----------|
| unit | 65 | 47% | 50–80% | no — 7 calendar cases are integration by the layer definition; as unit the share is 52%. Reason given by the test automation architect (TA-1). |
| integration | 47 | 34% | 10–35% | yes |
| api | 26 | 19% | 5–25% | yes |
| ui | 0 | 0% | 0–10% | yes (no web UI) |
| manual | 3 | — | — | not counted |

Round 0 was 47 / 42 / 14 (103 cases). Round 1 adds 36 cases, retires TC-083, moves TC-060,
TC-061 to unit, TC-056 to integration and TC-093 to api, and splits TC-062 and TC-098.

## Findings

| ID | Reviewer | Severity | Test case | Finding | Fix | Status |
|----|----------|----------|-----------|---------|-----|--------|
| TR-1 / DO-2 | TR, DO | blocker | TC-102, TC-135 | A bare `TypeError` does not name the three values that FR-032a requires. | Cases now follow the spec. Contract Rule 1 conflicts. | open — Q10 |
| TR-2 | TR | blocker | TC-040, TC-067, TC-084 | The store rejects H<L, but bad bars must be stored as quarantined. | TC-040 split into key cases; TC-151 added; OHLC rules are quality checks. | open — Q11 (data-model change) |
| TR-3 / DO-1 | TR, DO | blocker | TC-034 | Expected an adjustment built from data not known at `as_of`. | Dates fixed; `known_at` boundary kept; ex-date boundary added. | fixed (ex-date rule: Q12) |
| TR-4 | TR | blocker | TC-092, TC-097, TC-063 | "Nothing changed" included the `ingestion_run` row that FR-023 requires. | Run row excluded and asserted; TC-063 compares data columns. | fixed |
| TR-5 / DO-3 | TR, DO | major | TC-054 | Token bucket allowed 4 requests in the first minute. | Window assertion; TC-154 adds hourly and daily limits. | fixed |
| TR-6 | TR | major | TC-048, TC-045 | Data could not catch a wrong base or an ignored open. | 131.3100 row; two open rows. | fixed |
| TR-7 | TR | major | TC-088, TC-077 | Reasons not asserted; calendar fixture could come from the package. | 12 defects listed with reasons; CSV typed by hand. | fixed (texts: Q26) |
| TR-8 | TR | major | many | Read cases had no frozen time. | Frozen time in each case or the default in the conventions. | fixed |
| TR-9 | TR | major | TC-116, TC-122 | Oracles not literal; R1000 and group overlap ignored. | Literal sets; TC-161 rule; TC-177. | fixed (groups: Q13) |
| TR-10 / DO-5 | TR, DO | major | TC-091, TC-052 | 15-minute delay ignored; no early-close boundary. | Boundaries 20:14/20:16Z and 18:14/18:16Z; TC-052 (b). | fixed (rule: Q19) |
| TR-11 | TR | major | — | No case: quarantined action, refresh checks, intraday checks, lock, exit 1, actions as-of. | TC-162, TC-163, TC-164, TC-165, TC-166, TC-168. | fixed |
| DO-4 | DO | major | TC-116, TC-117 | Survivorship warning only on `get_index_members`. | TC-177. | open — Q31 (contract Rule 5) |
| DO-6 | DO | major | TC-103 | Stale flag not tested per symbol or with a quarantined last bar. | Stores 3 and 4; TC-160. | open — Q21 |
| DO-7 | DO | major | TC-122 | "Stale" has two meanings in the spec. | TC-161 with a proposal. | open — Q13 |
| DO-8 | DO | major | TC-091, TC-093 | Weekend after a missed Friday not tested; "no vendor request" invented. | TC-091 (g); marked as proposal. | open — Q14 |
| DO-9 | DO | major | TC-047 | No −25% boundary; no first bar, gap or residual-move case. | Rows (d), (g), (h), (i). | open — Q15 |
| DO-10 | DO | major | TC-070 | Known NYSE holiday traps not named. | 5 dates added. | fixed |
| DO-11 | DO | major | TC-087, TC-089 | No CLI replace; no invalid replacement. | TC-170, TC-171. | fixed |
| DO-12 | DO | major | TC-063 | Lock and empty resume not tested. | TC-165, TC-167. | fixed (resume: Q27) |
| TA-1 | TA | major | TC-060, TC-061, TC-062, TC-098 | Pure rules on integration; pyramid reason miscounted. | Moved or split; "8" corrected to 7. | fixed |
| TA-2 | TA | major | — | Revision, run result, stale and summary rules had no unit case. | TC-158, TC-159, TC-160, TC-161. | fixed |
| TA-3 | TA | major | TC-099, TC-123 | Heavy cases run on each change. | `slow` marker; pipeline convention. | fixed |
| TA-4 | TA | major | TC-104 | Depended on the store of TC-095; no builder. | Explicit rows; `tests/builders.py` convention. | fixed |
| TA-5 | TA | major | — | Fakes had no shared module and no conformance check. | `tests/fakes.py` convention; TC-155, TC-156. | fixed |
| TA-6 … TA-11 | TA | minor | TC-093, TC-056, TC-057, TC-083, tasks.md, clock | Layer moves, ruff rules, merge, clock convention; tasks.md not aligned. | Fixed in this file; tasks.md is made again after ACCEPT. | fixed |
| TR-12, TR-13, DO-13 … DO-21 | TR, DO | minor | TC-001, 006, 020, 022, 023, 036, 037, 042, 049, 051, 065, 085, 110, 134, 142, 143, 144 and others | Cases that could not fail on their defect; split notation; missing small cases. | Fixed. TC-143 and TC-144 are now research tasks. | fixed; Q18, Q25 open |

Reviewer keys: TR = testcase-reviewer, DO = domain-oracle-reviewer, TA = test-automation-architect.
No reviewer conflict needed a decision. The reviewers agreed on all overlapping findings.

## Rubric scores (testcase-reviewer, round 1, before fixes)

Round 1: 108 cases, accept 93, revise 10, reject 5. Rejected: TC-034, TC-040, TC-054, TC-092,
TC-097. Revise: TC-063, TC-077, TC-088, TC-101, TC-102, TC-116, TC-122, TC-135, TC-143, TC-144.
All 15 are changed in this round. Round 2 rescores all cases.

## Spec issues

These need an owner decision. The questions, proposals and status are in [decisions.md](./decisions.md). Change the spec or the plan through Spec Kit
(`/speckit-clarify` or `/speckit-plan`), not in the test design (constitution I).

| Question | Where it must change | Blocks |
|----------|----------------------|--------|
| Q10 missing-adjustment error | contracts/read-api.md Rule 1 (or spec FR-032a) | TC-101, TC-102, TC-135 |
| Q11 storage of bad bars | data-model.md `daily_bar` constraints | TC-040, TC-067, TC-084, TC-088 |
| Q12 as-of and the ex-date | contracts/read-api.md Rule 4 | TC-034 |
| Q13 meaning of "stale" in the summary | spec FR-031 | TC-122, TC-161 |
| Q14 closed day after a missed session | spec US4-AS4 / FR-017 | TC-091, TC-093 |
| Q15, Q16 large-move base and "same move" | spec FR-025a, research R11 | TC-047, TC-048 |
| Q19, Q20 delay after close; re-check window | plan, contracts/config.md | TC-091, TC-095, TC-181 |
| Q21 STALE_DATA scope | spec FR-032b, read-api Rule 3 | TC-103, TC-114, TC-160 |
| Q22 member-count bounds | research R6 (check real history) | TC-111, TC-112 |
| Q23 CLI usage-error exit code | contracts/cli.md | TC-089 |
| Q24 data date in each run | data-model.md `ingestion_run` | — |
| Q26 reason texts | research R11 or data-model.md | TC-046, TC-050, TC-088, TC-153 |
| Q31 which reads warn about survivorship | contracts/read-api.md Rule 5 | TC-115, TC-177 |

Lower impact, with a proposal in the cases: Q1, Q5, Q17, Q18, Q25, Q27, Q28. Still open from the
first design: Q2, Q3, Q4, Q6, Q7, Q8, Q9, Q29.

## Open findings for the owner

1. Answer the questions in the spec issues table. Each case marked "Proposal (Qn)" shows a default.
2. Then change the spec and plan through Spec Kit, run `/speckit-qe-testreview` again (round 2),
   and make `tasks.md` again with `/speckit-tasks` after the verdict is ACCEPT.
