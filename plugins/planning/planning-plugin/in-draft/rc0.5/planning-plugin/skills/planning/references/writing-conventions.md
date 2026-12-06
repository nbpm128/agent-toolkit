# Writing a conventions file

> Read before the first conventions file of a plan. A conventions file holds the agreed rules of one area of the work's output, so that every task follows them and none invents its own. The test: a builder who reads it alone can follow every rule without asking.

## Where conventions start

Rules the project already follows are written down, not reinvented. Look for them in this order:

1. **A project conventions file** an earlier plan promoted: look for it in the project, or ask the user whether there is one and where it is, and start from it.
2. **The existing output.** Give the `researcher` agent the job in its conventions mode: rules by concern — naming, structure, abstractions, commands, testing, texts — each with the number of places that follow it and its `file:line`, and a section Divergent patterns. Confirm what it found before you name it. Every divergent concern is a required interview question: one option per approach with its count, ★ on the approach found in more places. The chosen approach becomes a rule `always`, its Example taken from the project. The approach not chosen becomes a rule `never`: its Example is one place that still follows it, and its Why gives the number of such places, says they stay as they are, and names the debt. Bringing them in line is a task of its own, added with `plan.py add` only on the user's word.
3. **No output yet.** For each area, propose the language's or framework's standard as ★, named with its source (for Python names, PEP 8), and the alternatives that matter as the other options.

## One area per file

An area is one kind of rule the work's output must follow: its structure, its naming, its shared patterns, its public interfaces, its formats, its `commands` (every command the work runs — build, test, lint, run — in full, with its flags) and its `testing` (the framework, where tests live, which level covers what) — whichever the work needs. Each gets its own file, `plan.py conventions <plan-dir> <area>`. A file describes its own area and leaves the others to their files.

## The sections

- **Scope** — what part of the output the rules govern, and what they leave to other files.
- **Rules** — one row per rule, `# | Rule | Tier | Example | Why`. The Tier says what the rule asks: `always` — followed every time, with no question; `ask-first` — the builder stops before the action and the user decides; `never` — not done, whatever a task says. The Example is the rule followed, taken from the project with its `file:line` when the project has one. A rule a builder cannot follow without asking is not finished; a rule with no example seldom is. `plan.py check` and `approve` report a rule whose tier is none of the three, or whose example is empty.
- **Left to the builder** — the choices of this area a builder makes alone, with no question and no change proposal; `None.` when every choice is set by a rule. A rule never contradicts an entry here.
- **Artifacts** — the files beside it in `conventions/<area>/` (schemas, samples, diagrams) and what each shows; `None.` when there are none.

## Before the gate

Give the file alone to the `planning-spec-cold-reader` agent and sort everything it lists as in Sorting a reader's findings (`reader-findings.md`). Then name the file's path and ask the user to read the file itself — its rules, and how each divergent concern was settled — and offer the gate once they have; on their word `approve`, `plan.py approve <plan-dir> conventions/<area>`. Tasks name the files they follow in their `conventions:` field, as `conventions: [conventions/<area>.md]` (`approve` and `reopen` take `conventions/<area>`, without `.md`), and the handoff gives the executor their text.

## Changes

A case no approved file covers, or a task that contradicts one, is a change proposal — from an executor, the cold reader, a reviewer, or the agent writing a task. It goes through the conventions files, never around them: reopen the file with the reason (what to add, why, which task needs it), or, for a new area, create it with `plan.py conventions <plan-dir> <area>`; the user accepts — change the file and approve it — or rejects — approve it unchanged. Once plan.md exists — on a route without plan, once the first task folder does — only the tasks that name the file wait meanwhile; before that, the whole plan waits at the conventions gate. Finished tasks that name it stay done; for each, approving a change proposes a task that brings it in line, added only on the user's word.

## At the end of the plan

When the last task is done, offer to promote the conventions files: merge them into one project conventions file at a path the user picks, rule by rule, each with its example and reason. Do it only on the user's word. A later plan's conventions start from that file.
