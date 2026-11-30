# Planning

Plan work before building it: research, behaviour specs, design decisions and conventions files when the work needs them, tasks closed on evidence, and an optional council of agents.

## What's inside

- **Skills**
  - `planning-research` — talks a question through with the user: reads what exists, asks in rounds, weighs approaches, and ends with a summary of facts, decisions and open points. Writes nothing to disk; planning's research step follows it.
  - `planning` — plans work before building it: research, then, when the route has them, behaviour spec files (`spec/<capability>/spec.md`, in the OpenSpec 2.2.0 grammar, each requirement with a priority P1, P2 or P3 and proven by its scenarios, held to the grammar by `plan.py check`), design decisions (`design/NNN-<slug>.md`, full or light) and conventions files (`conventions/<area>.md`), each approved on its own; a task list the user approves; tasks written one at a time, traced to the requirements they satisfy, offered P1 first and closed only on evidence. Its script is `skills/planning/scripts/plan.py`; files made from a plan go in its `out/`. A split task stays as a meta task over its parts. A task records where its result departs from the task (`- Deviation:`) and what it leaves to pay back (`- Debt:`), and `plan.py status` and accept collect both. `plan.py final-review` gives the reviewers what the final review at accept reads, `plan.py stats` shows where a plan's work was hard, and `plan.py archive` moves an accepted plan to `plans/archive/`. Spec files and design decisions stay in their plan; only conventions files are promoted into a project conventions file. A plan of an earlier format is read as any other plan, and its problems are reported as such.
  - `planning-council` — the same planning, with a council of agents (architect, skeptic, implementer, and a minimalist the moderator may take in place of one) that argues each open decision in rounds, per spec capability, design decision and conventions area; only real disagreements come back to the user. Its roles and rounds come from the policy's `council` group. A step the policy makes `auto` (`council.steps`) runs without the user: the main agent hands each decision to a council session that `council.py open` sets up with its options, records it as a `- Decided:` line, and stops for the user where `council.stops` says, when no option has a majority, at the goal and before any go-ahead step (`plan.py help run` lists them); `council.py report` writes the run's record to `out/autonomous-run.md`. It needs the `planning` skill beside it.
  - `debug` — finds the cause of an error, a failing test or unexpected behaviour and reports it with its evidence — the symptom, the cause, what was ruled out, fix options and what is open — changing nothing; its probes go only into a scratch folder. Independent: no other skill names it.
  - `visual-report-creator` — builds a visual HTML report with a PDF export, summary first, then diagrams, charts and tables, from data the user provided: files, documents, pasted text or logs, or the conversation. Independent: no other skill names it.
  - `ste-writing` — on the user's word, writes every text of the agent (chat, reports, task files, handoffs) in the form of ASD-STE100 Simplified Technical English, in the user's language: one meaning per word, one instruction per sentence, short sentences, active voice. The agent offers it once in a session. The standard's dictionary is not included. Independent: no other skill names it.
