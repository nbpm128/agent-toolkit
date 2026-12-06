---
type: policy
plan: {{plan-name}}
decided: pending   # pending until the research gate; `plan.py approve research` writes the date
steps: [research, plan, tasks]   # research first, then any of design, plan, tasks, in this order
review: required                 # required | on-request | none
drafted: {{YYYY-MM-DD}}          # written by plan.py when it creates this file
---

# Route — {{plan-name}}

> Which steps this plan takes and which checks apply to it. Proposed by the agent in the
> disclosure at the research gate and settled by the same word that approves `research.md`. Changing it
> later needs the user's word again and a row in the Revision Log of `research.md`.

**Why this route:** [one line, required whenever `steps` or `review` is not the default]

<!-- Routes, for choosing one at the research gate:
  [research]               a question to settle; no code follows from it yet
  [research, plan]         a roadmap the user will carry out themselves
  [research, tasks]        a few tasks; a roadmap document would earn nothing
  [research, plan, tasks]  the default
  [research, design, plan, tasks]  the default, plus a design reviewed before the task list:
                           new components, a changed boundary or contract, a cross-service flow
  [research, design, tasks]  a design, then a few tasks
  review: required — every task gets a review line before done; on-request — when the user asks
  or a plan constraint is touched; none — the user took that job. -->
