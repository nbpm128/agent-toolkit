---
type: design
plan: {{plan-name}}
status: draft        # draft | approved — set by `plan.py approve`
updated: {{YYYY-MM-DD}}
drafted: {{YYYY-MM-DD}}   # written by plan.py when it creates this file
---

# Design: {{Title}}

> How the decided direction of `research.md` is built, as one picture the user reviews before any
> task is written. Every section is filled or holds `None.` and the reason; diagrams are mermaid.

## 1. Boundaries

[What is inside this change and what it talks to: users, services, stores, queues. A context
diagram when more than two parties are involved.]

{{boundaries}}

## 2. Components

[The parts that are added or changed, where each lives (`path/`), and what each owns. Name the
existing components they extend, with `file:line`.]

{{components}}

## 3. Data flow

[How data moves through the components for the main cases, as a flowchart. Where it is stored,
transformed or leaves the system.]

{{data flow}}

## 4. Sequences

[A sequence diagram for each interaction worth one: the happy path and the error paths that
change what the caller sees.]

{{sequences}}

## 5. Decisions

[One row per decision the design rests on. `Requirement` names the REQ ids it serves; every REQ of
research.md appears in this document at least once.]

| # | Decision | Options weighed | Why this one | Risk | Requirement |
|---|---|---|---|---|---|
| D1 | {{decision}} | {{options}} | {{why}} | {{risk}} | REQ-001 |

## 6. Test strategy

[What is tested at which level, the cases that prove each requirement, and what is left untested
and why.]

{{test strategy}}

## 7. Contracts

[Interfaces other code or people depend on: endpoints, messages, schemas, CLI flags, with their
errors. `None.` when nothing outside the change depends on it.]

{{contracts}}

## 8. Revision Log

| Date | Change | Why |
|---|---|---|
| {{YYYY-MM-DD}} | Initial design | — |
