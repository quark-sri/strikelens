# Test Cases: Market Data Platform

**Feature**: `specs/001-market-data-platform` · **Date**: 2026-12-15 · **Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md)
**Method**: qestack test-case-designer · **Status**: Reviewed — ACCEPT (round 2, see [test-case-review.md](./test-case-review.md))

Conventions for all cases:

- Times are UTC unless the case says ET. All times come from the injected `Clock`. The test
  uses `FakeClock` with the frozen time in the setup. A case with no frozen time in its setup
  uses 2026-03-10T22:00:00Z. The schema has no SQL time defaults (`now()`,
  `current_timestamp`), because a frozen clock does not freeze them.
- Prices are exact decimals. `100.0000` is a stored raw price. `99.000000` is an adjusted price
  (research R4: 6 decimal places).
- A split is written as `split_from`/`split_to`. `split_from=1, split_to=4` is a 4-for-1 split
  (the CLI shows "split 4:1"). `split_from=10, split_to=1` is a 1-for-10 reverse split.
- Symbols `AAA`, `BBB`, `CCC` and similar are fixture symbols with values that the test sets.
  Their expected results come from the rules, not from a vendor.
- "Recorded" means a recorded vendor response in `tests/fixtures/`. No automated case calls a
  real service (constitution IV). A global `respx` router blocks all HTTP.
- Test data: each case builds its own store with `tests/builders.py` (a store builder that writes
  through the repositories, with named states). No case uses the store of another case. No
  DuckDB file is committed.
- Fakes: `tests/fakes.py` holds `FakeCalendar`, `FakeDailyBarSource`,
  `FakeCorporateActionSource`, `FakeClock` and `FakeTransport`. They are typed against the
  Protocols in contracts/vendor-ports.md. CI runs `mypy --strict src/ tests/fakes.py`. TC-155
  and TC-156 prove that the fakes act like the real adapters.
- Pipeline: cases with the `slow` marker (TC-099, TC-123) run on merge and each night. Pull
  requests run `pytest -m "not slow"` with the coverage gate. `pyproject.toml` registers the
  markers and uses `--strict-markers`.
- Default limits are from research R11 and contracts/config.md unless the case sets them.
- Owner decisions are in [decisions.md](./decisions.md). A tag `@proposal-Qn` marks a scenario
  that waits for an open decision.
- pytest-bdd markers: `tests/conftest.py` has a `pytest_bdd_apply_tag` hook. It maps `@TC-NNN` to
  `pytest.mark.tc("TC-NNN")` and the requirement tags (`@FR-`, `@SC-`, `@US`, `@EC-`,
  `@constitution`) to `pytest.mark.req(...)`. Only `tc`, `req`, the layers, `slow` and the area
  tags are registered, so `--strict-markers` works.
- Binding: `tests/contract` binds only the `@api` and `@ui` scenarios (a filter on the layer tag).
  Unit and integration cases are plain pytest tests with `@pytest.mark.tc("TC-NNN")`.
- Traceability check: a CI script fails when a unit or integration TC has no test with its `tc`
  marker in the folder of its layer, when an api TC is not bound, or when a test has no TC.
- Lint cases: `@lint` cases (TC-057, TC-078) run as a CI lint step. They are not in the pyramid.
- Step text: the scenarios are high level (CLAUDE.md "BDD levels"). `/speckit-implement` may
  change a step so that it fits the step code, for example a step that is only a placeholder.

## Test pyramid

| Layer | Cases | Share | Target | Test folder |
|-------|-------|-------|--------|-------------|
| unit | 68 | 46% | 50–80% | tests/unit |
| integration | 49 | 33% | 10–35% | tests/integration |
| api | 30 | 20% | 5–25% | tests/contract (pytest-bdd) |
| ui | 0 | 0% | 0–10% | tests/ui (n/a: no web UI) |
| manual (not counted) | 3 | — | — | quickstart.md Part B |

Total: 147 automated cases, 2 lint cases, 3 manual checks and 2 research tasks. TC-083 is retired (merged
into TC-088).

- **unit is below its range (46%).** 7 calendar cases (TC-070 to TC-072, TC-074 to
  TC-077) test the real calendar package, so `qe-config.yml` puts them on integration. They run
  in memory. Counted as unit, the share is 51%. Each pure rule has its own unit case; the
  integration and api cases check the wiring only. The targets do not change.

