---
name: speckit-bmad-uxadvice
description: "UX Designer (BMAD) gives read-only advice on the user interface parts of the spec and plan; skips features with no user interface"
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: strikelens
  source: bmad:commands/speckit.bmad.uxadvice.md
  version: 0.1.0
user-invocable: true
disable-model-invocation: false
---

# UX Advice (BMAD UX Designer)

## User Input

```text
$ARGUMENTS
```

## Steps

1. Check if the feature has a web user interface: `spec.md` or `plan.md` describes screens, a
   dashboard or pages. A command line or a library API is not a web user interface. If there is
   no web user interface, say "UX advice skipped: no user interface in this feature" and stop.
2. Read and follow `.specify/extensions/bmad/adviser-protocol.md`.
3. Adviser: `ux-designer` from `bmad-config.yml`.
4. Files to review: `<FEATURE_DIR>/spec.md` and `plan.md`.
5. Tell the adviser: "Do not create DESIGN.md, EXPERIENCE.md or BRAND.md files."
6. Output file: `<FEATURE_DIR>/reviews/ux-advice.md`.
