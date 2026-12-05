---
name: planning-research
description: Explores a question with the user before anything is built — reads what exists, asks in rounds, weighs approaches, and ends with a summary of facts, decisions and open points in the chat. Writes nothing to disk. Use when the user wants to discuss, explore, brainstorm or think a question through ("let's discuss", "давай обсудим", "what are the options"), and as the research step of a plan. Not for doing the work itself.
---

# Planning research

A conversation that finds out what is true and what the user wants, before anything is built.
It writes nothing to disk and does not offer to make a plan. When it runs as the research step
of a plan, the skill that called it records the result.

## Look before you ask

Read what the question touches — the material the user pointed at and what connects to it — until
you can say how it stands today and what the question would change. Never ask what a tool can
answer. A wide search can go to the researcher agent; confirm what it found before you name it.
Every fact you state carries its source: a path with a line, a command with its output, a link.

## Ask in rounds

Questions go to the user in rounds, in the format of references/interview.md. Question 1 is the
goal itself, with your reading of it as ★. Ask only what the user decides: scope, priorities,
trade-offs, what counts as done. What this conversation already settled is not asked again.

## Weigh approaches

When there is more than one way, lay out two or three, the recommended one first, each with what
it gives and what it costs.

## When nothing is left open

End with a summary in the chat:

- Facts — what was found, each with its source.
- Decided — each decision, and who made it.
- Open — what is still unknown, and what it blocks.

Then stop, and go on only on the user's word.

## Principles

1. Verify before you name: every path, name or outside fact is confirmed by a tool first.
2. The user decides, you find out: never ask for a fact, never settle a choice the user would
   want a say in.
3. Answer in the user's language.
4. Write for a reader who was not there: a term or an id comes with its meaning the first time.
