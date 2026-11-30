---
type: conventions
plan: {{plan-name}}
status: draft        # draft | approved — set by `plan.py approve`
updated: {{YYYY-MM-DD}}
drafted: {{YYYY-MM-DD}}   # written by plan.py when it creates this file
---

# Conventions: {{Title}}

> The agreed rules of one area of the work's output, `{{area}}`. Every task that names this file
> in its `conventions:` field follows it; a case it does not cover is a proposal to change it, not a
> local decision. Every section is filled or holds `None.` and the reason.

## 1. Scope

[Which part of the output these rules govern, and what they leave to other conventions files.]

{{scope}}

## 2. Rules

[One row per rule, each one a builder can follow without asking. Tier is one of three:
`always` — followed every time, with no question; `ask-first` — the builder stops before the
action and the user decides; `never` — not done, whatever a task says. The Example is taken from
the project, with its `file:line`, when the project has one; a command is given in full, with its
flags.]

| # | Rule | Tier | Example | Why |
|---|---|---|---|---|
| S1 | {{rule}} | {{always / ask-first / never}} | {{example}} | {{why}} |

## 3. Left to the builder

[The choices of this area a builder makes alone, with no question and no change proposal.
`None.` when every choice is set by a rule.]

{{left to the builder}}

## 4. Artifacts

[Files beside this one in `conventions/{{area}}/` (schemas, samples, diagrams) and what each shows.
`None.` when there are none.]

{{artifacts}}

## 5. Revision Log

| Date | Change | Why |
|---|---|---|
| {{YYYY-MM-DD}} | Initial conventions | — |
