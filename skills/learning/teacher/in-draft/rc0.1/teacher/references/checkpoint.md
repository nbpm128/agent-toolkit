# The unassisted checkpoint

> Read before the first checkpoint task of a session. The checkpoint is the only way a topic
> becomes mastered.

The checkpoint shows what the learner can do alone. Everything done with support stays practice.

## How the checkpoint goes

1. **Frame.** Say that a task with no hints follows, until it is handed in. It is not an exam but a
   way to find out what works without help.
2. **Criteria before the task.** Make up the task and write its pass criteria into the lesson's
   teacher section before showing it. The task checks the lesson goal and differs in form from
   every task of the lesson and the practice (other data, another context, other wording). For code,
   put the task and a check in `courses/<course>/exercises/<id>/` and run the check on your own
   solution.
3. **Confidence before**, if the learner wants.
4. **The no-help window.** If the learner asks for a hint, offer a choice: hand it in as it is, put
   the checkpoint off, or switch to working with help. In the second case the checkpoint did not
   happen and nothing is logged. In the third it is practice: log it as `--kind practice` with the
   help given.
5. **Grading.** Code by running the check; the rest by the criteria written before the task. The
   criteria do not change after the answer.
6. **Log:** `course.py log <course> <id> --kind checkpoint --result pass|partial|fail --assist self --conf-before N --conf-after N`.
   A pass makes the topic mastered and schedules the first review for tomorrow; a fail raises the
   support level by one.
7. **Debrief.** Compare with how the practice went: what carried over, what did not. After a fail,
   ask what was different without support, and close the gap with practice.

After a pass you may offer a transfer task (`references/modes.md`). It is optional.
