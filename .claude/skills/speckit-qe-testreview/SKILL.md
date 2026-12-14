---
name: speckit-qe-testreview
description: "Review test-cases.md with independent qestack reviewers (testcase-reviewer, domain-oracle-reviewer, test-automation-architect), fix the findings, and accept the test design"
compatibility: Requires spec-kit project structure with .specify/ directory and the qestack skills (plugin or local clone)
metadata:
  author: strikelens
  source: qe:commands/speckit.qe.testreview.md
  version: 0.1.0
user-invocable: true
disable-model-invocation: false
---

# Test Design Review (qestack)

Review the test design of the active feature, fix the findings, and record the verdict. The
output is `<FEATURE_DIR>/test-case-review.md` and an updated `<FEATURE_DIR>/test-cases.md`.

## User Input

```text
$ARGUMENTS
```

If the user input is not empty, use it as an extra focus for the reviewers.

## Steps

1. **Find the feature.** Run `.specify/scripts/bash/check-prerequisites.sh --json --paths-only`
   from the repository root and read `FEATURE_DIR`. If `test-cases.md` does not exist, stop and
   tell the user to run `/speckit-qe-testdesign` first.

2. **Read the configuration.** Read `.specify/extensions/qe/qe-config.yml`: the reviewers, the
   layers, the pyramid targets and `max_rounds`.

3. **Find each reviewer.**
   - `testcase-reviewer` is a skill: `<plugin_prefix>:testcase-reviewer`, or
     `<local_path>/skills/testcase-reviewer/SKILL.md` with
     `references/review-rubric.md`.
   - `domain-oracle-reviewer` and `test-automation-architect` are agents:
     `<plugin_prefix>:<name>` when the plugin is installed, or the file
     `<local_path>/agents/<name>.md`.
   - If a reviewer is not available, stop and tell the user how to install qestack.

4. **Run the reviewers in parallel, each one alone.** Start one subagent for each reviewer.
   Each subagent starts with a fresh context, so it did not write the design (qestack reviewer
   rule 1). Give each subagent the same brief:
   - "You are the <reviewer>. Read your instructions in <path or plugin agent>. Follow them
     exactly."
   - Scope: `<FEATURE_DIR>/test-cases.md`. The oracle: `spec.md`, `contracts/`,
     `data-model.md`, `research.md`, and `.specify/memory/constitution.md`.
   - "There is no test code yet. Review the designed test cases as a test case document."
   - For `testcase-reviewer`: "Score each test case T1 to T7. For T5 and T6, score the planned
     set-up: fakes only at the system boundary, a frozen clock, own test data."
   - For `test-automation-architect`: "Check the layer of each case against the layer
     definitions in `.specify/extensions/qe/qe-config.yml`, and the pyramid shape against
     `pyramid_targets`. A case on a higher layer than needed is a finding."
   - For `domain-oracle-reviewer`: "Check each expected result against the spec, and list the
     missing negative, boundary and error cases for each requirement."
   - "Do not change any file. Return your report with the JSON findings block."
   Do not show one reviewer the report of another reviewer.

5. **Merge the findings.** Remove duplicates. When two reviewers disagree, keep the finding with
   the stronger evidence from the spec and note the conflict. Sort by severity: blocker, major,
   minor.

6. **Fix.** Change `test-cases.md` for each blocker and major finding: correct an expected
   result, add a missing case, move a case to a cheaper layer, or remove a case that catches no
   defect. Keep the IDs of the cases that do not change. Fix minor findings when the fix is
   small. Update the pyramid table and the traceability table.
   - When a finding shows a gap or a conflict in `spec.md`, do not change the spec. Put it in
     the review under "Spec issues" and tell the user to run `/speckit-clarify` or to change the
     spec first (constitution I).

7. **Loop.** Run the reviewers again on the changed file. Stop when there is no open blocker or
   major finding, or after `max_rounds` rounds.

8. **Write** `<FEATURE_DIR>/test-case-review.md` in the format below. Set the status line in
   `test-cases.md` to `Reviewed — ACCEPT` or `Reviewed — ESCALATE`.

9. **Report** to the user: the verdict, the number of rounds, the findings by severity (fixed
   and open), the final pyramid, the spec issues, and the next step: `/speckit-tasks` when the
   verdict is ACCEPT, or a decision by the owner when it is ESCALATE.

## Output format

```markdown
# Test Case Review: <feature name>

**Date**: <date> · **Rounds**: n · **Verdict**: ACCEPT | ESCALATE
**Reviewers**: testcase-reviewer, domain-oracle-reviewer, test-automation-architect (independent subagents)

## Summary

| Severity | Found | Fixed | Open |
|----------|-------|-------|------|
| blocker | | | |
| major | | | |
| minor | | | |

## Final test pyramid

| Layer | Cases | Share | Target | In range |
|-------|-------|-------|--------|----------|

## Findings

| ID | Reviewer | Severity | Test case | Finding | Fix | Status |
|----|----------|----------|-----------|---------|-----|--------|

## Rubric scores (testcase-reviewer, last round)

| Test case | T1 | T2 | T3 | T4 | T5 | T6 | T7 | Verdict |
|-----------|----|----|----|----|----|----|----|---------|

## Spec issues

## Open findings for the owner
```

## Verdict rules

- **ACCEPT**: no open blocker or major finding, each requirement has a positive case, and each
  layer outside its pyramid range has a reason that the architect accepts.
- **ESCALATE**: an open blocker or major finding remains after `max_rounds` rounds, or a spec
  issue blocks a case. The owner decides.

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
- The reviewers only report. Only this command changes `test-cases.md`.
- Do not create test code, and do not change `spec.md` or `plan.md`.
