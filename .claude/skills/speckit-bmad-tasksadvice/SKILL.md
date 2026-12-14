---
name: speckit-bmad-tasksadvice
description: "Product Owner (BMAD) gives read-only advice on the slicing and order of tasks.md"
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: strikelens
  source: bmad:commands/speckit.bmad.tasksadvice.md
  version: 0.1.0
user-invocable: true
disable-model-invocation: false
---

# Tasks Advice (BMAD Product Owner)

## User Input

```text
$ARGUMENTS
```

## Steps

1. Read and follow `.specify/extensions/bmad/adviser-protocol.md`.
2. Adviser: `product-owner` from `bmad-config.yml`.
3. Files to review: `<FEATURE_DIR>/tasks.md` against `spec.md` and `test-cases.md`.
4. Tell the adviser: "Do not create tickets and do not set up a ticket store. Review the task
   list only."
5. Output file: `<FEATURE_DIR>/reviews/tasks-advice.md`.
6. Next step for the user: decide on each finding, then `/speckit-analyze`.
