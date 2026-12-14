# Preparing lessons

> Read when `course.py status <course>` says "prepare the next batch" or prints "last prepared
> lesson", or when the learner asks to prepare more lessons.

The teacher prepares before the lesson: lessons are written in advance, from sources, and checked.
In the lesson the teacher works from them instead of improvising. Preparation runs in batches,
one step ahead of the learner: the program often changes after the first lessons, and lessons
prepared far ahead go to waste.

## Sources, in this order

1. The learner's materials in `courses/<course>/materials/`.
2. The resources in the roadmap (`roadmap.md`) and in "Course sources".
3. A web search, if this session has one: official documentation, textbooks and courses from known
   universities come before blogs.
4. Your own knowledge, where no source exists. Such a claim is marked "(from model knowledge)",
   and the lesson's "Sources" section says so plainly.

Add each new source you find to "Course sources" in `course.md`.

## The batch

`course.py status <course>` prints "next batch to prepare": the ids of the topics in it. The
script picks them: open topics with no ready lesson, in table order, at most `batch` of them (the
field in the frontmatter of `course.md`, 5 by default). When fewer topics are left, the batch is
all of them. When the learner chose a topic with no lesson (`status --topic`), the batch starts
with it. Prepare exactly the topics listed, no more.

The learner may ask for another batch size ("prepare 3 at a time", "do the whole course"): set
`batch` in `course.md`, run `course.py check <course>`, then `status` again for the new list.

## The work

For each topic of the batch, in the order listed:

1. Create `courses/<course>/lessons/<id>.md` from `assets/lesson.md` and fill in every section,
   including the teacher's section: pass criteria, common mistakes, sources. Write the lesson in
   the course language (`language` in `course.md`); the section headings may be translated.
2. Run every code example; only what ran goes into the lesson, with its real output. For practice
   tasks with code, put a task file and a check in `courses/<course>/exercises/<id>/`; run the
   check on your solution (it must pass) and on a wrong one (it must fail). Do not leave your
   solution in the folder.
3. Save the file at once: an interrupted preparation continues from the first lesson not ready.

Then stop: run `course.py status <course>` and check the "lessons ready N/M" line. Do not start
the next batch on your own.

A lesson is ready when no template leftovers remain; the script checks that. Meaning and accuracy
are yours to check.

## What to tell the learner

After each batch: which topics were prepared, what sources they rest on, and how many claims are
left without a source ("from model knowledge"). Then offer to start the first prepared lesson, or
to prepare the next batch if the learner prefers to read ahead. The learner can read and correct
the lessons in `lessons/`; their corrections outrank yours.

## The last prepared lesson

When `status` prints "last prepared lesson", the current topic is the last one with a ready
lesson. Tell the learner at the start of that lesson, and again at its end: after it, the next
batch has to be prepared, which takes a few minutes. Then offer to prepare it now or in the next
session.
