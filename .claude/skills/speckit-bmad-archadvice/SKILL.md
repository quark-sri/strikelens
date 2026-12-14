---
name: speckit-bmad-archadvice
description: "System Architect (BMAD) gives read-only advice on plan.md and the design files, before the qestack test design"
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: strikelens
  source: bmad:commands/speckit.bmad.archadvice.md
  version: 0.1.0
user-invocable: true
disable-model-invocation: false
---

# Architecture Advice (BMAD System Architect)

## User Input

```text
$ARGUMENTS
```

If the user input is not empty, give it to the adviser as an extra focus.

## Steps

1. Read and follow `.specify/extensions/bmad/adviser-protocol.md`.
2. Adviser: `system-architect` from `bmad-config.yml`.
3. Files to review: `<FEATURE_DIR>/plan.md`, `research.md`, `data-model.md`, `contracts/` and
   `quickstart.md`, against `<FEATURE_DIR>/spec.md`. Also give `docs/TECH_NOTES.md` as context.
4. Output file: `<FEATURE_DIR>/reviews/architecture-advice.md`.
5. This command runs before `/speckit-qe-testdesign` in the `after_plan` hooks. When the owner
   accepts a finding that changes `plan.md` or a design file, the test design must run again
   after the change. `/speckit-qe-gate` stops `/speckit-tasks` when `plan.md` is newer than
   `test-cases.md`.
