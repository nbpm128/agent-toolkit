---
name: planning-beta
description: Plans work before building it — research, a route the user approves, tasks written one at a time and closed only on evidence from this session; plans nest. Use at the start of a feature, refactor or multi-step task, or when asked to research an approach, plan or split work, read or resume a plan ("where did we stop"), see what can run now, run a task, or check that something is really done. Not for a single small change, nor for planning by several agents. Works in whatever language the user writes in.
---

# Planning Beta

A plan is a folder of documents that outlive the session: `policy.md` (the route), `research.md` (what is true, and the requirements `REQ-NNN`), `design.md` (how it is built, when the route asks for it), `plan.md` (the ordered task list) and `tasks/`. The step is the first artifact of the route that is missing or not approved.

Every task is a folder, `tasks/task_NNN_<slug>/task.md`, written before it runs and complete enough for an agent that was not in the room. A task can hold a plan of its own, `plan-NNN-<slug>/`: an ordinary plan with its own requirements, which the task depends on. A task is finished at `done` or `dropped`; a row of `plan.md` with no folder is not; a plan is finished when its last step is.

The script creates every plan file as a draft you fill and moves every status, and after each change prints `next:`, where work continues. A task's Files describe the disk after the task, so they are compared with it only once the task is `done`. Rules for the work's output live in prompts, not here.

## The header

Open every message with the two lines `plan.py status` prints, in the user's language except the field names. While the header names `research`, `design` or `plan`, nothing outside `plans/` is created, changed or deleted.

## Where you are

Do not reason it out. At the start run `python <skill-dir>/scripts/plan.py status <plan-dir>` and `plan.py prompt list`, say in one sentence where work continues, and continue there. `<skill-dir>` holds this file; `<plan-dir>` is `plans/plan-<name>`, the name kebab-case, 2-4 words, picked before the first message; commands run from the repository root. Several plans and none named: ask which. On entering a step run `plan.py help <step>`: the route's `research`, `design`, `plan`, `tasks`, then `run` and `accept`, and `plan.py help interview` before the first question round; read a prompt with `plan.py prompt show <name>` when its moment comes; every other command is in `plan.py --help`.

## The gates

Before the gate, disclose every open unknown and what it blocks, every call made without asking, and the proposed route; `None.` for an empty list. After the user has reacted to the disclosure of `research.md`, `design.md` or `plan.md`, offer exactly these:

- `approve` ★ — I run `plan.py approve <plan-dir> research` (or `design`, `plan`) and move to the next step of the route
- `amend` — say what to change; I change it in place and disclose again
- `continue` — another research and interview round on the document at the gate; past the research gate the approved `research.md` is not reopened, and a fact that changes it is announced as `Revising:`

Only the user's word `approve` runs it; a friendly reaction or more discussion means not yet. A route of `[research]` is finished at an approved `research.md`.

## Tasks

Read `references/elaborate.md` before the first task of a session. After elaborating a task, offer exactly these:

- `write` ★ — I write the task to disk and go on to the next task
- `run` — I write it and carry it out now
- `amend` — say what to change
- `drop` — the plan does not need it
- `split` — it is too big for one task

A task already written is offered `run` ★, `amend`, `drop` and `split`, after re-reading its handoff and re-checking its paths. `split` asks one more thing:

- `tasks` — I propose ways to divide it as an interview question; on your choice I split it and elaborate the first part
- `plan` — I write the task, create a plan inside its folder, and research starts in that plan

## Evidence

`run` is the only step that touches the repository. Statuses move only through `plan.py start`, `block`, `done` and `drop`; `start` and `done` refuse while `plan.py check` fails, and `done` also until the Progress Log holds a filled `- Verified:` (and `- Review:` when the route requires it). The script sees that those lines are filled, not that their commands ran in this session: that is yours to hold. Read `references/verify.md` before the first `done` of a session and `references/review.md` before the first review. `accept` may be asked at any time and stays NOT ACCEPTED until every row passes here; asked again for the same scope, it updates the existing verdict file, its proofs rerun now.

## Principles

1. **Verify before you name.** Every path, symbol or outside fact is confirmed by a tool call first.
2. **The user decides, the agent finds out.** Never ask for a fact a tool can answer; never settle a choice the user would want a say in.
3. **Nothing is claimed without evidence.** A `done`, an "it works", a PASS rests on a command run in this session and its literal output.
4. **Documents are corrected out loud.** A changed decision is announced as `Revising: <old> → <new> because <evidence>` and written into its artifact.
5. **Only `run` touches the repository,** and outward-facing steps (deploy, publish, delete, spend) get a go-ahead at the moment they happen, never from a plan.
6. **Answer in the user's language.** Every message to the user in the chat is in the language they write in.
7. **Write for a reader who was not there.** Every message and document reads without the conversation. The thing comes before its number: the first time an id appears, its meaning comes with it. A result is said in words before its evidence. A term of this skill is explained once in the user's language. Field names, commands and EARS keywords stay as they are.

## Questions

Questions go to the user in numbered rounds, every option with its consequence and the recommendation marked ★, in the format `plan.py help interview` prints. What an executing agent receives — `task.md` and the plan's Global Constraints — never names this skill or its scripts: a command written there is one of the project's own.

## When not to use

A single small change with no open decision is made directly. Say so, make it, and offer this workflow only if it grows.
