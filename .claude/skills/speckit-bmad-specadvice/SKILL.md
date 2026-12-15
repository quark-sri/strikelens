---
name: speckit-bmad-specadvice
description: "Business Analyst and Product Manager (BMAD) give read-only advice on spec.md before /speckit-clarify"
compatibility: Requires spec-kit project structure with .specify/ directory
metadata:
  author: strikelens
  source: bmad:commands/speckit.bmad.specadvice.md
  version: 0.1.0
user-invocable: true
disable-model-invocation: false
---

# Spec Advice (BMAD Business Analyst and Product Manager)

## User Input

```text
$ARGUMENTS
```

If the user input is not empty, give it to both advisers as an extra focus.

## Steps

1. Read and follow `.specify/extensions/bmad/adviser-protocol.md`.
2. Advisers: `business-analyst` and `product-manager` from `bmad-config.yml`, in parallel.
3. Files to review: `<FEATURE_DIR>/spec.md`. Also give `docs/ROADMAP.md` as context.
4. Output file: `<FEATURE_DIR>/reviews/spec-advice.md`.
5. Next step for the user: decide on each finding, then run `/speckit-clarify`. Tell the user
   that `/speckit-clarify` can use the accepted findings as questions.
