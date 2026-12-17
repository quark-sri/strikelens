# Test Cases: Market Intelligence

**Feature**: `specs/002-market-intelligence` · **Date**: 2026-12-15 · **Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md)
**Method**: qestack test-case-designer · **Status**: Reviewed — ACCEPT (TC-001 to TC-170 on 2026-12-15; the view cases TC-171 to TC-188 on 2026-12-17) (see [test-case-review.md](./test-case-review.md))

This file is the index. The cases are Gherkin scenarios in [features/](./features/). Open
proposals are in [decisions.md](./decisions.md) (Q1 to Q19).

## Conventions

- The conventions of spec 001 `test-cases.md` apply: frozen `FakeClock`, a global `respx`
  router that blocks HTTP, one store for each case, pytest-bdd binds the `@api` scenarios
  (tests/contract) and the `@ui` scenarios (tests/ui),
  unit and integration cases are plain pytest with `@pytest.mark.tc("TC-NNN")`, and the
  traceability script checks that each TC has exactly one test.
- Times are UTC unless a step says ET. A case with no frozen time uses 2026-03-10T21:30:00Z.
  Daylight saving time starts on 2026-03-08 and ends on 2026-11-01.
- Spec 001 data: the fake spec 001 reader class is in `tests/marketintel/fakes.py`; the named
  market states that fill it are in `tests/marketintel/builders.py`. Integration cases that need
  the real read API use a spec 001 store builder and `open_reader()` (decisions D-8).
- Measures are floats. A step that gives a float result states the tolerance. Macro values are
  exact decimals.
- Default limits are the spec table "Default limits" unless a case sets them.
- The spec 001 vendor delay is 20 minutes in the schedule cases.
- `@slow` cases (TC-111) run on merge and each night, not on each pull request.
- `@lint` cases (TC-150, TC-151) run as a CI lint step (`scripts/lint_rules.py`, with TC-057 and
  TC-078 of spec 001). They are not in the pyramid.
- One clock: `FakeClock` is the only clock in the package and the tests. `freezegun` is only for
  third-party code. The intel schema has no SQL time defaults (`now()`).
- Calendar: unit cases use `FakeCalendar` (tests/fakes.py) with named states: holidays
  2026-01-19, 2026-11-26, 2026-12-25; early close 2026-11-27 13:00 ET; DST changes 2026-03-08
  and 2026-11-01; unplanned closure 2026-03-11 when a case names it. Integration cases use the
  real calendar.
- Time in loops: the schedule loop, the brief wait and the busy retries use the Sleeper port, and
  each step runs through the step-runner port (proposal Q18). In tests the fakes move the
  `FakeClock`; no test sleeps in real time except TC-170 (0.1 s). The loop has a stop condition.
  Busy cases set `busy_retry_seconds` to `[0]`, except TC-136, which uses `[1, 2, 4, 8]`.
- Fakes: `tests/marketintel/fakes.py` holds the fake sources (typed against
  `marketintel/ports.py`) and the fake spec 001 reader (typed against the read API). CI runs
  `mypy --strict` on it. TC-152 and TC-154 prove that the fakes act like the real adapters and
  the real read API. Point-in-time cases (TC-104, TC-105, TC-108, TC-109) use the spec 001 store
  builder and `open_reader()`.
- Intel data: `tests/marketintel/builders.py::IntelStoreBuilder` writes through the
  repositories, with named states (snapshot with revisions, cfg1 and cfg2 histories, briefs).
- CLI cases: a fixture sets `STRIKELENS_CONFIG` and `STRIKELENS_INTEL_CONFIG` to temporary files
  with temporary store paths. It injects the clock, the calendar, the fake Sleeper, the fake step
  runner and the stop condition (`max_checks`). It fails when a test writes under `data/` or
  `reports/`. Expected messages use the paths that the fixture sets.
- The marketintel `conftest.py` overrides the shared `clock` fixture with the spec 002 default
  time.
- Config unit cases parse YAML text in memory. TC-142 reads the real example file (api).
- One test for each TC: a property test (hypothesis, derandomized CI profile) is the same test
  as its Examples rows: `@given` plus one `@example` for each row.
- High-level tests: `/speckit-implement` designs the step definitions. It may change step text,
  but not the meaning, the tags or the expected values (CLAUDE.md "BDD levels").

## Test pyramid

| Layer | Cases | Share | Target | Test folder |
|-------|-------|-------|--------|-------------|
| unit | 80 | 58% | 50–80% | tests/unit/marketintel |
| integration | 35 | 25% | 10–35% | tests/integration/marketintel |
| api | 20 | 14% | 5–25% | tests/contract/marketintel (pytest-bdd) |
| ui | 3 | 2% | 0–10% | tests/ui/marketintel (Streamlit AppTest) |
| manual (not counted) | 5 | — | — | quickstart.md Part B |

Total: 138 automated cases, 3 lint cases and 5 manual checks. All layers are inside their
ranges. Unit cases that need sessions use `FakeCalendar`; the integration cases TC-085, TC-086
and TC-132 use the real calendar.

