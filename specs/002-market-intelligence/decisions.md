# Decisions and Open Questions: Market Intelligence

This file is the one list of the owner decisions and the open questions for spec 002. Each
closed item points to the place that holds the fact.

## Closed

| ID | Date | Decision | Where |
|----|------|----------|-------|
| D-1 | 2026-12-15 | Industry groups come from a configured list of industry ETFs. | spec.md Clarifications, FR-024 |
| D-2 | 2026-12-15 | The owner accepted all 20 spec advice findings as recommended. | reviews/spec-advice.md |
| D-3 | 2026-12-15 | Realized volatility sets the volatility state. The VIX is an optional second input. | spec.md FR-009 to FR-009b |
| D-4 | 2026-12-15 | Credit stress uses an ETF ratio (high-yield bond ETF / Treasury ETF). | spec.md FR-032a, FR-033 |
| D-5 | 2026-12-15 | At brief time with no snapshot: wait 30 minutes, then write a "stale" brief from the last snapshot. | spec.md FR-039a, FR-039b |
| D-6 | 2026-12-15 | Spec 002 has a simple automatic schedule for the analysis and the brief. | spec.md FR-052 to FR-054 |
| O-1 | 2026-12-15 | Sources confirmed in the plan: FRED and ALFRED for macro and vintages, Cboe daily history files for the VIX indexes, a YAML file for Fed dates. Put/call moved to O-3. | research.md R7 to R10 |
| D-7 | 2026-12-15 | The owner accepted all 11 architecture advice findings. | reviews/architecture-advice.md |
| D-8 | 2026-12-15 | Spec 001 gets one read API addition, `open_reader()` (short-lived read-only store). It goes through a spec 001 change (spec, contract, test) before the spec 002 tasks that use it. | research.md R15, plan.md Technical Context |

## Open

| ID | Question | Where |
|----|----------|-------|
| O-2 | Measure the real breadth coverage of past years with the spec 001 data for delisted members. Needs the real spec 001 data (spec 001 T008). | research.md R5, quickstart Part B step 1 |
| O-3 | Put/call source: no free downloadable source exists after 2019-10-04. Choose: (a) file import only (plan default), (b) drop the put/call part of story 7, or (c) approve a daily-page adapter after a check of the Cboe terms of use. | research.md R9 |

## Proposals from the test design