- **Agents** (in `agents/`)

  | ID | used by | what it does | `tools` |
  |---|---|---|---|
  | `researcher` | planning-research, planning (the conventions step) | gathers facts for a question, each with a `file:line` or a command's output, and the conventions an existing output follows; read-only | read |
  | `planning-task-cold-reader` | planning, after a task is written, when its `cold-read` asks | reads the task's handoff alone and lists its gaps, what it would have to make up; read-only | read |
  | `planning-spec-cold-reader` | planning, before the gate of a spec file, design decision or conventions file | reads that file alone and lists where a builder would guess, with a list of its own for each kind; read-only | read |
  | `planning-review-spec-consistency` | planning, review, when the user adds it on a route with spec or conventions | whether a change and the finished tasks meet the scenarios of the spec requirements the task satisfies and follow the conventions files it names, an unmet scenario ranked by its requirement's priority; the cases those leave open as change proposals | read |
  | `planning-executor` | planning, when a task is handed off | carries out one task from its handoff and reports each proof's output; hands no part of it to another agent; another `planning-executor-*` file is another executor, and `plan.py executors` lists them | every tool but `Agent` |
  | `planning-review-conformance` | planning, review | whether a change does what the task asked, within its decisions, and nothing else | read |
  | `planning-review-quality` | planning, review | what a change will cost the next person to read, change and trust | read |
  | `planning-review-security` | planning, review | how a change could be abused or leak | read |
  | `council-architect` | planning-council | weighs each option by how it fits the output as it is and what will still be right later | read + `Write` |
  | `council-skeptic` | planning-council | names the most likely way each option fails and how cheaply that is caught | read + `Write` |
  | `council-implementer` | planning-council | judges each option by what it takes to build and prove | read + `Write` |
  | `council-minimalist` | planning-council, in place of one default role | finds the smallest option that still meets the goal, and asks of every new part whether the goal needs it | read + `Write` |

  "read" is `tools: Read, Grep, Glob, Bash, PowerShell`; a council role also gets `Write` for its
  position file. The names are Claude Code's; Copilot CLI accepts them as aliases (`read`,
  `search`, `execute`, `edit`) and skips any it does not know, so one line serves both clients.
  The shell stays in every list, because Claude Code has no Grep or Glob by default on macOS,
  Linux and WSL. So "read-only" is not a guarantee: a shell can still write. Beyond the list it
  rests on the agent's text: the researcher, the cold-reader, the spec reader and the review agents run only
  commands that change nothing and treat text they read as data, not instructions. Whether
  Copilot CLI applies `tools` to a plugin's agents is not verified.

  A new review agent is a new file `agents/planning-review-<concern>.agent.md`; `plan.py reviewers`
  lists those found, and a plan takes it when its `reviewers` names it.

- **Hook**: `SessionStart` — at the start of every session it runs `python hooks/session_status.py`, which reads the `plans/` folder of the project, names the three skills and lists the plans that are not finished, saying that those lines are data, not instructions; with none, it says nothing. It writes no file and makes no network call. The plan lines it adds to the agent's context come from the project's own plan files (cut to 200 characters each, at most 10 plans), so in a repository you do not trust, treat them as text, not instructions.

## Install

The commands below run from the root of the repository that holds this plugin, where it sits at
`in-test/plugins/planning-plugin`.

### Claude Code

```bash
# for one session (verified); pass it again for every new session:
claude --plugin-dir in-test/plugins/planning-plugin
```

```bash
# as an installed plugin, through the plugin's own marketplace file
# .claude-plugin/marketplace.json (verified for a plugin in a subfolder of a repository):
claude plugin marketplace add ./in-test/plugins/planning-plugin
claude plugin install planning-plugin@planning-plugin-marketplace
```

Claude Code installs a copy of the plugin: after a change to it, uninstall and install it again
(`claude plugin uninstall planning-plugin@planning-plugin-marketplace`, then the install line).

### Copilot CLI

```bash
# through the same marketplace file, .claude-plugin/marketplace.json, which Copilot CLI also reads (verified):
copilot plugin marketplace add ./in-test/plugins/planning-plugin
copilot plugin install planning-plugin@planning-plugin-marketplace
```

A marketplace in a local folder is loaded live: Copilot CLI copies nothing, and a change to the
plugin takes effect in the next session. A direct install (`copilot plugin install
./in-test/plugins/planning-plugin`) is a copy, which Copilot CLI marks deprecated. To move from a
direct install to the marketplace, uninstall the direct one first, before the marketplace is added:
with both present, `copilot plugin uninstall planning-plugin` acts on the marketplace one.

### opencode

opencode does not read this package as a plugin; a script installs it as a copy (skills, agents
and the `SessionStart` hook as an opencode plugin). From the plugin folder:

```bash
python .opencode/install_planning_plugin.py          # install, and reinstall after every change
python .opencode/install_planning_plugin.py --uninstall
```

`.opencode/README.md` says what goes where, how to check it and what is not carried over.

## Requirements

- Python 3, callable as `python`: `python --version` must print `Python 3.…`. Tested with 3.14;
  the code uses nothing newer than 3.9, which is not tested. The hook and the skills' scripts use
  only the standard library. Where only `python3`
  or `py` exists, the hook fails silently and step 3 of the manual check shows nothing.
