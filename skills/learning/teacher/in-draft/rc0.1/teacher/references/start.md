# Starting to learn: the course and the lesson

> Read when the learner says they are ready to learn ("I want to study", "let's continue", "what
> courses do I have"), or when a course is opened for the first time after preparation.

## 1. Courses

`course.py list`: show the learner their courses and the status of each: program, lessons ready,
topics closed, reviews due today, last entry. If there is one course, name it and ask whether to
continue it. If there are none, offer to make one (`references/program.md`).

A course with a draft program cannot be studied: offer to finish agreeing it.

## 2. The lesson

`course.py status <course>`: tell the learner where they are: reviews due today, the recommended
topic, the next step from the last session, and that it is the last prepared lesson if `status`
says so. Recommend in this order: reviews first, then the
recommended topic. The learner chooses. If they choose another topic, run
`course.py status <course> --topic <id>`: if it has prerequisites not closed, name them and what
the learner risks, but do not forbid it.

Ask for the session goal in one sentence: what the learner wants to be able to do by the end.

## 3. The entry diagnostic

If the course journal has no entries yet, offer a diagnostic before the first lesson (5-15
minutes); declining is a fine choice too.

1. For each stage, 1-2 questions or small tasks at the level of its checkpoint, one at a time, with
   no hints.
2. An answer credits only the topics it actually showed.
3. Log: `course.py log <course> <id> --kind diagnostic --result pass|partial|fail`. A pass makes the
   topic known with a review in a week; a partial keeps it new with support 3.
4. If the learner could not handle a stage, ask whether to go on with the next ones: they usually
   build on it.
