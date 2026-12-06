---
name: planning-council
description: Runs planning with a council of agents — an architect, a skeptic and an implementer argue each open decision in rounds, the agreed ones are settled without the user, and only real disagreements come back as interview questions. Use when the user wants several agents to discuss, debate, cross-check or co-write a plan, its research, its design, its task list or a task, or asks for more autonomous planning ("let the agents decide", "обсудите план агентами", "council", "debate the plan"). Needs the planning skill beside it. Not for a plan the user wants to drive question by question; use planning alone then.
---

# Planning Council

planning with one change: the interview is held first among agents, then with the user. Everything in `../planning/SKILL.md` holds — its artifacts, header, gates, commands, evidence and principles. Read it first; this file only says what the council changes.

If `../planning/scripts/plan.py` is not there, the planning skill is missing: say so to the user and do not open a council.

A council session is a folder, `<plan-dir>/council/NN-<stage>/`: `brief.md` (the questions), `round-N/<role>.md` (one position per role per round) and `result.md` (the votes, then the resolutions). The stage is `research`, `spec-<capability>` (one spec file, a `/` of its capability written `.`), `design-NNN` (one design decision), `conventions-<area>` (one conventions file), `plan`, a `task_<id>` (`task_3`, `task_1.2`), or, at an `auto` step, a decision point's stage (`references/automatic-steps.md`). You are the moderator: you write the brief, spawn the roles, count the votes and carry the result into the plan. You never vote.

## What changes in planning

| planning | with the council |
|---|---|
| Research: the planning-research skill | Read and gather facts as the planning-research skill says (`../planning-research/SKILL.md`), then hold a council on the `research` stage; the user gets only the splits |
| Spec: one capability per file | Draft `spec/<capability>/spec.md`, then a council on `spec-<capability>` weighs its requirements, priorities and scenarios before that file's gate |
| Design: one decision per file | Draft `design/NNN-<slug>.md`, then a council on `design-NNN` weighs its open choices before that file's gate |
| Conventions: one area per file | Draft `conventions/<area>.md`, then a council on `conventions-<area>` weighs its rules before that file's gate |
| Plan: fill `plan.md` | Draft `plan.md`, then a council on `plan` reviews the cut, order and dependencies |
| Elaborate a task, then `write` | `write` the draft first (the implementer needs it on disk), then a council on `task_<id>`; the decision offered afterwards is planning's for a written task: `run` ★, `amend`, `drop`, `split`; at an `auto` tasks step, a `task_<id>-menu` session decides it |
| Disclosure before a gate | Adds every council resolution and every dissent from `result.md` |

Gates and menus are the user's at a `manual` step; at an `auto` step the council decides them, and only `plan.py` sets a status. Question 1 of research — the goal itself — is always asked of the user before any council: it is in the brief's Context as settled.

## A session

```
python <skill-dir>/scripts/council.py open <plan-dir> <stage>
```

1. **Brief.** Fill `brief.md` as its template says: Context with sources, every open decision as a question with two or more options and their consequences, no ★. A decision the user already made is Context, not a question.
2. **Round.** `council.py round <session-dir>` scaffolds the position files and prints one prompt per role. Spawn every role in one message, dispatching one subagent per role, in parallel, each able to write only its own position file. When they return, check the files exist; do not summarise them.
3. **Votes.** `council.py votes <session-dir>`. A question is `agreed` only when every role chose the same option. It writes the table into `result.md` and says what is next:
   - exit 3 — disagreements remain and a round is left. Put the roles' New options and New questions into the brief, or reject them, and say which in a `Round N → N+1:` block under the brief's Moderator notes; then round again. When the last round raised a New question, or a New option the brief lacks, `round` refuses until that block exists.
   - exit 4 — the rounds are used up. Each disagreement, and each gap left, goes to the user (below).
   - exit 0 — everything agreed.
