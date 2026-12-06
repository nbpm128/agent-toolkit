# Reviewing a change

> Read before the first review of a session. Fresh eyes on the change before the task closes, at the depth the route asks for. The reviewer's question is not "does this work" — the evidence answers that — but what the change will cost, how it could be abused, and whether it is what the task asked for.

Whether a review is owed is the task's `review.mode`, else the policy's. When it is `none`, none of this is owed — the user took that job. When it is `on-request`, do it when the user asks, and when the change touches anything the plan's constraints called out. When it is `required`, run `plan.py review` after the proofs: it fixes the reviewers for this round in a `- Review set:` line, and `done` waits until each is named.

## The review agents

The review is split by concern, and each concern gets eyes that did not make the change. Each agent named `planning-review-*` in the plugin's `agents/` folder (`../../agents/` from this skill) reviews one concern; `plan.py reviewers` lists them with what each looks at. Who reviews this task: the agents of its `- Review set:` line when its review is required, else its own `review.reviewers`, else the policy's. The user may ask for one more, or for one alone. Give each its own subagent, with:

- the changed files, and the task file;
- for `planning-review-conformance`, also the plan's Global Constraints and the task's handoff (`plan.py handoff`), which carries the conventions files and design decisions the task names;
- for `planning-review-spec-consistency`, the task's handoff (`plan.py handoff`), which carries the spec requirements it satisfies and the conventions files it names, and the Files of the finished tasks; its `proposal:` lines go through Change proposals in SKILL.md, not into the fix list;
- for a review after a fix, the findings it answers and what the fix changed, with the word that it is a re-review of the fix — the whole task again only when the user says full (полное).

A client that cannot dispatch an agent by its name gets an ordinary subagent with the agent's file to read first.

A review agent reports and does not edit. When subagents are not available, read each review agent's file and review once per concern, one after another, and say so in the Review line.

## Scope

A finding is about what the task changed: the paths in its Files and what its Instructions asked for. A problem that was there before the task comes back as a reviewer's `pre-existing:` line: show those to the user after the ranked findings, outside the fix or record choice; the user may make a task of them. The reasons in the task's Decision log and in comments are the author's claims, and the reviewer checks them like anything else.

## Fixing and recording

The review agents rank their findings Critical, Important or Minor. When every reviewer of the set has reported, stop before changing anything: show the user each finding in one line — its rank, `file:line` and what is wrong — and offer exactly these:

- `fix` — the findings you pick (by default every Critical and Important one) are fixed, the proofs run again and you see what changed; a new review runs only on your word, and its findings come back to this gate
- `record` — I write the findings not fixed into the Review line as deferred by the user, whatever their rank, and go on to `done`

Mark `fix` ★ when a finding is Critical or Important, else `record` ★. With no finding there is nothing to choose. A finding is deferred only on the user's word, never dropped silently, and a review runs again only on the user's word.

Whoever ran the task fixes: an executor gets the handoff again with the picked findings word for word, and its report comes back here; when you ran the task, you fix. A new review after a fix covers only the fix — what it changed and whether it settles the findings — unless the user says full.

Where a finding goes when the fix is not in the changed files: against a conventions file, through Change proposals in SKILL.md; against the task file itself (the task asked for the wrong thing), `plan.py block`, the task amended with the user, then `plan.py start`.

`plan.py review` says when a round is the third or later: the loop is not converging. Then the gate offers `record` ★, `split` (the task into smaller ones) and `reopen` (the document the findings argue with) beside `fix`.

Record the result as one line in the Progress Log:

```
- Review: <files>; agents <names>; Critical <n>, Important <n>, Minor <n>; fixed: <what>; deferred: <what>
```

`agents <names>` names every reviewer of the set by its ID; `plan.py done` checks that. Zero findings is a real result and is written the same way. A review that always finds something is performing, not reading.

## The final review

At accept the final review is offered in one line; it runs on the user's word, and always when the review mode is `required`. It is done by the policy's reviewers, else by every review agent, on the review model, each given the output of `plan.py final-review <plan-dir> <scope>`: the finished tasks in scope, the union of their Files, their `IF` criteria and their Review lines. Its findings come to the same gate. There `fix` makes each picked finding a new row through `plan.py add`, run as a task — the finished tasks stay done — and `record` defers them. The Review line, `- Review: final; agents <ids>; …`, goes into `## 5. Final review` of the acceptance file; under a required review `plan.py check` holds an accepted verdict until it is there.
