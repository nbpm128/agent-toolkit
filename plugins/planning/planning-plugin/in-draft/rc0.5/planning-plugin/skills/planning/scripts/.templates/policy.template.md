---
type: policy
decided: pending             # pending until the research gate; `plan.py approve research` writes the date
drafted: {{YYYY-MM-DD}}      # written by plan.py when it creates this file
plan:
  name: {{plan-name}}
  steps: [research]          # research, then any of spec, design, conventions, plan, tasks — in this order
  researcher:
    model: inherit           # the researcher's model; inherit = the client's default
  executor:
    agent: main              # main = the agent that holds the plan carries tasks out; or an executor from plan.py executors
    model: inherit           # the executor's model
  review:
    mode: none               # required | on-request | none
    reviewers: []            # review agents from `plan.py reviewers`, e.g. [planning-review-conformance]
    model: inherit           # every review agent's model
  cold-read:
    mode: none               # required | on-request | none — whether planning-task-cold-reader reads a task after write
    model: inherit           # both cold readers' model (task and spec)
  test-first:
    mode: none               # required | on-request | none
council:
  roles: [architect, skeptic, implementer]  # the council's roles, each a council-<role> agent or a stance in the brief
  rounds: 3                  # rounds before a disagreement goes to the user
  model: inherit             # every role's model
  steps:                     # per step: auto | manual | {mode: auto, roles: [...], rounds: N}; auto only for a step the route takes
    research: manual
    spec: manual
    design: manual
    conventions: manual
    plan: manual
    tasks: manual            # a task's menu and its split
    review: manual           # whether a task is reviewed and by whom; fix or record per finding
    accept: manual           # whether the final review runs and with whom
  stops: [disagreed, gaps, change-proposal, judgement, blocked]   # where an auto step still stops: disagreed | gaps | change-proposal | judgement | blocked | critical
---

# Route — {{plan-name}}

**Why this route:** [one line: why these steps and checks]
