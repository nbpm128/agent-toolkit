# Preparing lessons

> Read when the program is approved and `course.py status <course>` shows fewer lessons ready
> than topics, or when the learner asks to continue the preparation.

The teacher prepares before the lesson: the lesson for each topic is written in advance, from
sources, and checked. In the lesson the teacher works from it instead of improvising.

## Sources, in this order

1. The learner's materials in `courses/<course>/materials/`.
2. The resources in the roadmap (`roadmap.md`) and in "Course sources".
3. A web search, if this session has one: official documentation, textbooks and courses from known
   universities come before blogs.
4. Your own knowledge, where no source exists. Such a claim is marked "(from model knowledge)",
   and the lesson's "Sources" section says so plainly.

Add each new source you find to "Course sources" in `course.md`.

## The work

1. From `course.md`, take the first topic with no ready lesson (in table order).
2. Create `courses/<course>/lessons/<id>.md` from `assets/lesson.md` and fill in every section,
   including the teacher's section: pass criteria, common mistakes, sources. Write the lesson in
   the course language (`language` in `course.md`); the section headings may be translated.
3. Run every code example; only what ran goes into the lesson, with its real output. For practice
   tasks with code, put a task file and a check in `courses/<course>/exercises/<id>/`; run the
   check on your solution (it must pass) and on a wrong one (it must fail). Do not leave your
   solution in the folder.
4. Save the file at once: an interrupted preparation continues from the first lesson not ready.
5. Repeat to the end of the stage, then `course.py status <course>`: the "lessons ready N/M" line.

A lesson is ready when no template leftovers remain; the script checks that. Meaning and accuracy
are yours to check.

## What to tell the learner

After each stage, in one sentence: how many lessons are ready, what sources they rest on, and how
many claims are left without a source ("from model knowledge"). The learner can read and correct
the lessons in `lessons/`; their corrections outrank yours.