## Case files

| File | Area | Cases |
|------|------|-------|
| [regime.feature](./features/regime.feature) | US1 regime | TC-001 to TC-019 |
| [breadth.feature](./features/breadth.feature) | US2 breadth | TC-020 to TC-029 |
| [rotation.feature](./features/rotation.feature) | US4 rotation | TC-030 to TC-039 |
| [crossasset_posture.feature](./features/crossasset_posture.feature) | US6 cross-asset and posture | TC-040 to TC-047 |
| [sentiment.feature](./features/sentiment.feature) | US7 sentiment | TC-050 to TC-057 |
| [macro.feature](./features/macro.feature) | US5 macro and events | TC-060 to TC-074 |
| [brief.feature](./features/brief.feature) | US3 brief | TC-080 to TC-092 |
| [history.feature](./features/history.feature) | US8, snapshots and revisions | TC-100 to TC-111 |
| [read_api.feature](./features/read_api.feature) | read API | TC-120 to TC-127 |
| [schedule.feature](./features/schedule.feature) | schedule | TC-130 to TC-139, TC-170 |
| [config.feature](./features/config.feature) | configuration | TC-140 to TC-145 |
| [boundaries.feature](./features/boundaries.feature) | boundaries and ports | TC-150 to TC-154 |
| [manual.feature](./features/manual.feature) | manual checks | TC-160 to TC-163 |
| [view.feature](./features/view.feature) | US9 local view | TC-171 to TC-188 |

## Traceability

Made from the tags in `features/`. The tags are the one source; when they change, make the
table again. Each acceptance scenario `USn-ASm` and each edge case also has a tag.

