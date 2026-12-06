# Automatic steps

Read before the first auto step of a session: what the moderator does at each decision point.

## When it applies

A step that `council.steps` in `policy.md` makes `auto`. The planning skill alone, and a `manual` step, put every decision to the user. The goal — research question 1 — is asked of the user before any council.

## Decision points

| Step | Point | Stage | Options `open` writes |
|---|---|---|---|
| research, spec, design, conventions, plan | a document's gate | `research-gate`, `spec-<capability>-gate`, `design-NNN-gate`, `conventions-<area>-gate`, `plan-gate` | approve, amend, continue |
| tasks | a written task's menu | `task_<id>-menu` | run, amend, drop, split |
| tasks | how to split | `task_<id>-split` | tasks, plan |
| tasks | the cold read under `on-request` | `task_<id>-cold-read` | read, skip |
| review | the review under `on-request` | `task_<id>-review` | per reviewer: review, skip |
| review | the findings | `task_<id>-findings`, `--findings N` | per finding: fix, record; from the third review round also split, reopen |
| accept | the final review | `accept-<scope>-review` | per reviewer: review, skip |

A task is written before its menu. A document's own open questions are argued first in its own session (`research`, `design-NNN`, `task_<id>`).

## Stage names

| Base | Suffixes |
|---|---|
| `research`, `spec-<capability>`, `design-NNN`, `conventions-<area>`, `plan` | none, `-gate` |
| `task_<id>` | none, `-menu`, `-split`, `-cold-read`, `-review`, `-findings` |
| `accept-<scope>` | `-review` |

`<id>` is any task id form — `3`, `003`, `1.2`; `open` refuses any other stage.

## One session

1. **Open** `council.py open <plan-dir> <stage>`, with the step's roles and rounds. It writes the Questions and Not to decide; you write no option.
2. **Paste the facts** into Context: the document at a gate; the task's `plan.py handoff` output for a menu, split or cold read; the handoff and the changed files for a review; the reviewers' report word for word for the findings, each question naming its finding; the scope's `plan.py final-review` output for the final review.
3. **Rounds and votes**, as SKILL.md says.
4. **Settle** each question by the votes:
   - agreed — every role chose one option; source `council round N`;
   - after the last round, at an auto step without `disagreed` in `council.stops`, the option more roles chose than any other — source `council majority round N`, the Decision cell starting with its letter, every other role named in Dissent; `votes` prints which applies;
   - no majority (two or more options with most votes; two roles who differ have none), or a disagreement with `disagreed` listed, stops the step.

   Each question is settled on its own; one that stops stops the session.
5. **Close**, write each settled question's `- Decided:` line, and carry the option out with planning's command.

## Content

`amend` (the change), `split` into `tasks` (the parts, each `<slug>=REQ-NNN[,REQ-NNN]`) and `fix` (what to change) take their content from the `## Content` of the positions of the roles that chose the option. Different content from those roles is a new question in the next round, said in Moderator notes; in the last round it is a stop.

## The Decided line

```
- Decided: <point> — <option>; by <agents>; council/NN-<stage>
- Decided: <point> — <option>; by <agents>; council/NN-<stage> (majority, round N)
- Decided: <point> — <option>; by user <date> — "<their words>"
```

`<point>` is `gate`, `menu`, `split`, `cold-read`, `review <reviewer>`, `findings <n>` or `final-review <reviewer>`; `<agents>` are the agent ids of the session's roles, never `main`. Write it right after `close`, as the newest line of:

| Point | Into |
|---|---|
| a gate | the document's Revision Log (a spec file's, in its `record.md`): a row with Change `Decided: gate — <option>`, Why the rest |
| a task's points | the task's Progress Log; the command that carries it out writes after it |
| the final review | section 5 of the acceptance file, before its Review line |

At an auto step `plan.py` refuses a guarded transition until its line stands, naming the session to open; `next:` says `decide:`. `plan.py check` holds every line.

## Stops

| Stop | Met |
|---|---|
| `disagreed` | a question not agreed after the last round, or differing content in it |
| `gaps` | a gap a `task_<id>` session leaves open after its last round |
| `change-proposal` | a role, a reviewer or a run proposes one |
| `judgement` | before `done` of a task with a `judgement` criterion |
| `blocked` | an outcome `blocked`, or three failed attempts |
| `critical` | a findings report holding a Critical finding, before its session opens |

Only the stops `council.stops` lists apply; the goal and a go-ahead step (`plan.py help run` lists them) always stop, and so does no majority. At a stop, leave an open session open, run `council.py report`, and tell the user what waits; `next:` says `stopped:`. The decision is then the user's as planning puts it: write their answer as a Decided line `by user <date> — "<their words>"` and close the session with that source.

## The report

`council.py report <plan-dir>` rewrites `out/autonomous-run.md` from the Decided lines and sessions: each decision in session order, the dissent, where the run stopped. Run it at every stop and after the last auto step; write nothing into it.
