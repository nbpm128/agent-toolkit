---
type: council-brief
stage: {{stage}}
roles: [{{roles}}]
rounds: {{rounds}}   # the council gets at most this many rounds before a disagreement goes to the user
opened: {{date}}
---

# Council brief — {{stage}}

> What the council is asked to decide. Written by the moderator before round 1, extended
> between rounds with the options and questions the roles raised. Carries no recommendation:
> the moderator's own pick is kept out, so the roles do not anchor on it.

## Context

[What is already true, each line with its `file:line` or literal command output, and the
artifacts the roles should read: `research.md`, the design decision or conventions file of the stage,
`plan.md`, the task file. Decisions the user already made are listed here as settled, with their
source, so nobody reopens them.]

{{context}}

## Questions

[One block per open decision, in the interview format, without ★. Two or more options, each
with its consequence on the same line. Options the roles add later keep the next free letter.]

**Q1 — {{what is being decided}}**
{{one line on why it is open}}

- A {{option}} — {{consequence}}
- B {{option}} — {{consequence}}

## Not to decide

[What the council must not decide or change: the goal, decisions the user made, go-ahead
steps (`plan.py help run` lists them). `None.` is valid.]

{{not to decide}}

## Moderator notes

[Between rounds, one block per round, headed `Round N → N+1:` (`->` also works): which new
options and questions of round N were added to the brief, and which were rejected and why.
`round` refuses to scaffold round N+1 while round N raised one and its block is missing.
`None.` before round 2.]

None.
