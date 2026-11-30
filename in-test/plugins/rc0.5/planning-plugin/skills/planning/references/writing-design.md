# Writing a design decision

> Read before the first design decision of a plan. It says what one decision file holds and when it is ready for its gate. The test: someone who must build from it reads it alone and makes no choice of their own.

## One decision per file

A decision is a choice about how the work is built that later tasks must follow: a structure, a boundary, a contract, a data flow, a tool. Each gets its own file, `plan.py design <plan-dir> <slug>`, numbered in the order the decisions are made. The title names the decision itself, not its topic — "Keep the log in the script", not "Logging".

A decision comes in one of two variants, which `plan.py design` writes into its `variant:` field:

- **full** (the default) — for a choice between two or three real options: it weighs them against the drivers before it decides.
- **light** — `plan.py design <plan-dir> <slug> --light`, for a choice with one real option: it records the decision, its consequences and how it is checked, and names the alternative turned down in one line. A choice that turns out to have a second real option is written full.

## When a choice needs no decision

A choice only one task needs belongs in that task, not here. A choice that is easy to reverse, already set by the project's standards, or temporary (a workaround, an experiment) needs no decision file either.

## The sections

The full variant:

- **Summary** — one sentence: in the context of what, facing which concern, the option decided for, the quality it achieves, the downside it accepts.
- **Context** — what forces the decision: the requirement, the material as it is now (`file:line`), the constraint. Facts only, each from a tool call.
- **Drivers** — the forces the choice must answer, numbered `D1`, `D2`, …, taken from the requirements and the constraints.
- **Options weighed** — two or three real options, each with what it gives, what it costs and the drivers it meets. An option nobody would pick is not an option.
- **Decision** — the option chosen, said so that it can be checked in the result, and why, tied to the drivers. A diagram, when it helps, is mermaid.
- **Assumptions** — what the decision takes as true, and what breaks if it is not.
- **Consequences** — `Pro` (what becomes easier), `Con` (what becomes harder or costs more), `Other` (what follows that is neither), `Follow-up decisions` (the decisions this one now requires) and `Revisit when` (the event that calls for a new look).
- **Confirmation** — how it is checked that the work follows the decision: a command and the output that counts as a pass, or a judgement — a question the user answers. A task that rests on the decision takes its check from here.
- **Requirements** — what the decision serves: the REQ ids of research.md, or, on a route with spec, the spec requirement ids `<capability>#<requirement name>`. Without spec, the design step is passed when every REQ is named in at least one approved decision; a requirement no decision serves is a gap to close before the plan.

The light variant holds **Context**, **Decision** (with the alternative turned down, in one line), **Consequences**, **Confirmation** and **Requirements**, each as above.

A section the decision does not need holds `None.` and the reason. The frontmatter fields `supersedes`, `superseded-by` and `related` name other decisions by their number; `related` is yours to fill, the other two the script writes.

## How it is confirmed

The `confirmation:` field says what happens to the Confirmation at accept. `rerun`, the default: accept runs it again in that session and writes its result into section 6 of the verdict file, and an ACCEPTED verdict needs a PASS there for every such decision. `manual`: the Confirmation cannot be run again at accept — a judgement that was given once, a check of something that no longer exists — so accept lists the decision as not rerun; say why in the Confirmation section.

## What it governs

The `governs:` field lists the paths and globs of the output the decision governs, relative to the repository: `[skills/planning/scripts/planlib/]`, `[docs/*.md]`. An entry covers the path itself, everything below it, and what it matches as a glob. When the Files of an unfinished task touch such a path of an approved decision that the task's `design:` field does not name, `plan.py check` and `plan.py start` warn; the task names the decision in `design:`, or its Decision log holds the line `design/NNN not needed: <reason>`, which lifts the warning. `[]` governs nothing, and no warning comes from it.

## Before the gate

Give the file alone to the `planning-spec-cold-reader` agent. Everything it lists — a term not defined, options weighed with no decision taken, a case left open, a driver the decision does not answer — is sorted as in Sorting a reader's findings (`reader-findings.md`). Then the file goes to its own gate: `plan.py approve <plan-dir> design/NNN-<slug>`.

## Later

A decision added after plan.md exists sends the plan back to the design step until it is approved. An approved decision that has to change is reopened first: `plan.py reopen <plan-dir> design/NNN-<slug> --reason "…"`. `reopen` corrects a decision that still holds; when the choice itself changes, a new decision replaces the old one, `plan.py design <plan-dir> <slug> --supersedes NNN` — the new one names the old in `supersedes`, the old one is marked `superseded` when the new one is approved, and its text stays as it was approved.

Two more statuses take a decision out of force, each on the user's word and with the reason in its Revision Log:

- **rejected** — a draft decision that was never approved, turned down (one reopened after its approval is approved again and then deprecated): `plan.py reject <plan-dir> design/NNN-<slug> --reason "…"`.
- **deprecated** — an approved decision no longer in force, with nothing to replace it: `plan.py deprecate <plan-dir> design/NNN-<slug> --reason "…"`.

A superseded, rejected or deprecated decision keeps its text and is neither reopened nor approved again — a new decision takes its place — and no unfinished task names it: `plan.py check` names a task whose `design:` still holds one. The status `rejected` is not the `Rejected` row a reopen logs when the change it proposed was not made.

`design/log.md` lists every decision with its status, links, requirements and date; plan.py rewrites it on `design`, `approve`, `reopen`, `reject` and `deprecate`, and it is never edited by hand. Tasks name the decisions they rest on in their `design:` field, and the handoff gives the executor their text.
