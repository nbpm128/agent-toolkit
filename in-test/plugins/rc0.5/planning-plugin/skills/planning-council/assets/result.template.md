---
type: council-result
stage: {{stage}}
status: open   # open | closed — set only by council.py close
updated: {{date}}
---

# Council result — {{stage}}

## Votes

{{votes}}

## Resolutions

[One row per question of the brief. Source is `council round N` for a question every role agreed
on in the last round, or `user YYYY-MM-DD <their words or 2B>` for one the user settled. A
question the roles disagreed on in the last round can only have a user source, except `council
majority round N`: the option most roles chose after the last round, at an auto step without
`disagreed` in council.stops; its Decision cell starts with that option's letter, and Dissent names every other
role. Written to names the artifact and section the decision went into.]

| Q | Decision | Source | Written to |
|---|---|---|---|
| {{Q1}} | {{decision}} | {{council round N / user YYYY-MM-DD 1B}} | {{research.md §3}} |

## Dissent

[For each question the council agreed on with a low-confidence vote, or settled after someone
changed position: who, and the argument they gave up. The user reads this at the gate.
`None.` is valid.]

{{dissent}}

## Moderator actions

[Every step the moderator took outside the counted flow: each `round --force` (name it as
`round N forced` and say why), each change to the skill's own files during the session, anything
settled that the votes did not settle. `close` refuses while a forced round is not named here.
`None.` is valid.]

{{moderator actions}}
