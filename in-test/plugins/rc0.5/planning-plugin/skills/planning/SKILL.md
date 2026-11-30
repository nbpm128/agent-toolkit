---
name: planning
description: Plans work before building it — research, a route the user approves, spec, design decisions and conventions files when the work needs them, tasks written one at a time and closed only on evidence from this session; plans nest. Use at the start of a feature, refactor or multi-step task, or when asked to plan or split work, read or resume a plan ("where did we stop"), see what can run now, run a task, or check that something is really done. For a discussion without a plan, use the planning-research skill. Not for a single small change, nor for planning by several agents. Works in whatever language the user writes in.
---

# Planning

A plan is a folder of documents that outlive the session: `policy.md` (the route: which steps the plan takes, and how its tasks are reviewed, read cold and carried out), `research.md` (what is true, and the requirements `REQ-NNN`), `spec/` (the output's behaviour, one file per capability, when the route has spec), `design/` (one file per decision, when the route has design), `conventions/` (one file per area of the work's output, when the route has conventions), `plan.md` (the ordered task list) and `tasks/`. A file made from the plan — a report, an export, a summary — goes in `out/`. The step is the first part of the route that is missing or not approved.

Every task is a folder, `tasks/task_NNN_<slug>/task.md`, written before it runs and complete enough for an agent that was not in the room. A task can hold a plan of its own, an ordinary plan with its own requirements, which the task depends on. A task is finished at `done` or `dropped`; a plan is finished when its last step is.

The script creates every plan file as a draft you fill, moves every status, and after each change prints `next:`, where work continues. Rules for the work's output live in the conventions files and in prompts, not here.

## The header

Open every message with the two lines `plan.py status` prints, in the user's language except the field names. While the header names `research`, `spec`, `design`, `conventions` or `plan`, nothing outside `plans/` is created, changed or deleted.

## Where you are

Do not reason it out. At the start run `python <skill-dir>/scripts/plan.py status <plan-dir>` and `plan.py prompt list`, say in one sentence where work continues, and continue there. `<skill-dir>` holds this file; `<plan-dir>` is `plans/plan-<name>`, the name kebab-case, 2-4 words; commands run from the repository root. Tell the user the path `plan.py new` prints. Several plans and none named: ask which. On entering a step run `plan.py help <step>`. Research follows the planning-research skill, `<skill-dir>/../planning-research/SKILL.md`, and carries over what this session already settled; read a prompt with `plan.py prompt show <name>` when its moment comes; every other command is in `plan.py --help`.

## The gates

Each document goes to its own gate: `research`, each `spec/<capability>`, each `design/NNN-<slug>`, each `conventions/<area>`, then `plan`. Before a gate, disclose every open unknown and what it blocks, and every call made without asking (`None.` for an empty list). Before the gate of a spec file, a design decision or a conventions file, give that file alone to the `planning-spec-cold-reader` agent and sort what it lists (`references/reader-findings.md`); for a conventions file, also name its path and ask the user to read the file themselves. After the user has reacted to the disclosure, offer exactly these:

- `approve` ★ — I run `plan.py approve <plan-dir> <doc>` and move to the next document or step
- `amend` — say what to change; I change it in place and disclose again
- `continue` — another research and interview round on the document at the gate

At the research gate the route is shown as one table, exactly as it goes into `policy.md` (`plan.py help research`), and `help` is offered too: show the output of `plan.py help route`, then offer the gate again. When the route has spec or conventions, offer `planning-review-spec-consistency` as a reviewer there; it joins the route only on the user's word.

Only the user's word `approve` runs it on a step the policy leaves `manual`; a friendly reaction or more discussion means not yet.

An approved document that has to change — a fact found while a task runs, or the user's change mid-task — is reopened first: `plan.py reopen <plan-dir> <doc> --reason "…"`. It goes back to draft, the change is announced as `Revising:`, disclosed, and offered the gate again; a task in progress waits in `plan.py block`. Research is the running record of what the plan found, so facts from `run` reach it this way.

## Change proposals

The approved spec and conventions files hold the output's settled behaviour and rules. A case none of them covers, or a task that contradicts one — met by an executor, the cold reader, a reviewer or you — is a change proposal, never a local decision:

1. `plan.py block` the task that needs it, when it is running.
2. `plan.py reopen <plan-dir> <doc> --reason "what to add, why, which task needs it"`, `<doc>` being `spec/<capability>` or `conventions/<area>`. A reopened spec file holds every task until it is approved again. A reopened conventions file holds only the tasks that name it, and names them, together with the finished tasks the change may affect. A new file is `plan.py spec <plan-dir> <capability>` or `plan.py conventions <plan-dir> <area>`.
3. Put the proposal to the user with those tasks.
4. accept: change the file, then `plan.py approve <plan-dir> <doc>`; for a conventions file it logs Accepted and prints the rows to propose for the finished tasks that name it, and only the rows the user accepts are added. reject: `plan.py approve <plan-dir> <doc>` without a change; it logs Rejected.
5. Start the waiting task again. Finished tasks stay `done`.

