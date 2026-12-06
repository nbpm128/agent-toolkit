# Sorting a reader's findings

> Read when a cold reader or an executor returns its gaps: what it would have to make up or guess.

What the `planning-task-cold-reader` or `planning-spec-cold-reader` agent lists, and what an
executor lists as its gaps, is sorted item by item before anything else happens:

| Kind | What it is | Where it goes |
|---|---|---|
| already answered | the answer is in the research, a decision, a conventions file or the conversation | into the file, where the reader looked for it |
| my call | a choice the user would not want a say in, with a default that is safe to undo | into the file, a Decision log row whose Source is `default: <why>`, and a line in the next gate disclosure under calls made without asking |
| yours | a choice that changes what is delivered, its scope, a contract or a cost | one round of questions, numbered, with ★ on the recommendation |

A change proposal is none of these: it goes through Change proposals in SKILL.md. Then tell
the user the counts in one line, in their language:
`Cold read: <n> findings — <a> already answered, <b> my call, <c> yours, <d> change proposals`
(`Gaps:` in place of `Cold read:` for an executor's list).

An empty list means the file held. A task waits for its sorted findings before it runs or the
next task is elaborated; an executor's task is handed off again once the file holds the answers.
