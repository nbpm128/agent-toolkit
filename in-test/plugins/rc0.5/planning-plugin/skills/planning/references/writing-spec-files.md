# Writing a spec file

> Read before the first spec file of a plan. A spec file says what one capability of the work's output does, seen from outside, in the OpenSpec 2.2.0 grammar. It is what the plan's tasks deliver and prove. The test: a builder who reads it alone knows what to build and how each requirement is shown to hold, and nothing about how it is built.

## One capability per file

A capability is one thing the output does for the people or programs that use it. Each gets its own file, `plan.py spec <plan-dir> <capability>`: `spec/<capability>/spec.md`, the capability a kebab-case path that may nest (`identity/user-auth`). Beside it the script writes `record.md`, which holds the file's status, approval hash and Revision Log; leave it alone. A spec file states what and why, never how: one intent per file, small enough that a task or a few deliver it.

## The grammar

- `## Purpose` — what the capability is for and why, at least 50 characters.
- `## ADDED Requirements` — every requirement of the file, each under `### Requirement: <name>`.
- A requirement is one sentence holding SHALL or MUST, at most 500 characters, then a line `**Priority**: P1`, `P2` or `P3`.
- Each requirement has at least one `#### Scenario: <name>`, its steps `- **WHEN**` (or `- **GIVEN**`) and `- **THEN**`.

`plan.py check` and `approve` name each rule of `openspec validate --strict` the file breaks, and `approve` refuses the file until none is left.

## Requirements that hold

- Testable, or left out: a requirement no scenario can show is a wish.
- A condition and its result, short: one behaviour per requirement; a long one is split.
- Scenarios for the errors and the edge cases where they can happen, not only for the path that works.
- Priority by what the first working result needs: P1 for it, P2 for what follows, P3 for what can wait. `next:` and `plan.py ready` offer the tasks of P1 requirements first. A P3 requirement no task carries is only a warning, and accept may defer it with a DEFERRED row, its reason and the user's words; a P1 or P2 one must be carried.

## Tasks and requirements

A task names the requirements it delivers in `satisfies:` as `<capability>#<requirement name>`, quoted when the name holds a space; `plan.py check` names a requirement no task carries (a P3 one as a warning) and a reference to no requirement. `plan.py handoff` gives the executor each named requirement whole, its scenarios included, and the task's check criteria prove them. On a route without spec, tasks name the `REQ-NNN` of research.md instead.

## Changes

A spec file holds `## ADDED Requirements` only: a requirement changes in place. An approved file that has to change goes through Change proposals in SKILL.md: reopen it, edit the requirement itself, approve it again. A `MODIFIED`, `REMOVED` or `RENAMED` section is a finding. While the file is reopened, every task waits.

## Only this plan

The script reads no spec outside the plan. A nested plan is a plan of its own, with its own spec; its parent neither reads nor merges it. Context from a spec elsewhere is asked for at research or while a spec file is discussed, and written into this plan's documents. The spec files stay in the plan when it ends; a copy elsewhere is made only when the user asks for it.

## Before the gate

Give the file alone to the `planning-spec-cold-reader` agent and sort everything it lists as in Sorting a reader's findings (`reader-findings.md`), disclose, and offer the gate; on the user's word `approve`, `plan.py approve <plan-dir> spec/<capability>`.