4. **Resolve.** Fill Resolutions: an agreed question has source `council round N`; a disagreed one only `user <date> <answer>`. Fill Dissent. Fill Moderator actions: every step you took outside the counted flow — a `round --force`, a change to the skill's own files, anything you settled that the votes did not — or `None.`. Write each decision into its artifact as planning says — research Q&A Log and Unknowns, the task's Decision log — with the same source.
5. **Close.** `council.py close <session-dir>` sets `status: closed` only if every question has a resolution, no disagreement was settled by the council, and Moderator actions names every forced round (`council.py` records each `--force` that bypassed its guard). Then continue planning's step: the disclosure and the gate.

The roles, the rounds and the roles' model come from the policy's `council` group (`roles`, `rounds`, `model`; a task's own `council:` group at its `task_NNN` stage); without it, `architect, skeptic, implementer`, three rounds, the client's model. `--roles` and `--rounds` on `open` override them. At the `research` and `plan` stages, before `open`, offer the user the `minimalist` in place of the `implementer` in one line — it asks what can be left out, while the implementer's check of the handoff serves task stages — and on their yes open with `--roles architect,skeptic,minimalist`. A role without an agent file `../../agents/council-<role>.agent.md` in the plugin gets its stance written into the brief. The plugin's agents are council-architect, council-skeptic, council-implementer and council-minimalist; the rules every role shares stay in this skill's `agents/_common.md`.

## Escalation

A disagreement goes to the user in planning's interview format, one round holding all of them. Each option line carries the roles that chose it and their argument in one clause, so the consequence is theirs, not yours:

```
**Q2 — <what is being decided>**
Council disagreed after round 3: architect, implementer → B; skeptic → A.

- A <option> — skeptic: <argument>
- B ★ <option> — architect, implementer: <argument>
```

★ goes to the council's majority; with no majority, to the option whose failure is cheapest to undo, and say that is why. Your own pick never sets it.

A gap the last round leaves open goes to the user too, as an interview question with options and consequences, naming the role that raised it; the answer goes into the task file. This holds even when an agreed decision seems to answer it: whether it does is a judgement, and judging is not yours. A task with an open item is not offered `run`.

## Automatic steps

When `policy.md` makes a step `auto` (`council.steps`), each decision planning would put to the user at that step becomes one session, and you are its moderator: `council.py open` with the point's stage writes the question and its options; you paste the facts into Context, run the rounds and the votes, close, write the `- Decided:` line, and carry the option out. You never answer, frame or add an option. At a stop in `council.stops`, when no option has a majority, at the goal and at a go-ahead step (`plan.py help run` lists them), the user decides; run `council.py report` then and after the last `auto` step. Read `references/automatic-steps.md` before the first `auto` step of a session.

## Header

Under planning's two header lines, while a session is open, one more: `council: <session> — <state>` as `council.py status <plan-dir>` prints it.

## Principles

planning's five, and three of the council's own:

1. **Agreement is counted, not judged.** `agreed` is what `votes` prints; a near-consensus is a disagreement.
2. **The moderator does not vote.** Your pick stays out of the brief, the rounds and the escalation, whose ★ is the council's majority. What you did outside the count is in Moderator actions.
3. **What the council settled, the user can see.** Every council decision is in `result.md` and in the gate disclosure; the user may reopen any of them with `amend`.

## Commands

| When | Run |
|---|---|
| a step needs decisions; the stages: research\|spec-<capability>\|design-NNN\|conventions-<area>\|plan\|task_<id>, and at an auto step their decision points (references/automatic-steps.md) | `council.py open <plan-dir> <stage> [--roles a,b,c] [--rounds N] [--findings N]` |
| brief filled, or the last votes said round | `council.py round <session-dir>` |
| every role of the round has written | `council.py votes <session-dir>` |
| resolutions written | `council.py close <session-dir>` |
| the header, and where sessions stand | `council.py status <plan-dir>` |
| before every gate, beside `plan.py check` | `council.py check <plan-dir>`, exit 0 |
| an auto step stops, or the last auto step ends | `council.py report <plan-dir>` |

Plan, task and council files never name this skill or its scripts.

## When not to use

A plan with one or two open decisions: a council costs three agents a round. Ask the user directly as planning does, and say why.
