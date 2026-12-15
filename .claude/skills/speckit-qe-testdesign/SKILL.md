---
name: speckit-qe-testdesign
description: "Design traceable test cases from spec.md and plan.md with the qestack test-case-designer method, and put each case on a test pyramid layer (unit, integration, api, ui)"
compatibility: Requires spec-kit project structure with .specify/ directory and the qestack skills (plugin or local clone)
metadata:
  author: strikelens
  source: qe:commands/speckit.qe.testdesign.md
  version: 0.1.0
user-invocable: true
disable-model-invocation: false
---

# Test Design from the Spec (qestack)

Design the test cases for the active feature in the plan phase. The output is
`<FEATURE_DIR>/test-cases.md`. Do not write test code in this step.

## User Input

```text
$ARGUMENTS
```

If the user input is not empty, use it as the focus (for example "only user story 3").

## Steps

1. **Find the feature.** From the repository root, run
   `.specify/scripts/bash/check-prerequisites.sh --json --paths-only`. Read `FEATURE_DIR` and
   `FEATURE_SPEC`. If `spec.md` or `plan.md` is missing, stop and tell the user to run
   `/speckit-specify` or `/speckit-plan` first.

2. **Read the configuration.** Read `.specify/extensions/qe/qe-config.yml`. Note the layers,
   their meaning and test folder, the manual layer and the pyramid targets.

3. **Load the qestack method.**
   - If the skill `<plugin_prefix>:test-case-designer` is available in this session, use it.
   - If not, read `<local_path>/skills/test-case-designer/SKILL.md` and
     `<local_path>/skills/test-case-designer/references/design-techniques.md`.
   - If neither is available, stop. Tell the user to install the qestack plugin
     (`/plugin marketplace add quark-sri/qestack`, then `/plugin install qestack@qestack`)
     or to set `qestack.local_path` in the configuration.
   - If `.agents/qa-project-context.md` exists, read it.

4. **Read the inputs.** Read `.specify/memory/constitution.md`, `spec.md` (user stories,
   acceptance scenarios, edge cases, functional requirements, success criteria,
   clarifications), `plan.md`, and when they exist `data-model.md`, `contracts/`,
   `research.md` and `quickstart.md`.
   - **The spec is the oracle.** Take each expected result from the spec, a contract, the data
     model or a research decision. Never take it from code.
   - If the spec has `[NEEDS CLARIFICATION]` markers, stop and recommend `/speckit-clarify`.

5. **Requirement list.** List each requirement with its ID: `FR-xxx`, `SC-xxx`, each acceptance
   scenario as `USn-ASm`, and each edge case as `EC-n` (in the order of the spec). Give each one a
   risk: high, medium or low. Money, data integrity, safety rules of the constitution and
   point-in-time rules are high risk.

6. **Design the cases** with the qestack method. For each case write:
   - `TC-NNN` ID and the covered requirement IDs
   - the category: positive, negative, boundary, error, security, concurrency, idempotency,
     resilience
   - the technique: equivalence classes, boundary values, decision table, state transition,
     pairwise, or error guessing
   - the setup and test data, and the action
   - the expected result: each observable effect, and what must NOT change; give exact values
   - the source of the expected result (for example `US1-AS2`, `FR-025a`, `research R4`)
   - "Fails when": the defect that the case catches
   - the **layer**, from the configuration, and the reason for that layer
   - the target test file in the layer's `test_dir`

7. **Choose the layer.** Use the cheapest layer that can prove the behavior:
   - business rules, math, validation and pure checks → `unit`
   - effects on the database, files, the calendar package or recorded vendor responses →
     `integration`
   - behavior that a caller sees through a public interface in `contracts/` → `api`
   - behavior that a user sees in the web dashboard → `ui` (`n/a` when the feature has no UI)
   - behavior that needs a real external service → the manual layer. It goes to `quickstart.md`
     Part B and is not automated (constitution IV).
   Do not put a business rule only in `api` or `ui` when a `unit` case can prove it.

