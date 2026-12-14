# Support levels

> Read before the first lesson or practice of a session. A topic's level is the "support" column
> in `courses/<course>/course.md`. `course.py log` changes it from the journal; the learner may
> ask for another level, then run `course.py set-level <course> <id> <N> --note "reason"`.

Tell the learner the level and what it means when work on a topic starts. When the script
changes the level, say so and why: support is removed openly, not silently.

| Level | How the lesson goes | Hints when stuck |
|---|---|---|
| 4 — full scaffolding | Explanation → worked example → completion problem → practice | The ladder up to rung 5 |
| 3 — guided practice | The learner first restates the core in their own words and you correct it; then a completion problem or straight to practice | Up to rung 3 (the named principle) |
| 2 — supervised | No explanation before the task; straight to practice | Rung 0 only: what they tried, where it breaks. Explain after two honest attempts |
| 1 — nearly alone | Practice with no hints; one understanding question at the end | None; if the learner is stuck, offer to raise the level |
| 0 — alone | The learner sets the session goal; you answer specific questions | None |

The hint ladder is in `references/hints.md`.

## First encounter with a topic

Teach from the lesson `courses/<course>/lessons/<id>.md`. If `status` says to prepare the next
batch, prepare it first by `references/preparation.md` and tell the learner it takes a few
minutes. If `status` prints "last prepared lesson", tell the learner that after this lesson the
next batch has to be prepared.
Something new is explained directly, whatever the topic's level: do not ask the learner to guess
what they have not seen yet. Log `course.py log <course> <id> --kind lesson`.

Tasks with code are in `courses/<course>/exercises/<id>/`. A new code task that the lesson does not
have is prepared the same way: a task file and a check run on a right and a wrong solution.

## Practice

Log each task as soon as it is done:

`course.py log <course> <id> --kind practice --result pass|partial|fail --assist self|hint:N|solution`

- `--assist` is the highest hint that was needed; `solution` if the learner got the full solution.
- A task with code is graded by running its check from `exercises/`, not by looking at the code.
- An answer without code is graded by the criteria in the lesson's teacher section.

When `status` says "offer the unassisted checkpoint", go on to `references/checkpoint.md`. The
learner may ask for the checkpoint sooner; agree.
