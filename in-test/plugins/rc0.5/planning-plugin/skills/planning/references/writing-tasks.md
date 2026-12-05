# Elaborating a task

> Read before the first task of a session: what the entry looks like and how dense a task file has to be. The test throughout: an agent with no memory of this conversation reads the file and carries it out without making anything up.

## When the interview is finished

When the file could be written with no gap left, not when you have enough to start. **Facts** (what the output does now, what a path contains, how a service answers) come from a tool call. **Decisions** (which shape, where a thing lives, what counts as done, what is out of scope) come from the user; each one settled quietly becomes an assumption the executing agent inherits.

## The entry

One message, in this order:

1. **Summary**: two to four plain sentences, before any table: what is wrong or missing now, what exists after the task, and why it is worth doing.
2. **Interview result**: a table of `Decisions made | Open items | Ledger changes`, each decision written out with its question number. Nothing asked: one line instead.
3. **Implementation preview**: a table of `Action | What changes | Where | How` — Create, Modify, Delete or Touch; one sentence; the file and the symbol; the mechanism (a function, a field or a check — a pointer into a document is not one).
4. **Review**: run `plan.py reviewers`. Give the mode and one line per reviewer of this task's set, its ID and why it fits; under `none`, or `on-request` with nothing that asks for one, say so in one line. Propose `review.mode: required` when the task touches a Global Constraint, a shell, outside input, secrets, permissions or a contract, and leave out a reviewer whose concern the task does not touch. A proposal that differs from the policy goes into the frontmatter as a `review:` block (`mode: …`, `reviewers: [...]` below it, two spaces in). Then one line for the cold read — the task's `cold-read.mode` and why, a differing value as a `cold-read:` block — and one line `Model: <tier> — <why>` from `## Model tier`.
5. **Acceptance**: the criteria table, below.
6. **Readiness**: the seven rows, below.
7. **The decision**: the options as `SKILL.md` words them, after a `---`.

Then stop. The user's word decides what happens to the task.

## Acceptance criteria

One row each: `# | Criterion | Kind | Proof | Expected`.

- **Criterion** in EARS form, `WHEN <condition>, THE SYSTEM SHALL <behaviour>`, describing behaviour someone could observe. "The text is improved" is not a criterion; "WHEN the summary is generated, THE SYSTEM SHALL list every source it cites" is.
- **Proof** is the command, written so it can be pasted; **Expected** the literal output that counts as a pass.
- **Kind** is `check` when a command proves it, `judgement` when only a reviewer and the user can — the clarity of a text, the fit of a design. For a judgement, Proof names the reviewer and Expected says what the user confirms.

Then one to three failure criteria, `IF <condition>, THEN THE SYSTEM SHALL <reaction>`: the most likely way the task fails first, the seams with earlier tasks among them, each with a proof that would catch it — or the line `Failure modes: None — <why>` under the table.

Criteria say what is true afterwards; instructions say what to do. The Acceptance section proves this task; `plan.py accept` reruns the proofs of every finished task in a scope, against the output as it stands then.

## Readiness

Seven rows, each `yes` with one sentence of evidence — what was checked and what that means, not an inventory of `file:line` — before the decision is offered. A `no` is fixed in this message.

| Item | Holds when |
|---|---|
| Paths and symbols verified | every path and symbol in Context, Files and Instructions came from a tool call in this session |
| Assumptions settled | everything the task rests on is `verified` or decided by the user; an `assumed` row is named aloud with what it risks |
| Decisions recorded | every choice made here is in the task's Decision log with its source |
| Criteria check behaviour | each row has a runnable proof and a literal expected output |
| Failure modes named | one to three IF rows, the most likely failure first, or `Failure modes: None` with its reason |
| Interfaces named | From earlier tasks names every task of `depends_on` and what is used from it, with `file:line`, or `None.`; what later tasks get is a `check` criterion; a seam shared by several tasks is in a conventions file |
| Cold-readable | the file and this entry make sense to someone who has read neither this conversation nor `research.md`: no "as we discussed", no pronoun pointing at chat, no bare id (REQ, question, task) standing in for what it carries |

## Size

One task is a handful of files, one coherent change, and a proof that runs in seconds or minutes. Two signs it is more: the Files table passes about six rows, or the acceptance criteria cannot all be true at the same moment. Then offer `split`.

## Model tier

Propose the tier of the model that carries the task out, by the first row that fits:

| Tier | When |
|---|---|
| fast | the Instructions carry the whole text to write, or one mechanical edit in one file |
| standard | several files, seams between tasks, instructions in prose; the floor for reviewers |
| strongest | a design judgement, a broad understanding of the output, or a task started again after `blocked` |

A tier becomes a model name of the client at the route gate. The tier goes into the frontmatter — `executor.model` or `review.model`, as a block — only when it differs from the policy's and the executor is not `main`; otherwise it is said in the entry and not written.

## Density

- **Frontmatter** names the conventions files the task follows, the design decisions it rests on and, when it is not the policy's, the executor (an `executor:` block, `agent: <id>` below it). A task that rests on a decision takes at least one `check` criterion from that decision's Confirmation.
- **Context** says what exists now, with `file:line` for each claim, and opens with `From earlier tasks:` — each task of `depends_on` and what this task uses from it, or `None.`.
- **Instructions** name the file and the symbol per step: not "add the option" but "in `<file>`, in `<name>`, add `<what>`".
- **Files** lists every path the task touches; a missing row hides an overlap with another task. When two unfinished tasks change one file and either order is right, say so in the Decision log of one: `order free with task_NNN`.
- **Decision log** holds every choice and its source; the **Progress Log** gets its first entry when the file is written, and while the task runs it gains the run's lines (`plan.py help run`), among them `- Deviation:` for a part of the result that departs from the task and `- Debt:` for work left to pay back later (`references/verify.md`).

## The handoff

A written task is an independent block: an executing agent gets exactly the `plan.py handoff` output — the plan's Global Constraints, the text of every conventions file and design decision the task names, and the task file. A route without `plan` has no Global Constraints: write any constraint the executor must keep into the task's Context. Read the handoff before offering the decision; whatever you want to add aloud belongs in the file.

The `planning-task-cold-reader` agent gets that output alone, after `write` and after an `amend` of a written task, when the task's `cold-read.mode` asks for it, and lists its gaps, what it would have to make up; the `planning-executor` agent does the same before changing anything. Both lists are sorted as in `references/reader-findings.md`. What an executor reports afterwards is not evidence: rerun the proofs here before `done`.