8. **Traceability check.** Each requirement has a positive case. Each limit has boundary cases
   on both sides. Each error rule has an error case. Each success criterion has a case that
   measures it, or a manual check. List each requirement that does not, with the reason.

9. **Remove waste.** Merge cases that catch the same defect.

10. **Pyramid.** Count the automated cases on each layer. Compute the share in percent. Compare
    it with `pyramid_targets`. Explain each layer that is outside its range.

11. **Write** `<FEATURE_DIR>/test-cases.md` in the format below. If the file exists, keep the
    IDs of the cases that do not change, so that review findings still point to the right case.

12. **Report** to the user: the number of cases, the count and share for each layer, the
    requirements without enough cases, and the next step (`/speckit-qe-testreview`).

## Output format

```markdown
# Test Cases: <feature name>

**Feature**: `<feature dir>` · **Date**: <date> · **Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md)
**Method**: qestack test-case-designer · **Status**: Draft (not reviewed)

## Test pyramid

| Layer | Cases | Share | Target | Test folder |
|-------|-------|-------|--------|-------------|
| unit | n | n% | 50–80% | tests/unit |
| integration | n | n% | 10–35% | tests/integration |
| api | n | n% | 5–25% | tests/contract |
| ui | n | n% | 0–10% | tests/ui |
| manual (not counted) | n | — | — | quickstart.md Part B |

<one sentence for each layer that is outside its range>

## Traceability

| Requirement | Risk | Technique | Test cases | Categories | Gaps |
|-------------|------|-----------|------------|------------|------|

## Test cases

### <User story or requirement group>

#### TC-001: <short name>
- **Covers**: FR-005, US1-AS2 · **Category**: boundary · **Technique**: boundary values
- **Layer**: unit — <reason> · **Test file**: tests/unit/test_adjustment.py
- **Setup**: ...
- **Action**: ...
- **Expected**: ... (source: US1-AS2)
- **Must not change**: ...
- **Fails when**: ...

## Requirements without enough cases

## Open questions
```

## Gherkin format (overrides the output format below)

- Write the cases as Gherkin in `<FEATURE_DIR>/features/<area>.feature`, one file for each area.
  `test-cases.md` stays the index: conventions, pyramid, traceability, and the list of files.
- Tag each scenario: `@TC-NNN`, the layer tag, the requirement tags (`@FR-NNN`, `@USn-ASm`), and
  `@proposal-Qn` when it waits for a decision in `decisions.md`.
- Put "Fails when" as a `#` comment under the scenario title. Put the source in the tags.
- Use declarative steps in STE ("When I read the daily bars of AAA ..."), not code calls.
- Use a Scenario Outline with an Examples table for boundary values and decision tables.
- The api and ui scenarios run with pytest-bdd. Write their steps so that one step can serve
  many scenarios.
- These scenarios are high-level tests (plan phase). Do not design step definitions or test
  code here. `/speckit-implement` designs the step definitions and the low-level tests. It may
  change the step text, but not the meaning, the tags or the expected values.

## Document layout (keep work small)

- `test-cases.md` is a short index: conventions, pyramid, traceability, and a table of case files.
- The cases are in `test-cases/<area>.md`, one file for each area, each under about 150 lines.
  Read the index first, then only the area files that you need. Change only those files.
- Open questions and owner decisions go only in `<FEATURE_DIR>/decisions.md` (one row each:
  ID, question, proposal, changes, blocks, status). Other files refer to the ID ("Proposal (Qn)").
- Do not copy text between files. Do not recount or re-measure what has not changed.

## Rules

- Write in Simplified Technical English (constitution VIII).
- The cases must obey the constitution: no real external service in an automated case, a
  frozen clock for time, exact decimal values for money.
- Do not create test code, and do not change `spec.md` or `plan.md`. When you find a gap in
  the spec, put it under "Open questions".
