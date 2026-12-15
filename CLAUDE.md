# StrikeLens — Guidance for Claude Code

## Read first

1. `.specify/memory/constitution.md` — the rules. They have priority over this file.
2. `docs/ROADMAP.md` — the vision, the 12 specifications and the phases.
3. `docs/TECH_NOTES.md` — technology preferences for `/speckit-plan`.
4. `.specify/feature.json` — the active feature folder, when one exists.
5. `docs/HANDOFF.md` — the current status, the decisions and the next steps.

## Workflow

This project uses Spec Kit. Do the steps in this order for each feature:
`/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` →
`/speckit-analyze` → `/speckit-implement`.

- The plan phase includes test design (local `qe` extension, `.specify/extensions/qe/`). After
  `/speckit-plan`, the hooks run `/speckit-qe-testdesign` (writes `test-cases.md`, each case on
  a test pyramid layer) and `/speckit-qe-testreview` (independent qestack reviewers, writes
  `test-case-review.md`). `/speckit-tasks` starts only when the review verdict is ACCEPT, and
  its test tasks cite the `TC-NNN` IDs.
- BMAD agents are read-only advisers (local `bmad` extension, `.specify/extensions/bmad/`):
  the Business Analyst and the Product Manager after `/speckit-specify`, the System Architect
  after `/speckit-plan` (before the test design), and optional UX Designer and Product Owner
  advice. Advice goes to `specs/NNN/reviews/`. The owner decides on each finding; accepted
  findings change the spec or plan through Spec Kit.
- Do not use BMAD build or test skills (`bmad-agent-dev`, `bmad-build`, `bmad-build-auto`,
  `bmad-qa-generate-e2e-tests`, `bmad-code-review`). Spec Kit builds the code. qestack owns test
  design and test review.

- Do not write application code for a feature that has no approved spec and plan.
- When behavior changes, change the spec first.
- Branches: `main` and `develop` are protected (GitHub ruleset): no direct push, no
  force-push, no deletion. `develop` is the working branch. Start each feature branch
  (`NNN-short-name`, made by the git extension) from `develop`. Open a pull request from the
  feature branch to `develop`. When the work is complete, open a pull request from `develop`
  to `main`.

## Models in /speckit-implement

- Give each well-scoped task (one test file, one module or one adapter) to the `implementer`
  subagent (Sonnet, `.claude/agents/implementer.md`). The main session keeps design, spec
  questions and cross-module work.
- At each phase checkpoint, before the commit, run the `reviewer` subagent (Opus,
  `.claude/agents/reviewer.md`) on the phase diff. Fix each blocker and major finding first.
- These are project subagents. They are not the BMAD build or review skills, which stay out
  of use.

## Working efficiently

- Put each fact in one place. Refer to it by ID or link. Do not copy it.
- Keep each document small: an index file plus one file for each area. Read the index first.
- Each feature has `specs/NNN/decisions.md`: the one list of open questions and owner decisions.
- Spend effort on the items that change the outcome: blockers, wrong results, owner decisions.
  Do not spend it on counts, percentages or re-checks of things that did not change.

## Writing standard

Write all documents, code comments and chat replies in Simplified Technical English (STE):
short sentences, common words, active voice, one idea in each sentence, the same term for the
same thing.

Requirements in `spec.md` use EARS patterns (ubiquitous, event-driven "When", state-driven
"While", unwanted behavior "If ... then", optional "Where"), with "shall". The spec template
override is `.specify/templates/overrides/spec-template.md`.

Test cases use Gherkin in `specs/NNN/features/<area>.feature`. Each scenario has tags: the case
ID (`@TC-NNN`), the layer (`@unit`, `@integration`, `@api`, `@ui`, `@manual`), the requirement
IDs (`@FR-NNN`), and `@proposal-Qn` when it waits for an owner decision. Use Scenario Outline
with Examples for boundary values. The api and ui scenarios run with pytest-bdd (the Python
Cucumber runner), which reads these same feature files. Unit and integration cases run as plain
pytest and cite the TC ID.

BDD levels: the feature files of the plan phase are high-level tests. They fix the behavior:
the scenario, its tags, the trigger, the expected values and the "Fails when" line. The
step definitions and the low-level tests are designed in `/speckit-implement`. Then the step
text can change to fit the step code, but the meaning, the IDs and the expected values must
not change. Change the step text in the same feature file (one copy). When behavior must
change, change the spec first, then the scenario.

## Safety rules (summary of the constitution)

- Options: analysis and backtests only. No options orders.
- Stock orders start in paper mode. Live mode needs a config setting AND a human
  confirmation flag.
- Each order intent goes through the risk engine and is saved before it goes to a broker.
- AI output is advice only. It never creates an order.
- Tests never call real external services.
- No secrets in the repository. Use `.env` (ignored by git).

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
