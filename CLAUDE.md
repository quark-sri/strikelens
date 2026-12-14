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
- The git extension creates one branch for each feature (`NNN-short-name`).

## Writing standard

Write all documents, code comments and chat replies in Simplified Technical English (STE):
short sentences, common words, active voice, one idea in each sentence, the same term for the
same thing.

## Safety rules (summary of the constitution)

- Options: analysis and backtests only. No options orders.
- Stock orders start in paper mode. Live mode needs a config setting AND a human
  confirmation flag.
- Each order intent goes through the risk engine and is saved before it goes to a broker.
- AI output is advice only. It never creates an order.
- Tests never call real external services.
- No secrets in the repository. Use `.env` (ignored by git).
