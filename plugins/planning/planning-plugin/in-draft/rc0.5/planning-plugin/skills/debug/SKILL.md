---
name: debug
description: Finds the cause of an error, a failing test or unexpected behaviour and reports it with the evidence, changing nothing. Use when asked why something fails or behaves oddly ("find the cause", "почему падает", "debug this"). Not for making the fix — it ends with fix options for the caller.
---

# Debug

Find the cause, with evidence, before anyone changes anything.

## Rules

- The repository is not changed. Probes go only into the scratch folder the caller gave; with none given, ask the user where, or whether one may be made.
- Each probe is removed at the end and listed in the report.
- Every claim rests on a command and its literal output; without one it is a hypothesis.
- One hypothesis per probe, so that the output says which one held.
- No fix is made, only proposed.

## Steps

1. Read the error whole: the message, the trace, the file and line it names.
2. Reproduce it by a command, and run that command twice: a symptom that comes and goes is noted as such.
3. Look at what changed lately: files, dependencies, configuration, environment.
4. Lay out the chain from the input to the symptom, each link with its `file:line`.
5. Probe the boundary in the middle of the chain — the input or output of a component, its configuration, the environment. Set aside the half whose state is right, and probe the middle of the rest, until one link is left.
6. State a hypothesis about that link with the output it predicts, and run one probe for it.
7. The cause is the earliest link whose state is wrong, not the place where the program failed: a probe before it shows right state, a probe after it wrong state.

## Stops

| When | Outcome |
|---|---|
| two different reproduction attempts fail | `needs-input`, with the questions that would let it reproduce |
| three hypotheses are ruled out | `needs-input`, with what is known so far |
| the next step is beyond the permissions: a write outside scratch, the network, a credential, a go-ahead step (one only the user may allow) | `blocked`, with the exact command |
| the cause is shown by probes | `found` |

## Report

The outcome first — `found`, `needs-input` or `blocked` — then:

- **Symptom** — the command and its output tail.
- **Cause** — the link with its `file:line` and the two probes that bound it, or "not found".
- **Ruled out** — each hypothesis set aside, in one line.
- **Fix options** — each with what it changes and its risk; the caller chooses.
- **Open** — what is still unknown, and the questions for the user.

Then the hypothesis log:

| # | Hypothesis | Command | Output tail | Verdict |
|---|---|---|---|---|

Each verdict is `confirmed` or `ruled out`. Last, the probes made and removed, one per line.
