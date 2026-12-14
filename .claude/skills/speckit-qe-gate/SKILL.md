---
name: speckit-qe-gate
description: "Stop /speckit-tasks when the reviewed test design is missing or not accepted, and tell tasks to build the test tasks from the test case IDs"
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: strikelens
  source: qe:commands/speckit.qe.gate.md
  version: 0.1.0
user-invocable: true
disable-model-invocation: false
---

# Test Design Gate (qestack)

This command runs before `/speckit-tasks`. It checks that the test design of the active feature
exists and is accepted.

## Steps

1. Run `.specify/scripts/bash/check-prerequisites.sh --json --paths-only` from the repository
   root and read `FEATURE_DIR`.
2. Check these conditions:
   - `<FEATURE_DIR>/test-cases.md` exists.
   - `<FEATURE_DIR>/test-case-review.md` exists and its verdict line says `ACCEPT`.
   - `test-cases.md` and the files in `test-cases/` are not newer than `test-case-review.md` (no change after the review).
     Use the file modification times, or `git log -1 --format=%ct -- <file>` for committed
     files.
   - `spec.md` and `plan.md` are not newer than `test-cases.md`. If one is, the design can be
     out of date (for example after an accepted System Architect finding).
3. **When a condition fails**: stop `/speckit-tasks`. Tell the user which condition failed and
   the command to run: `/speckit-qe-testdesign`, `/speckit-qe-testreview`, or a decision by the
   owner for an ESCALATE verdict. Do not generate tasks.
4. **When all conditions pass**: tell `/speckit-tasks` to use the test design:
   - Make the test tasks from the scenarios in `features/` (index: `test-cases.md`). Each test task names the `TC-NNN` IDs that it
     implements and the test file of their layer.
   - The scenarios in `features/` are high-level. Make one implement task for each area to
     write the step definitions (pytest-bdd for the api and ui scenarios, plain pytest for unit
     and integration). The step text may change in that task; the meaning and the expected
     values may not.
   - Each `TC-NNN` with an automated layer is in exactly one test task.
   - Cases with the manual layer go to the quickstart validation task, not to a test task.
   - Keep the test tasks of each user story before its implementation tasks (test-first,
     constitution IV).
