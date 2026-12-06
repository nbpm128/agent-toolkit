---
type: design
plan: {{plan-name}}
status: draft        # draft | approved | superseded | rejected | deprecated — set by plan.py
variant: full       # full | light — set by plan.py design
supersedes: []       # NNN of the approved decision this one replaces — set by plan.py
superseded-by: none  # NNN of the decision that replaced this one — set by plan.py
related: []          # NNN of the decisions this one depends on or affects
governs: []          # repository paths and globs of the output this decision governs
confirmation: rerun  # rerun | manual — manual leaves this decision out of the rerun at accept
updated: {{YYYY-MM-DD}}
drafted: {{YYYY-MM-DD}}   # written by plan.py when it creates this file
---

# Decision {{NNN}}: {{Title}}

> One decision of how the work is built, approved on its own. Every section is filled or holds
> `None.` and the reason.

## 1. Summary

[One sentence: "In the context of <use>, facing <concern>, we decided for <option> to achieve
<quality>, accepting <downside>."]

{{summary}}

## 2. Context

[What forces this decision: the requirement, the material as it is now (`file:line`), the
constraint. Facts only.]

{{context}}

## 3. Drivers

[The forces the choice must answer, taken from the REQ ids and the constraints: D1, D2, …]

- D1 — {{driver}}

## 4. Options weighed

[Two or three real options, each with what it gives, what it costs and the drivers it meets.]

| Option | Gives | Costs | Drivers |
|---|---|---|---|
| {{option}} | {{gives}} | {{costs}} | {{drivers met}} |
| {{option}} | {{gives}} | {{costs}} | {{drivers met}} |

## 5. Decision

[The option chosen, said so that it can be checked in the result, and why, tied to the drivers.
Diagrams are mermaid.]

{{decision}}

## 6. Assumptions

[What the decision takes as true, and what breaks if it is not.]

{{assumptions}}

## 7. Consequences

[What becomes easier, what becomes harder, what else follows.]

- Pro: {{pro}}
- Con: {{con}}
- Other: {{other}}
- Follow-up decisions: {{decisions this one now requires}}
- Revisit when: {{the event that calls for a new look}}

## 8. Confirmation

[How it is checked that the work follows this decision: a command and the output that counts
as a pass, or a judgement line — a question the user answers. Accept reruns it unless the
frontmatter says confirmation: manual.]

{{confirmation}}

## 9. Requirements

[The REQ ids of research.md this decision serves; on a route with spec, the spec requirement ids
<capability>#<requirement name>, one per line or comma-separated. Without spec, the design step is
passed when every REQ is named in at least one approved decision.]

{{REQ-NNN, …}}

## 10. Revision Log

| Date | Change | Why |
|---|---|---|
| {{YYYY-MM-DD}} | Initial decision | — |
