# BMAD Adviser Protocol

All `speckit.bmad.*` commands follow these steps. The command gives the adviser roles, the files
to review and the output file.

## 1. Preflight

1. Run `.specify/scripts/bash/check-prerequisites.sh --json --paths-only` from the repository
   root. Read `FEATURE_DIR`.
2. Read `.specify/extensions/bmad/bmad-config.yml`.
3. Check that BMAD is installed: the folder `_bmad/` exists and the skill of each adviser
   (`bmad_skill`) is available. If not, stop. Tell the user:
   `npx bmad-method install -m method -t claude-code -y`, then restart Claude Code. Do not
   install it yourself without the user's approval.

## 2. Run each adviser alone

Start one subagent for each adviser. Each subagent starts with a fresh context. Advisers in the
same step run in parallel and do not see each other's reports. Brief:

- "Use the skill `<bmad_skill>` as the <role>. Run headless: no greeting and no questions.
  Your intent is **validate**, read-only."
- "Review these files: <files>. The project rules are in `.specify/memory/constitution.md`.
  The project uses GitHub Spec Kit; these files are the source of truth. Do not create BMAD
  documents (PRD, architecture, tickets) and do not write to `_bmad/` output folders."
- "Focus: <focus from bmad-config.yml>."
- "Do not change any file. Return your advice as your final message, in Simplified Technical
  English, with this table and nothing that the table does not support:"

  | ID | Severity | Section | Finding | Recommendation | Evidence |
  |----|----------|---------|---------|----------------|----------|

  "Severity: blocker (the feature will fail its goal or break the constitution), major (a
  real gap or risk that changes the spec or the plan), minor (clarity). Evidence: a file and a
  section or line. Name your role in the report, for example 'System Architect'."

## 3. Save the advice

1. Write the merged advice to `<FEATURE_DIR>/reviews/<output file>`:

   ```markdown
   # <Step> Advice: <feature name>

   **Date**: <date> · **Advisers**: <roles> (BMAD, headless, read-only)
   **Files reviewed**: <files>

   ## Findings

   | ID | Adviser | Severity | Section | Finding | Recommendation | Evidence | Owner decision |
   |----|---------|----------|---------|---------|----------------|----------|----------------|
   ```

   Leave "Owner decision" empty. The owner writes `accept`, `reject` or `defer` with a reason.
2. Remove duplicates between advisers. Keep the role names. Use IDs `BA-n`, `PM-n`, `SA-n`,
   `UX-n`, `PO-n`.

## 4. Rules

- The advice never changes `spec.md`, `plan.md`, `tasks.md`, `test-cases.md` or code.
- An accepted finding goes through Spec Kit: `/speckit-clarify` or an edit of `spec.md` for the
  spec, an edit of `plan.md` and its design files for the plan, `/speckit-tasks` again for the
  tasks (constitution I: change the spec first).
- Test design and test review belong to qestack (`/speckit-qe-testdesign`,
  `/speckit-qe-testreview`). A BMAD adviser can report a testability problem in the spec, but
  it does not design or review test cases.
- Do not run the BMAD skills that `bmad-config.yml` lists under `excluded_bmad_skills`.

## 5. Report to the user

The number of findings by adviser and severity, the path of the advice file, the blockers in one
line each, and the next step of the Spec Kit flow.
