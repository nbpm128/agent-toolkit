---
course: {{course title}}
program: draft
batch: 5
language: {{the language the course is taught in}}
source: {{roadmap.md if the learner gave a roadmap, otherwise "learner's request"}}
created: {{creation date YYYY-MM-DD}}
---

# {{course title}}

## Learner

[What the learner said about themselves while the program was agreed: the course goal in their words, their current level, time per week, what they already know and what they want to skip. Only what was said, no guesses.]

## Course goal

[What the learner will be able to do at the end of the course, in one or two checkable sentences.]

## Topics

[One row per topic, in the order of study. A topic is one skill that a task can check, worth 1-3 lessons. id is lowercase kebab-case and unique. "requires" lists the ids of direct prerequisites, comma-separated, or "—". A new topic has status new, support 4, review "—", step "—". After the program is approved only course.py changes these rows. Delete this paragraph.]

| id | stage | topic | requires | status | support | review | step |
|---|---|---|---|---|---|---|---|

## Stages

[For each stage: a "### Name" heading, the goal of the stage and its checkpoint — what the learner will do alone at the end of the stage. Delete this paragraph.]

## Course sources

[The resources the course rests on: from the roadmap, the learner's materials in materials/, the ones found while preparing. One line per source: a name and a URL or path. Delete this paragraph.]