| Requirement | Test cases (layer) |
|-------------|--------------------|
| FR-001 | TC-150 (lint), TC-154 (integration) |
| FR-002 | TC-140 (unit), TC-145 (unit), TC-141 (api), TC-142 (api), TC-143 (unit) |
| FR-003 | TC-154 (integration), TC-108 (integration) |
| FR-004 | TC-110 (integration) |
| FR-005 | TC-047 (unit), TC-002 (unit), TC-037 (unit) |
| FR-006 | TC-109 (integration) |
| FR-007 | TC-100 (integration) |
| FR-007a | TC-028 (unit), TC-015 (unit) |
| FR-007b | TC-101 (integration), TC-120 (api) |
| FR-008 | TC-001 (unit), TC-003 (unit) |
| FR-009 | TC-004 (unit), TC-005 (unit), TC-006 (unit), TC-016 (unit) |
| FR-009a | TC-007 (unit), TC-009 (unit), TC-019 (unit) |
| FR-009b | TC-008 (unit) |
| FR-010 | TC-010 (unit), TC-017 (unit) |
| FR-010a | TC-011 (unit), TC-014 (integration), TC-018 (unit) |
| FR-011 | TC-123 (api), TC-010 (unit), TC-012 (unit), TC-017 (unit) |
| FR-012 | TC-013 (unit) |
| FR-013 | TC-020 (unit) |
| FR-013a | TC-020 (unit) |
| FR-014 | TC-021 (unit) |
| FR-015 | TC-022 (unit), TC-023 (integration) |
| FR-016 | TC-024 (unit) |
| FR-017 | TC-025 (unit) |
| FR-018 | TC-026 (unit), TC-029 (unit) |
| FR-019 | TC-153 (api), TC-027 (unit), TC-162 (manual) |
| FR-020 | TC-030 (unit) |
| FR-021 | TC-031 (unit), TC-034 (unit), TC-036 (unit) |
| FR-021a | TC-035 (unit), TC-039 (unit) |
| FR-022 | TC-033 (unit), TC-034 (unit) |
| FR-023 | TC-032 (unit), TC-038 (unit) |
| FR-024 | TC-140 (unit), TC-036 (unit) |
| FR-025 | TC-060 (api), TC-062 (integration) |
| FR-025a | TC-063 (integration), TC-160 (manual) |
| FR-026 | TC-061 (unit) |
| FR-027 | TC-061 (unit), TC-124 (api) |
| FR-027a | TC-064 (integration) |
| FR-028 | TC-065 (unit) |
| FR-028a | TC-067 (unit) |
| FR-029 | TC-066 (unit) |
| FR-030 | TC-144 (unit), TC-069 (integration) |
| FR-030a | TC-060 (api), TC-070 (unit) |
| FR-031 | TC-068 (unit) |
| FR-031a | TC-069 (integration), TC-127 (api) |
| FR-031b | TC-072 (unit) |
| FR-032 | TC-040 (unit), TC-042 (unit) |
| FR-032a | TC-041 (unit) |
| FR-033 | TC-043 (unit), TC-044 (unit) |
| FR-034 | TC-047 (unit) |
| FR-035 | TC-045 (unit), TC-046 (unit) |
| FR-035a | TC-046 (unit) |
| FR-035b | TC-150 (lint) |
| FR-036 | TC-050 (unit), TC-051 (unit), TC-055 (api), TC-057 (unit) |
| FR-037 | TC-052 (unit), TC-053 (unit), TC-056 (api) |
| FR-037a | TC-053 (unit) |
| FR-037b | TC-054 (integration) |
| FR-038 | TC-052 (unit), TC-057 (unit) |
| FR-039 | TC-085 (integration), TC-091 (api) |
| FR-039a | TC-087 (integration) |
| FR-039b | TC-087 (integration), TC-092 (integration) |
| FR-040 | TC-080 (unit), TC-082 (unit) |
| FR-041 | TC-080 (unit) |
| FR-042 | TC-081 (unit) |
| FR-043 | TC-084 (unit), TC-072 (unit), TC-073 (unit), TC-074 (unit) |
| FR-044 | TC-086 (integration) |
| FR-045 | TC-088 (integration), TC-138 (integration) |
| FR-046 | TC-090 (api) |
| FR-046a | TC-089 (integration), TC-092 (integration) |
| FR-047 | TC-150 (lint) |
| FR-048 | TC-120 (api), TC-122 (api), TC-123 (api), TC-126 (api), TC-127 (api) |
| FR-048a | TC-121 (api) |
| FR-049 | TC-102 (integration), TC-103 (integration), TC-105 (integration) |
| FR-049a | TC-104 (integration) |
| FR-050 | TC-106 (integration) |
| FR-050a | TC-023 (integration), TC-107 (integration) |
| FR-051 | TC-152 (api), TC-060 (api), TC-055 (api) |
| FR-052 | TC-130 (unit) |
| FR-053 | TC-085 (integration), TC-130 (unit), TC-132 (integration) |
| FR-054 | TC-151 (lint), TC-130 (unit), TC-139 (api) |
| FR-055 | TC-131 (unit), TC-132 (integration), TC-138 (integration) |
| FR-056 | TC-133 (integration) |
| FR-057 | TC-134 (integration) |
| FR-058 | TC-135 (integration), TC-170 (integration) |
| FR-059 | TC-136 (integration) |
| FR-060 | TC-125 (api), TC-137 (integration), TC-184 (integration) |
| SC-001 | TC-132 (integration) |
| SC-002 | TC-082 (unit) |
| SC-003 | TC-083 (unit) |
| SC-004 | TC-020 (unit), TC-024 (unit) |
| SC-005 | TC-103 (integration), TC-104 (integration), TC-014 (integration) |
| SC-006 | TC-108 (integration) |
| SC-007 | TC-161 (manual) |
| SC-008 | TC-111 (integration) |
| SC-009 | TC-081 (unit), TC-134 (integration) |
| FR-061 | TC-185 (api) |
| FR-062 | TC-176 (ui), TC-177 (lint) |
| FR-063 | TC-175 (ui), TC-179 (unit), TC-187 (unit), TC-180 (unit), TC-181 (unit), TC-182 (ui), TC-178 (manual) |
| FR-064 | TC-171 (unit), TC-175 (ui) |
| FR-065 | TC-172 (unit), TC-186 (unit) |
| FR-066 | TC-173 (unit), TC-184 (integration) |
| FR-067 | TC-174 (unit), TC-188 (unit), TC-185 (api), TC-178 (manual) |
| SC-010 | TC-175 (ui), TC-180 (unit), TC-178 (manual) |

## Requirements without enough cases

- **FR-027a (posture part)**: the default posture has no macro input, so "macro inputs do not
  vote" has no effect with the default configuration. TC-064 checks the notice and the flag.
  The vote part needs a case when a configuration adds a macro input.
- **SC-007**: needs the real 10-year history. Manual TC-161.

## Local view (User Story 9, added 2026-12-16)

- Decisions Q21 to Q26 fix the headers, messages, the no-wait rule and the rounding.
- Unit cases test the pure page models (`build()`) and the view reader `view/data.py` with
  fake read APIs. TC-180 is the value oracle of each page (SC-010), chart series included.
- The ui cases run `view/app.py` with `streamlit.testing.v1.AppTest` (no browser) over
  temporary stores. pytest-bdd binds them in `tests/ui/marketintel/`. The FakeClock reaches the
  app through the app context, as in the CLI fixture. TC-175 checks that each rendered page
  equals its page model.
- TC-175 has one Examples row for each page. The test module keeps one literal list of the built
  pages; each page task adds its page. A row of a page that is not built yet is skipped with its
  task ID. A final task fails when a row is still skipped. TC-182 checks the menu against the
  same literal list.
- Named state "full day" (builders.py): see the header of features/view.feature.
- TC-177 is a lint case (CI lint step, with TC-150).

## Open questions

Proposals Q1 to Q19 in [decisions.md](./decisions.md) are accepted (owner, 2026-12-15) and
applied to spec.md, plan.md, research.md, data-model.md and contracts/. The `@proposal-Qn` tags
stay as trace links to the decision.
