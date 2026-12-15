# bmad — BMAD Advisers for Spec Kit

This local Spec Kit extension uses agents of the [BMAD Method](https://github.com/bmad-code-org/bmad-method)
as **advisers**. They review the Spec Kit files at fixed steps and write their advice. They never
change a Spec Kit file. The owner decides on each finding. Spec Kit stays the source of truth.

## Advisers

| Role | BMAD skill | Step | Reviews | Output |
|------|-----------|------|---------|--------|
| Business Analyst | `bmad-agent-analyst` | after `/speckit-specify` | `spec.md` | `reviews/spec-advice.md` |
| Product Manager | `bmad-agent-pm` | after `/speckit-specify` | `spec.md` | `reviews/spec-advice.md` |
| System Architect | `bmad-agent-architect` | after `/speckit-plan`, before the test design | `plan.md`, `research.md`, `data-model.md`, `contracts/` | `reviews/architecture-advice.md` |
| UX Designer | `bmad-agent-ux-designer` | after `/speckit-plan`, only for a web UI | `spec.md`, `plan.md` | `reviews/ux-advice.md` |
| Product Owner | `bmad-agent-po` | after `/speckit-tasks` (optional) | `tasks.md` | `reviews/tasks-advice.md` |

The BMAD skills call their advisers by persona names (Mary, John, Winston, Sally, Sofia). This
project uses the role names only.

## Full flow with the qe extension (qestack)

```
/speckit-specify
   └─ after: Business Analyst + Product Manager advice ──► owner decides
/speckit-clarify        (uses the accepted spec findings)
/speckit-plan
   └─ after: 1. System Architect advice (+ UX Designer advice when there is a UI)
             2. qestack test design      (/speckit-qe-testdesign)
             3. qestack test review      (/speckit-qe-testreview)
/speckit-tasks
   ├─ before: qestack gate (review ACCEPT, design newer than spec and plan)
   └─ after:  Product Owner advice (optional)
/speckit-analyze → /speckit-implement
```

## Clash check: qestack and the BMAD advisers

| # | Possible clash | Risk | Resolution in this project |
|---|----------------|------|----------------------------|
| 1 | Both can design and review tests: BMAD has the Test Architect module (TEA) and `bmad-qa-generate-e2e-tests`; qestack has `test-case-designer`, `testcase-reviewer` and the review personas. | Two test designs with different IDs and layers. | qestack owns test design and test review. TEA is not installed. `bmad-qa-generate-e2e-tests` is in `excluded_bmad_skills`. A BMAD adviser can report a testability problem in the spec, but it does not design tests. |
| 2 | Two "architects": the BMAD **System Architect** and the qestack **Test Automation Architect**. | Confusing names and overlapping advice. | Different scopes. The System Architect reviews the system design (`plan.md`). The Test Automation Architect reviews the test layers and the pyramid (`test-cases.md`). Each report names its full role. |
| 3 | Order in `after_plan`: an accepted System Architect finding changes `plan.md` after the test design. | Test cases that follow an old plan. | The System Architect runs first (priority 1), the test design after it (priorities 2 and 3). The qe gate stops `/speckit-tasks` when `plan.md` or `spec.md` is newer than `test-cases.md`. |
| 4 | BMAD agents write their own documents (PRD, architecture, tickets) in `_bmad/` output folders. | A second source of truth next to `specs/`. | The advisers run headless in **validate**, read-only mode. They return a report. Only the extension writes, and only to `specs/NNN/reviews/`. |
| 5 | BMAD build skills (`bmad-agent-dev`, `bmad-build`) build code without a Spec Kit spec. | Breaks constitution I (no code without an approved spec and plan). | These skills are in `excluded_bmad_skills`. `CLAUDE.md` forbids them. `/speckit-implement` builds the code. |
| 6 | Skill routing: `bmad-review` and the `bmad` agent trigger on words like "review"; qestack and code review skills trigger on the same words. | The wrong skill runs for a request. | The hooks call each skill by its exact name. For ad hoc requests, name the skill. |
| 7 | Project context files: BMAD `bmad-project-context`, qestack `.agents/qa-project-context.md`, and `CLAUDE.md`. | Three descriptions of the project that can disagree. | `CLAUDE.md` and the constitution are the reference. Do not generate the BMAD project context. If qestack needs its context file, make it from `CLAUDE.md`. |
| 8 | Writing style: BMAD personas use their own voice. | Documents not in STE (constitution VIII). | The protocol asks for STE. The extension rewrites the merged advice in STE before it saves it. |
| 9 | Cost: each step starts several subagents. | Slow and expensive runs. | The UX Designer and Product Owner advice are optional. The UX Designer skips features with no web UI. |

No clash remains that blocks the flow. Clashes 1, 3 and 5 need the rules above to stay in force.

## Install BMAD (once, with the owner's approval)

```bash
npx bmad-method install -m method -t claude-code -y
```

This needs Node.js 22+ and `uv`. It adds `_bmad/` and `.claude/skills/bmad-*` to the repository.
Restart Claude Code after the install. The advisers stop with a clear message when BMAD is not
installed.

## Files

- `extension.yml`: manifest and hooks. The hooks are registered in `.specify/extensions.yml`.
- `bmad-config.yml`: the advisers, their BMAD skills and focus, and the excluded BMAD skills.
- `adviser-protocol.md`: the shared steps of all adviser commands.
- `commands/`: the command sources. The skills in `.claude/skills/speckit-bmad-*/` are made from
  these files.
