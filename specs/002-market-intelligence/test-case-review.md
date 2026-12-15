# Test Case Review: Market intelligence (spec 002)

**Date**: 2026-12-15 · **Rounds**: 4 · **Verdict**: ACCEPT
**Reviewers**: testcase-reviewer, domain-oracle-reviewer, test-automation-architect (independent subagents, fresh in each round)

Rounds 1 to 3 ended with ESCALATE, because proposals Q4 to Q19 waited for the owner. The
owner accepted Q1 to Q19 on 2026-12-15. They are applied to spec.md, plan.md, research.md,
data-model.md and contracts/.

Round 4 was a short round with two reviewers, domain-oracle-reviewer and
test-automation-architect. It checked the open cases (TC-087, TC-091, TC-135, TC-136, TC-137,
TC-139, TC-170) and each `@proposal` scenario against the applied rules. It found no wrong
expected value and no conflict. Its one major finding (R4-M1) was a missing wait rule. Both
reviewers proposed the same rule text, and that text is now in plan.md Key Design Point 7 and
in decisions Q19.

## Summary

Duplicates are merged. One finding that two or three reviewers found counts once.

| Severity | Found | Fixed | Open |
|----------|-------|-------|------|
| blocker | 3 | 3 | 0 |
| major | 39 | 39 | 0 |
| minor | about 70 | most | the rest are listed below |

## Final test pyramid

| Layer | Cases | Share | Target | In range |
|-------|-------|-------|--------|----------|
| unit | 70 | 57% | 50–80% | yes |
| integration | 34 | 28% | 10–35% | yes |
| api | 19 | 15% | 5–25% | yes |
| ui | 0 | 0% | 0–10% | yes (no UI) |
| lint (not counted) | 2 | — | — | — |
| manual (not counted) | 4 | — | — | quickstart.md Part B |

## Findings

### Round 1 (3 blockers, 25 majors)

| ID | Reviewer | Severity | Test case | Finding | Fix | Status |
|----|----------|----------|-----------|---------|-----|--------|
| R1-B1 | TC-rev F-01, oracle DO-1, arch TA-7 | blocker | TC-015 | The split property is false when the split falls inside the measure window. There is no tolerance. | Scale all closes up to the data date. One outline row for each measure. Tolerance 1e-9 and a 1% margin. Derandomized hypothesis. | fixed |
| R1-B2 | arch TA-1 | blocker | TC-135 | The step time-out runs in real time. | Step-runner port with a fake runner (Q18). Real-runner check TC-170 at 0.1 s. | fixed |
| R1-B3 | oracle DO-8 | blocker | TC-136 | A 45-minute store hold makes the stale brief impossible. | Q8: batch holds of 5 s or less. Case changed. | fixed (Q8) |
| R1-M1 | TC-rev F-02 | major | TC-014 | The catch-up refills the deleted row, so the case cannot fail. | Corrupt the stored pending state instead. | fixed |
| R1-M2 | TC-rev F-03 | major | TC-021 | No clean bars and no exact counts. | Literal bars and counts. Moved to unit. | fixed |
| R1-M3 | TC-rev F-04 | major | TC-016 (new) | No 755/756 boundary for SHORT_HISTORY. | New outline. | fixed |
| R1-M4 | arch TA-2 | major | TC-132, TC-125 | No Sleeper port and no loop stop. | Sleeper port and stop condition (Q18). busy_retry_seconds [0]. | fixed |
| R1-M5 | arch TA-3 | major | unit cases | Calendar states not named. | FakeCalendar convention with named states. | fixed |
| R1-M6 | arch TA-4 | major | TC-104, 105, 108, 109 | Point-in-time cases on the fake reader only. | Spec 001 store builder and open_reader. Parity case TC-154. | fixed |
| R1-M7 | arch TA-5 | major | TC-152 | No parity rows for vintages and release dates. No typed fakes file. | Rows added. fakes.py under mypy --strict. | fixed |
| R1-M8 | arch TA-6 | major | CLI cases | No intel store builder. CLI tests can touch data/. | IntelStoreBuilder and a CLI fixture with temporary paths. | fixed |
| R1-M9 | arch TA-8 | major | TC-111 | The limit did not match SC-008. | Fails at 10 minutes. Warning at 60 s. | fixed |
| R1-M10 | oracle DO-2 | major | TC-161 | March 2020 "downtrend" conflicts with the death cross. | Volatility high in March. Downtrend from early April, checked in the replay. | fixed |
| R1-M11 | oracle DO-3 | major | TC-025 | The history boundary of FR-017. | "previous sessions" 252/251 (Q4). | fixed (Q4) |
| R1-M12 | oracle DO-4 | major | TC-061 | Look-ahead before 08:30 ET on the release day. | Rows 13:29Z and 13:30Z (Q6). | fixed (Q6) |
| R1-M13 | oracle DO-5 | major | TC-071 | Events outside the CLI default window. | Next event of each kind, no window (Q7). | fixed (Q7) |
| R1-M14 | oracle DO-6 | major | TC-085, 121, 130 | No DST dates. | Rows for 03-09 and 11-02, tag @EC-dst. | fixed |
| R1-M15 | oracle DO-7 | major | TC-087 | No check of the missing date or the analysis start. | Then steps and a 30-minute row added. | fixed |
| R1-M16 | oracle DO-9 | major | TC-134 | FRED failure not marked on oil and dollar. | Then step added. | fixed |
| R1-M17 | oracle DO-10 | major | TC-083 | The rounding rule did not exist. | Literal values (Q17). | fixed (Q17) |
| R1-M18 | oracle DO-11 | major | TC-017 (new) | No volatility confirmation. | New outline. | fixed |
| R1-M19 | oracle DO-12 | major | TC-012 | No regime start date. | Then step (Q5). | fixed (Q5) |
| R1-M20 | oracle DO-13 | major | TC-053, TC-057 (new) | No numeric VIX percentile and no MA value. | Literal values. | fixed |
| R1-M21 | oracle DO-14 | major | TC-051 | VIX3M missing had no case. | Rows added (Q9). | fixed (Q9) |
| R1-M22 | oracle DO-15 | major | TC-046 | Incomplete breadth and the minimum-input rule. | Outline with 3 and 2 other inputs. | fixed |
| R1-M23 | oracle DO-16 | major | TC-104 | No evening-of-D boundary. | Rows added (Q10). | fixed (Q10) |
| R1-M24 | oracle DO-17 | major | TC-027 | No negative row. | Row with the warning absent. | fixed |
| R1-M25 | oracle DO-18, DO-19 | major | TC-068, edge cases | No "scheduled" row. Edge cases had no tags. | Rows added. TC-029, TC-073, TC-074 and tags @EC-*. | fixed |