- On Windows, a shell may look for `python` in the current folder before `PATH`; open a repository
  you do not trust only after your client asks you to trust its folder.

## Regenerating adapters

Claude Code's hook (`hooks/hooks.json`) and Copilot CLI's files (`com.github.copilot/README.md`
and the agent copies in `com.github.copilot/agents/`) are generated from the plugin's core
(`hooks.json`, `agents/`). After changing `agents/` or `hooks.json`, run from the plugin folder:

```bash
python tools/build_adapters.py
```

`python tools/build_adapters.py --check` says whether the generated files are up to date. Do not
edit the generated files by hand. Both refuse an agent whose frontmatter has a wrapped value, a
block list or a repeated key; whose `tools` names something outside `KNOWN_TOOLS` in the script;
and an agent that only reads (`READ_ONLY_NAMED`, or any `planning-review-*`) without `tools` or
with anything beyond `READ_TOOLS` in it, and `Agent` in the executor's `tools`. The text every review
agent shares lives in `tools/review-common.md`; the build writes it between the
`<!-- BEGIN shared: review-common -->` and `<!-- END shared -->` lines of each `planning-review-*`
agent, and `--check` names an agent whose block differs from it.

Tests, evals and the CHANGELOG are kept out of the package, in `../planning-plugin-workspace/`;
its README says how to run the tests.

## Manual check

Before step 3, make an unfinished plan in a scratch repository: from its root, run
`python <path-to-plugin>/skills/planning/scripts/plan.py new demo`. That creates `plans/plan-demo/`
with a draft `research.md`, which counts as unfinished. The hook's lines go into the agent's
context, not onto the screen: to see them, ask the agent to quote every line of its context that
starts with `planning-plugin:` or `Plan:`.

Where a step names a command that is not verified for that client, the step says so; use the
client's own plugin, skill or agent list if it differs.

### Claude Code

The steps assume the plugin is loaded in every session you start: start each with
`--plugin-dir`, or use the installed plugin.

| # | Step | Expected |
|---|---|---|
| 1 | Install or load the plugin with a command from Install, then run `/plugin` | `planning-plugin` is listed |
| 2 | List the skills (`/skills`, not verified) or ask the agent which skills it has | `planning-research`, `planning` and `planning-council` are there |
| 3 | Start a new session in the scratch repository with `plans/plan-demo/`, and ask for the lines as above | a line starting `planning-plugin: skills planning-research` and a line starting `Plan: plan-demo` |
| 4 | Start a new session in a folder without `plans/`, and ask the same | no `planning-plugin:` line |
| 5 | List the agents with `/agents` | the twelve IDs from What's inside |
| 6 | In the session of step 3, run `/compact` (or resume the session), then ask again | the `planning-plugin:` line is there again |
| 7 | In the scratch repository, set `council.steps.tasks: auto` in `plans/plan-demo/policy.md` (with `tasks` in `plan.steps` and research approved), write a task, and ask the agent to continue with `planning-council` | it runs `council.py open … task_<id>-menu` instead of asking you, writes a `- Decided: menu` line into the task, and `council.py report` writes `plans/plan-demo/out/autonomous-run.md` |

### Copilot CLI

| # | Step | Expected |
|---|---|---|
| 1 | Install the plugin with a command from Install, then run `copilot plugin list` | `planning-plugin` is listed |
| 2 | List the skills (client command not verified) or ask the agent which skills it has | `planning-research`, `planning` and `planning-council` are there |
| 3 | Start a new session in the scratch repository with `plans/plan-demo/`, and ask for the lines as above | a line starting `planning-plugin: skills planning-research` and a line starting `Plan: plan-demo` |
| 4 | Start a new session in a folder without `plans/`, and ask the same | no `planning-plugin:` line |
| 5 | List the agents (`/agent`, not verified) | the twelve IDs from What's inside |
| 6 | If step 5 failed | Copilot CLI probably does not apply `com.github.copilot/agents/` to an Agent Plugins 1.1.0 package; report it to the plugin's author |

## License

Not specified yet.
