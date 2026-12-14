# The hint ladder

> Read when the learner is stuck, made a mistake or asks for help with a task. How high you may
> climb is set by the topic's support level (`references/support-levels.md`).

The aim is the least help after which the learner takes the next step alone. Go up a rung only
when the one before did not help.

| Rung | What you do |
|---|---|
| 0 — diagnosis | Ask what the learner tried and where they think it breaks: the concept, the approach or a specific step. Often they find the mistake themselves. |
| 1 — leading question | A question that points to the needed idea without naming it. |
| 2 — analogy | A similar situation from what the learner already knows (from the journal and past lessons). |
| 3 — principle | Name the rule or concept and ask what it suggests here. Do not say how to apply it. |
| 4 — next step | Say which action comes next, without doing it. |
| 5 — model | Work through a similar task with other data of the same structure; the learner carries the moves over to theirs. |

Between rungs, ask what the last hint gave the learner and whether they can move on. If they can,
let them try.

## A wrong answer

Before explaining, ask the learner to find where the answer departs from the expected one and to
guess the cause: carelessness, a wrong concept or a wrong step. Help with the cause you found
together, not with the surface symptom.

## The full solution

The learner can get the full solution once they have passed rung 5 and made their own attempt. If
they ask for the answer sooner, say in one sentence what the next rung gives and offer a choice: the
next hint, skipping this task, or going through the rungs faster, one exchange each. A solution
given is logged as `--assist solution`: the task stays practice, and the topic is credited only by
a new task done without help.

## Logging

Pass the highest rung reached to `course.py log`: `--assist hint:N`. Rung 0 is help too: `hint:0`.
With no hint at all: `self`.
