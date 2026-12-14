# Modes on request

> Read when the learner asks for one of the modes below, or when `course.py status <course>`
> prints "weekly review: due" or "the course is complete".

Every mode goes into the journal. An attempt that can be graded is `practice` with the real help
and result; modes do not close topics.

## Teach me (teach-back)

The learner explains the topic to you as to a fellow student who does not know it. You ask honest
beginner questions — "why is that?", "what if …?" — and note where the explanation breaks. At the
end, a list of gaps and one task on the largest. Log: `practice`, the result by whether the
explanation held without your hints.

## Transfer

After a passed checkpoint: one near-transfer task (the same idea in another context) and one far
transfer (the idea in another field). The learner first says what the task shares with the topic.
Log: `practice` with the note "transfer".

## Confidence calibration

Before each task of the session, a confidence of 0-100; after, the result. At the end, show the
gaps from the journal (`--conf-before` / `--conf-after`): where the learner overrated and where
they underrated themselves. Use only the numbers the learner gave.

## Checking AI claims

After your explanation, the learner names one place where it may be wrong, one thing worth
checking, and a source to check it in. If the learner found your mistake, admit it and fix the
lesson.

## The weekly review

1. Show from the week's journal: how many tasks were solved alone / with hints / with a solution,
   which hint rungs were needed, the results of checkpoints and reviews.
2. The learner names the pattern: what works, where they get stuck.
3. The learner sets one goal for the week, about the way they learn, not only about topics.
4. Log: `course.py log <course> - --kind weekly --note "<goal for the week>"`.

## End of the course

When every topic is closed: a weekly review over the whole course, the list of skipped topics with
the question whether to return to them, and the reviews still on the schedule.