### Round 2 (0 blockers, 11 majors)

| ID | Reviewer | Severity | Test case | Finding | Fix | Status |
|----|----------|----------|-----------|---------|-----|--------|
| R2-M1 | TC-rev F1 | major | TC-004 | ±1% moves cannot separate log returns from simple returns. | ±10% moves: 1.5523 (simple 1.5547, ddof 0 1.5130). | fixed |
| R2-M2 | TC-rev F2, oracle DO-1 | major | TC-083 | No rounding mode. 61.25 is a tie. | Q17: ROUND_HALF_UP after Decimal(repr(x)). | fixed (Q17) |
| R2-M3 | TC-rev F3 | major | TC-034 | Input order already alphabetical. | Tied pair given in reverse order. | fixed |
| R2-M4 | TC-rev F4 | major | TC-039 | Recomputation was not possible in the Given. | Earlier period values given. Recompute gives 1.032. | fixed |
| R2-M5 | TC-rev F5 | major | TC-087 | No write time on the stale row. | Write time added. | fixed |
| R2-M6 | TC-rev F6 | major | TC-108 | Not observable. | Store pair with sentinel future rows. Snapshots must be equal. | fixed |
| R2-M7 | TC-rev F7 | major | TC-127 | Negative case only. | Positive row added. | fixed |
| R2-M8 | TC-rev F8, arch TA-1 | major | TC-087, 135, 136 | Fake runner semantics not defined. | Q18: scripted step, fake lock holder. | fixed (Q18) |
| R2-M9 | arch TA-2 | major | TC-091, TC-139 | CLI fixture did not inject the Sleeper, runner and stop. | Convention and Q18 seam. max_checks 1. | fixed |
| R2-M10 | arch TA-3 | major | TC-154 | One as_of value. | Three as_of values. | fixed |
| R2-M11 | arch TA-4 | major | TC-152 | No adapter error parity. | FRED HTTP 500 and Cboe time-out rows. | fixed |

### Round 3 (0 blockers, 3 majors)

