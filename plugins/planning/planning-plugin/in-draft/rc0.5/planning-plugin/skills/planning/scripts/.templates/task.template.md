---
status: not-started   # not-started | in-progress | in-review | blocked | done | dropped
satisfies: [{{satisfies}}]
depends_on: [{{depends_on}}]   # task_NNN ids; plan-NNN-<slug> for a plan inside this task folder
updated: {{YYYY-MM-DD}}
drafted: {{YYYY-MM-DD}}   # set when this file was created
---

# Task {{NNN}}: {{Title}}

> [One line: what exists after this task that did not exist before.]

## Context

[What the executor needs and cannot infer: the current shape of the output, the paths and symbols
involved, what already exists and what does not. Every path confirmed by a tool call.]

From earlier tasks: {{earlier}}

## Files

| Action | Path | What changes |
|---|---|---|
| {{Create/Modify/Delete}} | {{path}} | {{what changes}} |

## Instructions

[Numbered steps, each naming the file and the symbol it touches. A step a fresh agent could
carry out without asking anything. Name the change, not the keystrokes.]

1. {{step}}

## Decision log

| Decision | Source |
|---|---|
| {{decision}} | {{user, YYYY-MM-DD / default: what and why / found: file:line}} |

## Acceptance / Verification

[Criteria in EARS form, each with its Kind, the proof and the output that counts as a pass.
Kind `check`: a command and its literal output. Kind `judgement`, for what no command can
prove: a reviewer's verdict and the user's own words, recorded under `- Verified:`. A
criterion nobody can prove either way is not a criterion. Then one to three failure criteria,
IF <condition>, THEN THE SYSTEM SHALL <reaction>, the most likely first, the seams with earlier
tasks included; or, when none applies, the line Failure modes: None — <why> under the table.]

| # | Criterion | Kind | Proof | Expected |
|---|---|---|---|---|
| 1 | WHEN {{condition}}, THE SYSTEM SHALL {{behaviour}} | check | {{command}} | {{literal output}} |
| 2 | IF {{condition}}, THEN THE SYSTEM SHALL {{reaction}} | check | {{command}} | {{literal output}} |

## Progress Log

[One entry per working session, newest last. `- Verified:` carries the command and its literal
output and is what lets this task reach `done`. `- Review:` carries the review result and is
required when the route says `review.mode: required`.]

#### {{YYYY-MM-DD}}
- Status: not-started
