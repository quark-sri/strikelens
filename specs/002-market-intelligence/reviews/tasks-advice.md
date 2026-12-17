# Tasks Advice: Market Intelligence (spec 002)

**Date**: 2026-12-15 · **Advisers**: Product Owner (BMAD, headless, read-only)
**Files reviewed**: tasks.md, against spec.md, test-cases.md, features/*.feature and decisions.md

The adviser checked that each acceptance scenario US1-AS1 to US8-AS7 is built by some task. No
scenario is without a task. The findings are about the place of a case in the task order, and
about phase checkpoints that cannot pass. I checked PO-2 and PO-3 against the feature files
(TC-101: "590 of 600 member bars", "coverage 100%"; TC-134: Cboe "works", oil and dollar
signals), and both are correct.

## Findings

| ID | Adviser | Severity | Section | Finding | Recommendation | Evidence | Owner decision |
|----|---------|----------|---------|---------|----------------|----------|----------------|
| PO-1 | Product Owner | major | Phase 5 (US3), T034 | TC-082 needs 14 macro events. TC-083 needs the XLK RS, DGS10 and the VIX ratio. The renderer gets those sections only in T048, T056 and T073, so T034 cannot pass at the US3 checkpoint. | T040 renders all seven sections from the snapshot types of T015. T048, T056, T060 and T073 only fill the data. Remove the "section in brief/render.py" text from those tasks. | tasks.md T034, T040, T048, T056, T060, T073; features/brief.feature TC-082, TC-083 || accept (owner, 2026-12-15) |
| PO-2 | Product Owner | major | Phase 3 (US1), T024 | TC-101 expects breadth coverage (590 of 600 member bars, coverage 100%). T032 builds breadth in US2, so T024 cannot pass at the MVP checkpoint. | Move TC-101 from T024 to T030 (US2 integration). | tasks.md T024, T032; features/history.feature TC-101 || accept (owner, 2026-12-15) |
| PO-3 | Product Owner | major | Phase 7 (US5), T052; Dependencies | TC-134 needs a working Cboe source (T070, US7) and the oil and dollar signals (T058, US6). T052 in US5 fails at the US5 and US6 checkpoints. US3-AS9 is not complete until US7. | Move T052 after T073 in Phase 10. Dependencies: "TC-134 needs US3, US5, US6 and US7". Add to the US3 checkpoint: US3-AS9 is complete at US7. | tasks.md T052, T058, T070; features/schedule.feature TC-134 || accept (owner, 2026-12-15) |
| PO-4 | Product Owner | major | Phase 10 (US7) order | The Cboe VIX adapter and the VIX refresh are only in the P3 story. Until then, the P1 regime always runs without the VIX ("VIX not available"), and the default posture has no term-structure vote. US7 is not independent: the VIX feed is an input of US1 and US6. | Owner decision: move T070 and the VIX part of the source refresh into US5 (with the FRED refresh). US7 keeps the sentiment measures and put/call. Or keep the order and record that runs before US7 have no VIX input. | tasks.md T026, T059, T070, T073; spec.md US7, US1-AS5; decisions.md D-3, Q14 || accept (owner, 2026-12-15): the VIX feed moves to US5 |
| PO-5 | Product Owner | major | Phase 10 (US7), T068, T071, T072; T082 | Open item O-3 (the put/call source) is not decided. Phase 10 builds the put/call adapter, measures and tests before T082 updates O-3. If the owner drops put/call, that work is wasted. | Add a gate before Phase 10: the owner closes O-3. Until then, Phase 10 assumes option (a), the file import. Keep only O-2 in T082. | tasks.md T071, T082; decisions.md O-3 || accept (owner, 2026-12-15): O-3 closed, file import |
| PO-6 | Product Owner | minor | Phase 7 (US5) checkpoint | US5-AS7 and US5-AS8 (history build) are built in US8 (T061, T063), but the US5 checkpoint says that macro is done. | Add to the US5 checkpoint: "US5-AS7 and US5-AS8 are complete at US8." | tasks.md T061; features/macro.feature TC-063, TC-064 || accept (owner, 2026-12-15) |
| PO-7 | Product Owner | minor | Phase 5 (US3), T043 | The after-close chain has a source-refresh step, but the source refresh job comes only in US5 (T056). | In T043, register the source-refresh step as an empty step. T056 fills it. | tasks.md T043, T056 || accept (owner, 2026-12-15) |
| PO-8 | Product Owner | minor | T059 and T073 | TC-044 includes the term-structure vote, so T059 builds it. T073 says it adds the vote again. | Change T073 to "connect the stored term state to the posture input". | tasks.md T059, T073; features/crossasset_posture.feature TC-044 || accept (owner, 2026-12-15) |
| PO-9 | Product Owner | minor | Phase checkpoints | CLAUDE.md requires a `reviewer` run on each phase diff before the commit. Only a note says this. | Add one reviewer line to each checkpoint, or say in T079 that it is in addition to the checkpoint reviews. | tasks.md "Within Each User Story", T079; CLAUDE.md || accept (owner, 2026-12-15) |
