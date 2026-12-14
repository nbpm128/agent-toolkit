# Agreeing the program

> Read when the learner asks for a course (on a topic or from a roadmap), or when
> `course.py status` prints "program: draft".

The program is the agreement with the learner on the goal, the level and the topics. Until the
learner explicitly approves it, it is a draft, and no lessons are prepared from it.

## 1. Create the course

Pick a short course id (lowercase kebab-case) and run `course.py new <course>`. If a course with
that id exists, do not create a second one: show `course.py list` and ask whether to continue the
existing course or give the new one another name.

If the learner gave a roadmap (a file, text or a link), read all of it with a tool and save it
verbatim to `courses/<course>/roadmap.md` (for a link, the URL on the first line). If it cannot be
read, ask the learner to paste the text. Tell the learner they can put their own materials (notes,
chapters, documentation) in `courses/<course>/materials/`.

Set `language` in `course.md` to the language the learner writes in, unless they ask for another.

## 2. The first draft, in one message

Fill in `course.md`: the "Learner" section with only what the learner has said; the topics and
stages from the roadmap or, without one, from your understanding of the subject. Then show the
learner in one message:

- the stages, each with its goal and its list of topics;
- the questions the program is a guess without: the goal (what they want to be able to do and
  why), their current level, time per week, what they already know;
- 2-4 suggestions on what to add or drop, each with why;
- the number of topics: once approved, a lesson is prepared for each.

How to cut topics:

- A topic is one skill that a task can check, worth 1-3 lessons. "The whole subject" cannot be
  checked by one task; a tiny topic turns the course into hundreds of rows. A year's plan is
  usually 30-60 topics, a month's 8-15.
- Order runs from foundations to application; "requires" lists only direct prerequisites.
- With a roadmap, its topics and their order stay; your additions are only suggestions.

## 3. Changes

Put each answer of the learner into `course.md` and show the changes briefly. `course.py check
<course>` must pass after every change.

## 4. Approval

Only the learner's explicit word approves the program: "approve", "approved", "I approve".
"Looks fine" or a new question is not approval yet: ask whether they approve the program.

After approval: `course.py approve <course>`. The command refuses while `course.md` has template
leftovers or format errors; fix them and run it again. Then prepare the first batch by
`references/preparation.md`: `course.py status <course>` names its topics. Lessons are prepared
in batches of `batch` (5 by default), not the whole course at once. If the learner names another
batch size, at approval or at any time later, set `batch` in the frontmatter of `course.md` and
run `course.py check <course>`.
