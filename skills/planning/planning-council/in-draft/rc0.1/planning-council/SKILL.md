---
name: planning-council
description: Runs planning-alpha with a council of agents — an architect, a skeptic and an implementer argue each open decision in rounds, the agreed ones are settled without the user, and only real splits come back as interview questions. Use when the user wants several agents to discuss, debate, cross-check or co-write a plan, its research, its task list or a task, or asks for more autonomous planning ("let the agents decide", "обсудите план агентами", "council", "debate the plan"). Needs planning-alpha beside it. Not for a plan the user wants to drive question by question; use planning-alpha alone then.
---

# Planning Council

planning-alpha with one change: the interview is held first among agents, then with the user. Everything in `../planning-alpha/SKILL.md` holds — its artifacts, header, gates, commands, evidence and principles. Read it first; this file only says what the council changes.

A council session is a folder, `<plan-dir>/council/NN-<stage>/`: `brief.md` (the questions), `round-N/<role>.md` (one position per role per round) and `synthesis.md` (the tally, then the resolutions). The stage is `research`, `plan` or a `task_NNN`. You are the moderator: you write the brief, spawn the roles, run the tally and carry the result into the plan. You never vote.

## What changes in planning-alpha

| planning-alpha | with the council |
|---|---|
| Research: interview the user | Read and gather facts as alpha says, then hold a council on the `research` stage; the user gets only the splits |
| Plan: fill `plan.md` | Draft `plan.md`, then a council on `plan` reviews the cut, order and dependencies |
| Elaborate a task, then `write` | `write` the draft first (the implementer needs it on disk), then a council on `task_NNN`; the decision offered afterwards is alpha's for a written task: `run` ★, `amend`, `drop`, `split` |
| Disclosure before a gate | Adds every council resolution and every dissent from `synthesis.md` |

Gates stay the user's. Only the word `approve` sets a status; the council never does. Question 1 of research — the goal itself — is always asked of the user before any council: it is in the brief's Context as settled.

## A session

```
python <skill-dir>/scripts/council.py open <plan-dir> <stage>
```

1. **Brief.** Fill `brief.md` as its template says: Context with sources, every open decision as a question with two or more options and their consequences, no ★. A decision the user already made is Context, not a question.
2. **Round.** `council.py round <session-dir>` scaffolds the position files and prints one prompt per role. Spawn every role in one message, as parallel subagents with write access (general-purpose); each writes only its own file. When they return, check the files exist; do not summarise them.
3. **Tally.** `council.py tally <session-dir>`. A question is `agreed` only when every role chose the same option. It writes the table into `synthesis.md` and says what is next:
   - exit 3 — splits remain and a round is left. Put the roles' New options and New questions into the brief, or reject them, and say which in a `Round N → N+1:` block under the brief's Moderator notes; then round again. When the last round raised a New question, or a New option the brief lacks, `round` refuses until that block exists.
   - exit 4 — the rounds are used up. Each split, and each Would invent item left, goes to the user (below).
   - exit 0 — everything agreed.
4. **Resolve.** Fill Resolutions: an agreed question has source `council round N`; a split one only `user <date> <answer>`. Fill Dissent. Fill Moderator actions: every step you took outside the counted flow — a `round --force`, a change to the skill's own files, anything you settled that the tally did not — or `None.`. Write each decision into its artifact as alpha says — research Q&A Log and Unknowns, the task's Decision log — with the same source.
5. **Close.** `council.py close <session-dir>` sets `status: closed` only if every question has a resolution, no split was settled by the council, and Moderator actions names every forced round (`council.py` records each `--force` that bypassed its guard). Then continue alpha's step: the disclosure and the gate.

Default roles `architect, skeptic, implementer`, three rounds; `--roles` and `--rounds` on `open` change them. A role without `agents/<role>.md` gets its stance written into the brief.

## Escalation

A split goes to the user in alpha's interview format, one round holding all of them. Each option line carries the roles that chose it and their argument in one clause, so the consequence is theirs, not yours:

```
**Q2 — <what is being decided>**
Council split after round 3: architect, implementer → B; skeptic → A.

- A <option> — skeptic: <argument>
- B ★ <option> — architect, implementer: <argument>
```

★ goes to the council's majority; on a tie, to the option whose failure is cheapest to undo, and say that is why. Your own pick never sets it.

A Would invent item the last round leaves open goes to the user too, as an interview question with options and consequences, naming the role that raised it; the answer goes into the task file. This holds even when an agreed decision seems to answer it: whether it does is a judgement, and judging is not yours. A task with an open item is not offered `run`.

## Header

Under alpha's two header lines, while a session is open, one more: `council: <session> — <state>` as `council.py status <plan-dir>` prints it.

## Principles

alpha's five, and three of the council's own:

1. **Agreement is counted, not judged.** `agreed` is what `tally` prints; a near-consensus is a split.
2. **The moderator does not vote.** Your pick stays out of the brief, the rounds and the escalation, whose ★ is the council's majority. What you did outside the count is in Moderator actions.
3. **What the council settled, the user can see.** Every council decision is in `synthesis.md` and in the gate disclosure; the user may reopen any of them with `amend`.

## Commands

| When | Run |
|---|---|
| a step needs decisions | `council.py open <plan-dir> research\|plan\|task_NNN [--roles a,b,c] [--rounds N]` |
| brief filled, or the last tally said round | `council.py round <session-dir>` |
| every role of the round has written | `council.py tally <session-dir>` |
| resolutions written | `council.py close <session-dir>` |
| the header, and where sessions stand | `council.py status <plan-dir>` |
| before every gate, beside `plan.py check` | `council.py check <plan-dir>`, exit 0 |

Plan, task and council files never name this skill or its scripts.

## When not to use

A plan with one or two open decisions: a council costs three agents a round. Ask the user directly as alpha does, and say why.
