# Elaborating a task

> Read before the first task of a session. It says what the entry looks like and how dense a task file has to be. The test throughout: an agent with no memory of this conversation reads the file and carries it out without inventing anything.

## When the interview is finished

When the file could be written with nothing left to invent, not when you have enough to start.

**Facts** (what the code does now, what a path contains, how a service answers) come from a tool call. **Decisions** (which shape, where a thing lives, what counts as done, what is out of scope) come from the user; each one settled quietly becomes an assumption the executing agent inherits. The round continues while any decision the task rests on is unsourced.

## The entry

One message, in this order:

1. **Summary**: two to four plain sentences, before any table. Say what is wrong or missing now, what exists after the task, and why it is worth doing. When a step was just finished, give its result in one sentence, e.g. "task_002 (descriptions for the review agents) is written; the plan's check passes".
2. **Interview result**: a table of `Decisions made | Open items | Ledger changes`. Each decision is written out, with its question number in brackets after it. When there was nothing to ask, say so in one line instead.
3. **Implementation preview**: a table of `Action | What changes | Where | How`.
   - `Action` is Create, Modify, Delete or Touch.
   - `What changes` is one sentence.
   - `Where` names the file and the symbol.
   - `How` names the mechanism: a function, a field or a check. A pointer into a document is not a mechanism.
4. **Acceptance**: the criteria table, below.
5. **Readiness**: the six rows, below.
6. **The decision**: the options as `SKILL.md` words them, after a `---`.

Then stop. The user's word decides what happens to the task.

## Acceptance criteria

One row each: `# | Criterion | Proof | Expected`.

- **Criterion** in EARS form, `WHEN <condition>, THE SYSTEM SHALL <behaviour>`, describing behaviour someone could observe. "The writer is refactored" is not a criterion; "WHEN `export` runs with `--format json`, THE SYSTEM SHALL write valid JSON" is.
- **Proof** is the command, written so it can be pasted.
- **Expected** is the literal output that counts as a pass: an exit code, a line of text, a file that parses.

Criteria say what is true afterwards; instructions say what to do. Criteria that restate the instructions are none.

## Readiness

Six rows, each `yes` with its evidence, before the decision is offered. A `no` is fixed in this message, not reported as a blocker.

The user judges these rows, so the evidence is one sentence on what was checked and what that means. Name only the locations that matter, not an inventory of `file:line`. Write "every path in Files was opened in this session; `set_field` fails on a missing key, so the task adds `put_field`", not a list of twelve line numbers.

| Item | Holds when |
|---|---|
| Paths and symbols verified | every path and symbol in Context, Files and Instructions came from a tool call in this session |
| Assumptions settled | everything the task rests on is `verified` or decided by the user; an `assumed` row is named aloud with what it risks |
| Decisions recorded | every choice made here is in the task's Decision log with its source |
| Criteria check behaviour | each row has a runnable proof and a literal expected output |
| Interfaces named | what this task consumes from earlier tasks, and what later ones get from it |
| Cold-readable | the file and this entry make sense to someone who has read neither this conversation nor `research.md`. There is no "as we discussed", no pronoun pointing at chat, and no bare id (REQ, question, task) standing in for what it carries |

## Size

One task is a handful of files, one coherent change, and a proof that runs in seconds or minutes. Two signs it is more: the Files table passes about six rows, or the acceptance criteria cannot all be true at the same moment. Then offer `split`.

## Density

- **Context** says what exists now (the current shape of the code, what is present and missing) with `file:line` for each claim.
- **Instructions** name the file and the symbol per step: not "add the flag to the parser" but "in `cli/parser.py`, inside `build_parser()`, add `--format` with `choices=[...]`".
- **Files** lists every path the task touches. It is also what tells which tasks can be worked on at the same time, so a missing row hides an overlap.
- **Decision log** holds every choice and its source.
- **Progress Log** gets its first entry when the file is written.

## The handoff

A written task is an independent block: an executing agent gets exactly the `plan.py handoff` output. Read it before offering the decision; whatever you want to add aloud belongs in the file. `plan.py check` only smoke-tests this — a readable Files table, no phrase pointing at a conversation (from a short English list; a file in another language passes it unchecked); the Cold-readable row is the judgement.

An agent the task is handed to first lists what it would have to invent. An empty list means the file held; anything on it goes back into the file before work starts. What comes back afterwards is a report, not evidence: rerun the proofs here before `done`.