## Traceability

This table is made from the tags in `features/`. The tags are the one source; when they change, make the table again.

| Requirement | Test cases (layer) |
|-------------|--------------------|
| FR-001 | TC-020 (unit), TC-021 (unit) |
| FR-002 | TC-001 (integration), TC-003 (unit), TC-007 (unit) |
| FR-003 | TC-022 (unit), TC-023 (unit), TC-024 (integration) |
| FR-004 | TC-008 (unit), TC-060 (unit), TC-061 (unit) |
| FR-005 | TC-030 (unit), TC-031 (unit), TC-032 (unit), TC-033 (unit), TC-035 (unit), TC-037 (unit), TC-038 (unit), TC-162 (unit) |
| FR-005a | TC-036 (unit) |
| FR-006 | TC-036 (unit), TC-039 (integration), TC-040 (integration) |
| FR-006a | TC-187 (unit) |
| FR-007 | TC-033 (unit), TC-040 (integration), TC-050 (unit), TC-062 (integration), TC-142 (manual), TC-152 (unit), TC-174 (integration) |
| FR-008 | TC-114 (integration), TC-186 (unit) |
| FR-008a | TC-115 (integration), TC-186 (unit), TC-196 (integration) |
| FR-009 | TC-007 (unit), TC-130 (integration), TC-131 (unit), TC-132 (integration), TC-134 (unit), TC-135 (api), TC-175 (integration) |
| FR-009a | TC-190 (unit), TC-197 (unit) |
| FR-010 | TC-070 (integration), TC-071 (integration), TC-072 (integration), TC-074 (integration), TC-075 (integration), TC-076 (integration), TC-079 (unit), TC-080 (api), TC-155 (api) |
| FR-010a | TC-079 (unit) |
| FR-011 | TC-078 (lint) |
| FR-012 | TC-065 (integration), TC-072 (integration), TC-073 (unit), TC-080 (api), TC-102 (api) |
| FR-013 | TC-110 (unit), TC-116 (integration), TC-173 (api) |
| FR-013a | TC-110 (unit), TC-111 (unit), TC-112 (unit), TC-173 (api) |
| FR-013b | TC-113 (integration), TC-179 (unit) |
| FR-013c | TC-113 (integration), TC-195 (unit) |
| FR-013d | TC-178 (unit) |
| FR-013e | TC-188 (unit) |
| FR-013f | TC-189 (unit) |
| FR-014 | TC-110 (unit), TC-180 (unit) |
| FR-015 | TC-117 (api), TC-177 (unit), TC-195 (unit), TC-196 (integration) |
| FR-016 | TC-063 (integration) |
| FR-016a | TC-167 (api) |
| FR-016b | TC-165 (api) |
| FR-017 | TC-090 (unit), TC-091 (unit), TC-096 (integration) |
| FR-017a | TC-091 (unit), TC-093 (api) |
| FR-018 | TC-040 (integration), TC-092 (integration), TC-158 (unit), TC-179 (unit) |
| FR-019 | TC-052 (integration), TC-091 (unit), TC-156 (api), TC-176 (unit) |
| FR-019a | TC-051 (integration), TC-091 (unit) |
| FR-020 | TC-087 (integration), TC-095 (integration), TC-104 (api), TC-158 (unit), TC-175 (integration) |
| FR-020a | TC-090 (unit), TC-095 (integration) |
| FR-021 | TC-053 (unit), TC-054 (unit), TC-150 (unit), TC-154 (unit) |
| FR-021a | TC-005 (unit) |
| FR-021b | TC-055 (unit), TC-064 (integration), TC-097 (integration), TC-181 (integration), TC-183 (integration) |
| FR-021c | TC-098 (integration), TC-150 (unit), TC-157 (unit) |
| FR-021d | TC-098 (integration), TC-157 (unit) |
| FR-022 | TC-051 (integration), TC-065 (integration), TC-151 (integration), TC-156 (api) |
| FR-023 | TC-001 (integration), TC-002 (unit), TC-066 (integration), TC-159 (unit), TC-166 (api) |
| FR-024 | TC-067 (integration), TC-097 (integration), TC-163 (integration), TC-172 (api) |
| FR-025 | TC-041 (unit), TC-042 (unit), TC-044 (unit), TC-045 (unit), TC-046 (unit), TC-047 (unit), TC-088 (integration), TC-153 (unit), TC-164 (integration), TC-171 (integration) |
| FR-025a | TC-047 (unit), TC-048 (unit), TC-088 (integration) |
| FR-025b | TC-048 (unit) |
| FR-025c | TC-048 (unit) |
| FR-025d | TC-050 (unit) |
| FR-026 | TC-004 (api), TC-006 (unit), TC-042 (unit), TC-049 (unit) |
| FR-027 | TC-067 (integration), TC-084 (integration) |
| FR-028 | TC-100 (api), TC-162 (unit), TC-164 (integration), TC-169 (api) |
| FR-028a | TC-100 (api), TC-162 (unit), TC-164 (integration) |
| FR-029 | TC-085 (unit), TC-086 (integration), TC-087 (integration), TC-089 (api), TC-170 (api), TC-171 (integration) |
| FR-030 | TC-120 (api), TC-182 (api) |
| FR-031 | TC-122 (api), TC-161 (unit) |
| FR-032 | TC-101 (api), TC-191 (api) |
| FR-032a | TC-102 (api), TC-135 (api), TC-192 (api), TC-193 (api) |
| FR-032b | TC-079 (unit), TC-103 (api), TC-160 (unit), TC-194 (api) |
| FR-033 | TC-034 (unit), TC-104 (api), TC-168 (api), TC-169 (api) |
| FR-034 | TC-056 (integration), TC-057 (lint), TC-156 (api) |
| SC-001 | TC-068 (integration), TC-140 (manual) |
| SC-002 | TC-070 (integration), TC-077 (integration) |
| SC-003 | TC-069 (integration) |
| SC-004 | TC-099 (integration), TC-141 (manual) |
| SC-005 | TC-092 (integration) |
| SC-006 | TC-088 (integration) |
| SC-007 | TC-123 (api) |
| SC-008 | TC-065 (integration), TC-151 (integration) |
| SC-008a | TC-103 (api) |
| SC-009 | TC-118 (integration) |
| EC-1 | TC-047, TC-061 |
| EC-2 | TC-043 |
| EC-3 | TC-031 |
| EC-4 | TC-033, TC-047 |
| EC-5 | TC-038, TC-062, TC-152 |
| EC-6 | TC-098, TC-157 |
| EC-7 | TC-053, TC-055, TC-097, TC-166, TC-183 |
| EC-8 | TC-052, TC-091 |
| EC-10 | TC-024, TC-174 |
| EC-11 | TC-021, TC-116, TC-182 |
| EC-12 | TC-052, TC-153 |