| ID | Question | Proposal | Changes | Blocks | Status |
|----|----------|----------|---------|--------|--------|
| Q1 | How are two equal RS scores ranked? | The lower ticker in alphabetical order gets the better rank. | spec FR-021 | TC-034 | proposed |
| Q2 | Is an equal 30-day and 3-month VIX contango or backwardation? | Contango (no stress), so it votes +1. | spec Terms "VIX term structure", FR-036 | TC-050 | proposed |
| Q3 | How long is the warm-up period? | 252 sessions (the longest moving-average, RS and high-low window). The volatility percentile uses the values it has until it has 756, with the notice "SHORT_HISTORY". | spec FR-049, Terms | TC-102 | proposed |
| Q4 | When does a member have too little history for new highs and lows (FR-017)? | It needs 252 previous closes; with 251 it is left out. FR-017 text: "fewer previous closes than the window". | spec FR-017 | TC-025 | proposed |
| Q5 | Which date is the regime start date? | The confirmation date (the session where the new state becomes confirmed). | spec US1, Key Entities "Regime"; data-model regime_start | TC-012 | proposed |
| Q6 | Which macro value does an as-of read give on a release day before the release time? | The earlier value. A value is public from its release date plus its configured release time (ET); a series with no time is public from 00:00 ET of its release date. | spec FR-027, data-model "macro_observation" | TC-061 | proposed |
| Q7 | Which events does `intel macro calendar` show? | The next Fed meeting and the next release of each series, with no window (US5-AS5). `--days N` adds the list of all events in the next N sessions. | contracts/cli.md | TC-071 | proposed |
| Q8 | What happens when a long manual job holds the intel store at brief time? | Long jobs (history build) write in batches and release the store between batches, at most 5 seconds each, so the brief job gets the store within its retries. | spec FR-059, FR-060; research R15 | TC-136 | proposed |
| Q9 | Which pair gives the term structure when the 3-month VIX is missing? | 30-day VIX against the 6-month VIX. When both are missing, the term structure is "not_available" and its posture input is missing. | spec FR-036, edge case; data-model term_state (add not_available) | TC-051 | proposed |
| Q10 | Which inputs are "late" for the history build (FR-049a)? | Inputs retrieved, decided or known after the open of the next session (the `usable_from` time of the data date). SC-005 compares the history with the latest daily revision of each data date, which also sees inputs that arrive before that open. | spec FR-049a, FR-003, SC-006 ("available before the open of the next session"); research R2 | TC-104 | proposed |
| Q11 | What is the confirmed state at the first session after the warm-up? | The first raw state is confirmed at once, with no pending state and no regime change. | spec FR-010a | TC-018 | proposed |
| Q12 | Which window does the VIX percentile of the regime use? | 756 sessions, the same as the realized-volatility window. The sentiment view keeps its 252-session window. | spec "Default limits" | TC-019 | proposed |
| Q13 | Does FR-038 flag VIX extremes too? | Yes. The VIX percentile and the put/call percentile use the same limits: above the 90th "extreme fear", below the 10th "extreme greed". | spec FR-038 | TC-057 | proposed |
| Q14 | FR-033 names the cross-asset signals as votes, but the default vote table has none and adds the VIX term structure. Which is right? | The table. FR-033 text: "the configured votes of the regime, the breadth, the credit-stress ratio and the VIX term structure". Dollar, bond, gold and oil votes can be added by configuration. | spec FR-033, US6 story text | TC-043 | proposed |
| Q15 | US5-AS4 flags an inversion on one session, but FR-029 needs 5. Which is right? | FR-029. US5-AS4 text: "below zero for the configured confirmation sessions". | spec US5-AS4 | TC-066 | proposed |
| Q16 | What happens with RS when all periods are left out, and which earlier score does RS momentum use? | Fewer than 22 sessions: no RS score, no rank, a notice. RS momentum uses the stored score of 10 sessions before, as it was (the latest revision known at the analysis time). With no stored score 10 sessions before, the momentum is none and the quadrant is not given. | spec FR-021a, FR-023 | TC-038, TC-039 | proposed |
| Q17 | How does the brief round numbers? | Percents 1 decimal; RS scores and ratios 2 decimals; yields 2 decimals with "%"; index values and prices 2 decimals; counts as integers. Rounding mode: round half up (Decimal ROUND_HALF_UP), after the conversion Decimal(repr(x)) of a float. A section heading is not one of the 10 lines. Add these rules to contracts/brief.md. | contracts/brief.md | TC-083 | proposed |
| Q18 | How do tests drive time-outs, waits and the loop with a frozen clock? | Add two ports to the plan: a step runner (runs a step with a time-out; the real one uses a worker, the fake one uses the fake clock) and a Sleeper (the real one sleeps; the fake one moves the fake clock). The loop has a stop condition (`until` or `max_checks`). Fake semantics: the fake step runner takes a scripted step (duration, effect, result); when the duration is more than the time-out, it moves the clock by the time-out, records timed_out and does not apply the effect; when the duration is equal to or less than the time-out, it moves the clock by the duration and applies the effect. A fake store-lock holder refuses each intel store open (read and write) with StoreBusyError while the fake clock is inside a held window [start, start + held). A pass-through mode runs a real step with duration 0 and an after-step hook (TC-132, TC-137). The CLI entry point takes the Sleeper, the step runner and the stop condition as injectable arguments (default: the real ones, no stop). A timed-out real worker opens no store connection after its time-out: the step runner gives each step a cancel token and sets it at the time-out; the store-open helpers check the token and raise StepCancelled. Each step opens its connections inside the worker and closes them in a finally block. | plan.md Key Design Point 7; research R11 | TC-132, TC-135, TC-136, TC-170 | proposed |
| Q19 | What does the brief job do with the analysis that it starts, and when does the wait end? | The analysis runs as its own step, with its own time-out (60 minutes), in the background of the brief job. The brief job checks for the snapshot through the Sleeper until the absolute deadline brief time + 30 minutes. The wait is not inside the 5-minute brief step time-out; that time-out covers only the render and the write after the wait. At the deadline, the brief job writes the stale brief; the write uses the busy retries, and `written_at` is the time of the store write. When the analysis ends later, the next brief run gives version 2 (FR-046a). Fake runner: a background scripted step applies its effect when the fake clock reaches start + duration. | spec FR-039a, FR-058; plan Key Design Point 7; data-model brief.written_at | TC-087, TC-136 | proposed |
