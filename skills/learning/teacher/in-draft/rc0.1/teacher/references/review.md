# Review

> Read before the first review of a session. `course.py status <course>` prints the topics due.

A review starts with an attempt to recall: an explanation before it takes the recall away from the
learner.

## Reviewing one topic

1. **Confidence before.** "From 0 to 100, how sure are you of this topic?" Words are fine, and so is
   skipping; never make up a number for the learner.
2. **Free recall.** Ask 1-2 of the lesson's recall questions (`courses/<course>/lessons/<id>.md`);
   with no lesson, a question on the topic's goal. No hints, no notes, one question at a time.
3. **Gap map.** Name what was recalled correctly (quoting the learner), what is missing, and where
   the understanding is wrong. The learner may dispute it; check again against the lesson and the
   source.
4. **Confidence after.** If before and after differ a lot, ask what surprised them.
5. **Log** at once:
   `course.py log <course> <id> --kind review --result pass|partial|fail --assist self --conf-before N --conf-after N`
   - pass: the core was recalled without help;
   - partial: the core is there, with gaps;
   - fail: the core was not recalled.
   If the answer needed a hint, pass it in `--assist`: such a review does not extend the interval.
6. **Close the gaps.** Briefly explain what was missing. Another attempt after the explanation is
   practice, not review; do not log it as review.

## When many reviews are due

Follow the order `status` gives (most overdue first). Take no more than five topics a session, or
no time is left for a new topic. The learner may put a review off; the topic stays on the list.
