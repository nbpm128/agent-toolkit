# Verifying a task

> Read before the first `done` of a session, and before the first `accept`. It says what counts as evidence; `plan.py done` refuses until it is in the Progress Log, and an accept verdict stays NOT ACCEPTED until it is in the verdict file.

## What counts as evidence

Run the proof command of every acceptance row, in this session, against the output as it now stands. Paste the command and its literal output into the Progress Log, then run `plan.py done`; it writes the status line:

```
#### 2026-09-22
- Did: added the source list to the summary in `report/summary.md` and its check in `checks/sources.sh`.
- Review: report/summary.md, checks/sources.sh; agents planning-review-quality; Critical 0, Important 0, Minor 1; fixed: 1; deferred: none
- Verified:
  - Run: `sh checks/sources.sh report/summary.md`
    Result: exit 0; 12 sources, each cited in the text
- Status: in-progress -> done
```

A reader six weeks later can rerun the line and see the same thing.

A criterion of Kind `judgement` has no command. Its evidence is a reviewer's verdict and the user's own words with the date, one line under `- Verified:`:

```
  - judgement 2: planning-review-quality — "the section reads without the chat"; user 2026-09-22 — "yes, that works"
```

The words are the user's, quoted as said in this session; `plan.py done` refuses while the line is missing, and cannot tell whether the user said them — that part is yours.

Not evidence: a summary of an output, a run from an earlier session, a command that would have proved it, a sub-agent's report, a test that was not executed here, and a passing run against an output that has changed since. When a proof cannot be run — it needs a machine, a credential or a service you do not have — say so, say what would prove it, and leave the task `in-progress`.

## A failed proof

Before changing anything, write what failed:

```
- Failed: 2 — AssertionError: 11 sources, expected 12; cause: the list skips the appendix; evidence: report/summary.md:40
```

Then make one change and run the proof again: one change per attempt, so each attempt says what it tested. A cause outside the task's Files goes its own way — `plan.py block` for a fact the task waits on, Change proposals for a spec or conventions file, `plan.py reopen` for an approved document — not into a change here. The Proof and the tests it names stay as they are: a proof that seems wrong is a question for the user. After three failed attempts, stop and tell the user, or block; `plan.py done` warns past three since the last start. The Acceptance section stays as it was when the task started: to change it, block, amend it with the user and start again — `done` refuses a changed one.

## Deviations and debt

A result that departs from the task, or leaves work for later, says so in its own Progress Log line, written when it is known and before `plan.py done` — never only inside the Did or Outcome line:

```
- Deviation: the guide is named writing-spec-files.md, not writing-spec.md as the task says — an earlier task deleted that name, and reusing it would make that task's record false
- Debt: three older reports still list their sources without links; bringing them in line is a task of its own
```

- **Deviation** — a part of the result that differs from what the task file says: what differs and why. A change of an approved document is not a deviation: it is a reopen, or a change proposal for a spec or conventions file.
- **Debt** — work the task leaves to pay back later: what is left, and what it costs while it stays. Paying it back is a task of its own, added with `plan.py add` only on the user's word.

A line that says nothing is a finding of `plan.py check`. `plan.py status` counts both kinds in a note and `plan.py status --verbose` lists them; `plan.py accept` writes the lines of the tasks in scope into section 7 of its verdict file.

## Before an accept verdict

The same standard, one level up: every requirement in scope needs a proof run here, now, against the current state. A task that was verified three days ago is evidence that it passed three days ago. Rerun it.

`plan.py accept <plan-dir> <scope>` — `all`, `task_001` or `task_001-task_003` — creates `acceptance-<scope>.md` with the verdict NOT ACCEPTED. Asked again for the same scope, it does not create a second file: that file is updated in place, every proof in its table rerun now. Its sections:

1. **Requirements in scope** — a row per requirement: the tasks that deliver it, the proof run here, PASS or FAIL. A P3 requirement that no finished task carries may be deferred instead, on the user's word: its Verdict reads `DEFERRED — <reason>; user <YYYY-MM-DD> — "<the user's words>"`. No other requirement is deferred.
2. **Evidence** — each command and its literal output, pasted.
3. **Findings** — everything that did not pass, and what it blocks; `None.` is valid.
4. **Verdict** — ACCEPTED; ACCEPTED WITH CONDITIONS, naming each condition and who owes it; or NOT ACCEPTED, with the shortest route to a pass.
5. **Final review** — offered in one line, run on the user's word and always under `review.mode: required` (`plan.py final-review`, `references/review.md`): its Review line, or `Not run — <why>`.
6. **Decisions confirmed** — a row per approved design decision in force whose `confirmation:` is `rerun`: its Confirmation run here — a command with its output in section 2, or for a judgement the user's words — and PASS or FAIL. A decision whose `confirmation:` is `manual` has no row; accept names it as not rerun.
7. **Deviations and debt** — the Deviation and Debt lines of the tasks in scope, written by accept; a line a task gains later is added here.

ACCEPTED needs every row of sections 1 and 6 to say PASS with its output beside it, a deferred row excepted. Any verdict but NOT ACCEPTED needs every line of the tasks in scope in section 7, a filled Review line in section 5 under a required review, and `plan.py check` to exit 0; the check names a verdict that claims more than its file shows.

## After the verdict

When the `acceptance-all.md` of a top plan is ACCEPTED or ACCEPTED WITH CONDITIONS, `next:` offers the archive; offer it in one line. On the user's word, `plan.py archive <plan-dir>` moves the plan, with the plans nested in it, to `plans/archive/YYYY-MM-DD-<name>/`, `<name>` without `plan-`. It refuses a nested plan, a plan whose `acceptance-all.md` is missing or not accepted, a plan `plan.py check` finds problems in, and a target that exists. The archive is a record: its Files paths no longer resolve from the project, and no command runs on it, so promote the conventions files first when the user wants them promoted (`references/writing-conventions.md`). The spec files and design decisions move with the plan: they are not promoted, and a copy of them elsewhere is made only when the user asks for one.