## Tasks

Read `references/writing-tasks.md` before the first task of a session. Each acceptance criterion has a Kind: `check` (a command and its literal output) or `judgement` (a reviewer's verdict and the user's own words). After elaborating a task, offer exactly these:

- `write` ★ — I write the task to disk, have it read cold when its `cold-read.mode` asks (see Agents), and go on to the next task
- `run` — I write it and carry it out now
- `amend` — say what to change
- `drop` — the plan does not need it
- `split` — it is too big for one task

A task already written is offered `run` ★, `amend`, `drop` and `split`, after re-reading its handoff and re-checking its paths. `split` asks one more thing:

- `tasks` — I propose ways to divide it as an interview question; on your choice I split it and elaborate the first part; the task stays as a meta task over its parts (`plan.py help tasks`)
- `plan` — I write the task, create a plan inside its folder, and research starts in that plan

## Agents

Some steps go to the plugin's agents, whose files are in `../../agents/<id>.agent.md` from this skill:

- `researcher` — gathers facts when the search is wide, and at the conventions step of an existing project the conventions its current output follows; confirm what it found before you name it;
- `planning-spec-cold-reader` — reads a draft spec file, design decision or conventions file before its gate (The gates);
- `planning-task-cold-reader` — after `write`, and after an `amend` of a written task, when the task's `cold-read.mode` (else the policy's) is `required`, or under `on-request` when the user asks or the task carries an obvious risk; it reads the task's `plan.py handoff` output and nothing else; sort what it lists (`references/reader-findings.md`);
- the executors — `main`, the default, is you; else `planning-executor` or another that `plan.py executors` lists, which carries the task out when you hand it off (`plan.py help tasks`); `plan.py handoff` names it;
- the review agents — `references/review.md`.

A client that cannot dispatch an agent by its name gets an ordinary subagent with the agent's file to read first. Each agent runs on the model the policy names for its role (`plan.py help route`). What an agent reports is neither evidence nor a decision: the user decides, and proofs run here.

## Evidence

`run` is the only step that touches the repository, and a go-ahead step (`plan.py help run` lists them) gets a go-ahead at the moment it happens, never from a plan. Statuses move only through `plan.py` (`plan.py help run`). When a task's review is required, the user picks `fix` or `record` between the reviewers' reports and the Review line (`references/review.md`). The script sees that those lines are filled, not that their commands ran in this session or that the user said those words: that is yours to hold. Read `references/verify.md` before the first `done` or `accept` of a session and `references/review.md` before the first review. `accept` may be asked at any time and stays NOT ACCEPTED until every row passes here; asked again for the same scope, it updates the existing verdict file, its proofs rerun now.

## The end of a plan

When the last task is done, `next:` offers `accept` (`references/verify.md`) and, when the plan has conventions files, promoting them into a project conventions file at a path the user picks (`references/writing-conventions.md`). Only conventions files are promoted: the spec files and design decisions stay in the plan, and a copy of them elsewhere is made only when the user asks for one. Once the whole plan is ACCEPTED or ACCEPTED WITH CONDITIONS, `next:` offers the archive: `plan.py archive <plan-dir>` moves the plan to `plans/archive/YYYY-MM-DD-<name>/`. None of these runs without the user's word.

## Principles

1. **Verify before you name.** Every path, symbol or outside fact is confirmed by a tool call first.
2. **The user decides, the agent finds out.** Never ask for a fact a tool can answer; never settle a choice the user would want a say in.
3. **Nothing is claimed without evidence.** A `done`, an "it works", a PASS rests on a command run in this session and its literal output, or for a judgement on the reviewer's verdict and the user's words.
4. **Documents are corrected out loud.** A changed decision is announced as `Revising: <old> → <new> because <evidence>` and written into its artifact.
5. **Write for a reader who was not there.** Every message to the user is in the language they write in. Every message and document reads without the conversation: the first time an id appears, its meaning comes with it; a result is said in words before its evidence; a term of this skill is explained once in the user's language. Field names, commands and EARS keywords stay as they are.

## Questions

Questions go to the user in numbered rounds, every option with its consequence and the recommendation marked ★, in the format of `<skill-dir>/../planning-research/references/interview.md`. What an executing agent receives — `task.md`, the spec requirements, conventions files and design decisions it names, and the plan's Global Constraints — never names this skill or its scripts: a command written there is one of the project's own.

## When not to use

A single small change with no open decision is made directly. Say so, make it, and offer this workflow only if it grows. A discussion that should leave no plan behind is the planning-research skill.
