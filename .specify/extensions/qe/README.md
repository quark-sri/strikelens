# qe — qestack Test Design in the Plan Phase

This local Spec Kit extension adds test design to the plan phase. It uses the qestack QA
library skills and reviewer personas. It needs no qestack engine.

## Flow

```
/speckit-plan
   └─ after_plan (mandatory)
        1. /speckit-qe-testdesign  → specs/NNN/test-cases.md
        2. /speckit-qe-testreview  → specs/NNN/test-case-review.md (ACCEPT or ESCALATE)
/speckit-tasks
   └─ before_tasks (mandatory)
        /speckit-qe-gate           → stops tasks unless the review says ACCEPT;
                                     tasks make test tasks from the TC-NNN IDs
```

You can also run each command alone, for example after you change the spec.

## What each command does

| Command | qestack parts | Output |
|---------|---------------|--------|
| `/speckit-qe-testdesign` | `test-case-designer` skill | Test cases with ID, covered requirements, category, technique, exact expected result and its source, "fails when", and one pyramid layer |
| `/speckit-qe-testreview` | `testcase-reviewer` skill, `domain-oracle-reviewer` and `test-automation-architect` agents, each in its own subagent | Merged findings, fixes in `test-cases.md`, rubric scores, final pyramid, verdict |
| `/speckit-qe-gate` | — | Pass or stop for `/speckit-tasks` |

## Test pyramid layers

Defined in `qe-config.yml`: `unit`, `integration`, `api` and `ui`, each with a meaning, a test
folder and a target share. Cases that need a real external service get the `manual` layer and
go to `quickstart.md` Part B (constitution IV: automated tests never call real services).

## Where qestack comes from

1. The qestack Claude Code plugin, when it is installed:
   `/plugin marketplace add quark-sri/qestack` and `/plugin install qestack@qestack`.
2. Else the local clone in `qestack.local_path` (default `../qestack/plugins/qestack`).

## Files

- `extension.yml`: manifest and hooks.
- `qe-config.yml`: qestack location, layers, pyramid targets, review settings.
- `commands/`: the command sources. The skills in `.claude/skills/speckit-qe-*/` are made from
  these files. When you change a command, change its skill too.
- The hooks are registered in `.specify/extensions.yml`.