## Feature files

The cases are Gherkin scenarios in `features/`, one file for each area. Each scenario has the
tags `@TC-NNN`, the layer, and the requirement IDs. Read this index first, then only the
feature files that you need. These are high-level tests; `/speckit-implement` designs the step
definitions (see CLAUDE.md "BDD levels").

| Area | File |
|------|------|
| Configuration | [features/config.feature](features/config.feature) |
| Universe and identity | [features/universe.feature](features/universe.feature) |
| Price adjustment | [features/adjustment.feature](features/adjustment.feature) |
| Storage | [features/storage.feature](features/storage.feature) |
| Quality checks | [features/quality.feature](features/quality.feature) |
| Vendor adapters | [features/adapters.feature](features/adapters.feature) |
| Backfill | [features/backfill.feature](features/backfill.feature) |
| Calendar | [features/calendar.feature](features/calendar.feature) |
| Quarantine | [features/quarantine.feature](features/quarantine.feature) |
| Refresh | [features/refresh.feature](features/refresh.feature) |
| Read API | [features/read-api.feature](features/read-api.feature) |
| Index membership | [features/membership.feature](features/membership.feature) |
| Data status | [features/status.feature](features/status.feature) |
| Intraday bars | [features/intraday.feature](features/intraday.feature) |
| Manual checks | [features/manual.feature](features/manual.feature) |

Research tasks for the tasks phase (not test cases): TC-143 (first date of Alpaca corporate
actions) and TC-144 (the real Tiingo free-plan limits). TC-083 is retired (merged into TC-088).

## Requirements without enough cases

| Requirement | Reason |
|-------------|--------|
| FR-021a (free sources only) | No rule can check "free". Only the distinct-source rule is tested (TC-005). Q6. |

## Open questions

None. All decisions (Q1 to Q38) are in [decisions.md](./decisions.md).