| ID | Reviewer | Severity | Test case | Finding | Fix | Status |
|----|----------|----------|-----------|---------|-----|--------|
| R3-M1 | all three | major | TC-136 | 12:30:00Z falls inside a held window. The busy retries give 12:30:07Z. | Expect 12:30:07Z after 3 retries. Q18 defines half-open windows. Q19 defines an absolute deadline and written_at = store-write time. | fixed (checked in round 4) |
| R3-M2 | oracle DO-1, arch TA-1 | major | TC-087, TC-136 | The time-out of the analysis that the brief starts is not defined. FR-039a ("wait") and FR-058 (60 min) do not agree. | Q19 (accepted): the analysis runs in the background with its own time-out; the brief checks to the deadline; version 2 follows. FR-039a changed. | fixed |
| R3-M3 | arch TA-3 | major | TC-170 | A Python thread cannot be stopped, so a timed-out step can open the store later. | Q18: cancel token, StepCancelled in the store-open helpers. TC-170 extended. | fixed (checked in round 4) |

### Round 4 (0 blockers, 1 major)

| ID | Reviewer | Severity | Test case | Finding | Fix | Status |
|----|----------|----------|-----------|---------|-----|--------|
| R4-M1 | oracle DO-1, arch TA-1 | major | TC-136, TC-087 | The busy-check rule, the check interval and the deadline check of the brief wait were not stated. The retry count of TC-136 and the row-29 time of TC-087 depended on them. | plan KDP 7 and Q19: check each `check_seconds` from the brief time plus a last check at the deadline (included); a busy check counts as "no snapshot yet" with no retry; read, render and write in one store session with the busy retries. TC-136 counts the retries of the stale-brief write. | fixed |
| R4-m1 | arch TA-2 | minor | TC-091 | The plan injected the seams only at the schedule entry point. | The CLI app context holds them for each `intel` command. | fixed |
| R4-m2 | arch TA-3 | minor | TC-137, fake runner | One global fake mode. TC-137 did not name the real store. | A map from step name to script, pass-through by default. TC-137 Given names the real spec 001 store. | fixed |
| R4-m3 | oracle DO-3 | minor | TC-136 | The busy-retry convention said [0]. | Exception for TC-136. | fixed |
| R4-m4 | oracle DO-4 | minor | TC-051 | The posture effect of a "not_available" term structure had no check. | posture_input column. | fixed |

Round 3 minor fixes: TC-001 (downtrend row with sma50 = sma200), TC-020 (left-out total 2),
TC-038 (closes instead of an RS value), TC-053 (only value at 1.5), TC-057 (tolerance), TC-087
(write times on rows 29 and 30), TC-088 (snapshot exists), TC-152 (release dates are dates),
Q10 (adds FR-003 and SC-006), Q16 (revision and no stored score), Q17 (float conversion).

## Rubric scores (testcase-reviewer, last round)

The cases not in this table score 4 on T1 to T7.

| Test case | T1 | T2 | T3 | T4 | T5 | T6 | T7 | Verdict |
|-----------|----|----|----|----|----|----|----|---------|
| TC-136 | 4 | 2 | 4 | 4 | 4 | 2 | 3 | revise (fixed after the round) |
| TC-017 | 3 | 4 | 4 | 4 | 4 | 4 | 4 | accept |
| TC-131 | 3 | 4 | 4 | 4 | 4 | 4 | 4 | accept |
| TC-023, TC-103, TC-053, TC-057 | 4 | 3 | 4 | 4 | 4 | 4 | 4 | accept |
| TC-045, TC-087, TC-054 | 4 | 4 | 3 | 4 | 4 | 4 | 4 | accept |
| TC-125, TC-086, TC-134, TC-111 | 4 | 4 | 4 | 4 | 4 | 3 | 4 | accept |
| TC-020, TC-038, TC-088, TC-014 | 4 | 4 | 4 | 4 | 4 | 4 | 3 | accept |

## Spec issues

All spec issues of rounds 1 to 4 are closed by the owner decisions Q1 to Q19, FR-055 ("missed
since the last completed job") and FR-011 (one record for a same-session change).

## Open findings for the owner

None. These minor findings go to `/speckit-implement`, when it writes the step definitions:
- TC-125: hold the writer in a subprocess, or name the DuckDB error that maps to StoreBusyError.
- TC-086: name how the calendar gets the unplanned closure.
- TC-134: state that put/call values exist for the data date.
- TC-014: use 282 sessions of spec 001 history.
- TC-054: check the run result and the 2019-10-04 put/call value.
- TC-044: add totals 0 and −3.
- TC-135: add a 10-minute boundary row.
- TC-045: name the missing inputs.
- Add a put/call file error row.
