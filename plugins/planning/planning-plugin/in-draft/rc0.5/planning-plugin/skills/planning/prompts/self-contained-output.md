---
name: self-contained-output
description: Before writing anything outside plans/ that a person will read — code and its comments, documentation, tickets, pull requests, commit messages, messages to people — including tickets or documents made from a plan.
---

# Output that stands on its own

What the work produces outlives the plan that produced it. The plan folder may be deleted, moved,
or never opened by the person who reads a comment, a ticket or a commit two months later. Write
everything outside `plans/` for a reader who has never seen the plan.

## Never in the output

- task ids (`task_003`), requirement ids (`REQ-002`), unknown ids (`ASM-001`), plan names and
  paths (`plan-export`, `plans/plan-export/...`);
- pointers into plan documents: "see research §4", "per the decision log", "as in the Strategy",
  "acceptance criterion 2";
- ids from any other planning scheme: `T3-01`, "step 2 of the plan", "phase B";
- words that lean on the planning conversation: "as decided", "the approach we chose", "per the
  plan", "as agreed".

## Write the thing the reference stands for

| Instead of | Write |
|---|---|
| `(see task_003)` in a note | `Lists the sources last: the reader checks them after the summary.` |
| `Implements REQ-002` (a change message) | `Add a source list to the summary` and, in the body, why it was needed |
| `Details in research §4` (doc) | the two or three facts from that section that the reader needs |
| Ticket: `task_002 — see plan` | what to build, why, and how to tell it is done, in plain words |
| PR: `Closes task_001-task_003` | what changed, why, how it was tested; an issue number from the tracker if there is one |

When the reason is too long for the place, link to something durable a reader can open — a design
document in the repository, an issue in the tracker — never to a file under `plans/`.

## Before you finish

Read what you wrote as someone who has never heard of the plan. Then search it for `task_`,
`REQ-`, `ASM-`, `plans/`, `plan-` and `§`. If a sentence needs the plan to be understood, rewrite
the sentence itself; do not add a pointer to the plan.

If the user explicitly asks for a plan reference in a particular output — say, a PR for reviewers
who work from the plan — do as asked for that output only.
