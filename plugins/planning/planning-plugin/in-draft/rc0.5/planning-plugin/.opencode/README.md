# opencode

opencode does not read Agent Plugins packages. `install_planning_plugin.py` installs this one as a
copy, split into the parts opencode has:

| Package | Installed as | Notes |
|---|---|---|
| the whole package (without `.opencode/`) | `<config>/vendor/planning-plugin/` | its `skills/` folder is added to `"skills"` in `<config>/opencode.json` |
| `agents/*.agent.md` | `<config>/agents/<id>.md` | `mode: subagent`; the agent's `tools` become opencode `permission` (see below) |
| `hooks.json` (`SessionStart`) | `<config>/plugins/planning-plugin/index.js` | an opencode v2 plugin: once per session it runs `python <vendor>/hooks/session_status.py --format portable` in the session's folder and adds its `additional_context` to the system prompt |

`<config>` is `~/.config/opencode` (on Windows `%USERPROFILE%\.config\opencode`), or the folder
given with `--config-dir`. Nothing installed points back at this folder: after you change the
plugin, reinstall.

## Requirements

- opencode v2 (the plugin file uses its `session.hook("context", …)` API).
- Python 3, callable as `python`, as for the plugin itself (see the plugin's README).

## Install

From the plugin folder (the one that holds `plugin.json`):

```bash
python .opencode/install_planning_plugin.py --dry-run   # prints what would change, changes nothing
python .opencode/install_planning_plugin.py
```

Then restart opencode — the desktop app or its background service — so it loads the agents, the
skills and the plugin. Another package folder can be given as the first argument; another config
folder with `--config-dir DIR`.

## Reinstall

Run the same command again:

```bash
python .opencode/install_planning_plugin.py
```

It removes everything the earlier run installed — the files listed in
`<config>/vendor/planning-plugin/.opencode-install.json`, the plugin folder and the vendor copy —
and installs the package as it is now. It refuses, and changes nothing, when a file it would write
exists but was not installed by it (an agent of the same name, a `vendor/` or `plugins/` folder of
the same name). `opencode.json` is saved to `opencode.json.bak` before every write. Restart
opencode afterwards.

Reinstall after every change to the plugin, and after `git pull`: the installed copy does not
follow this folder, and `version` in `plugin.json` is not compared.

## Uninstall

```bash
python .opencode/install_planning_plugin.py --uninstall
```

It removes what the manifest lists, the vendor copy and the plugin folder, and takes the skills
entry out of `opencode.json`.

## Check

1. `<config>/vendor/planning-plugin/.opencode-install.json` exists and names the twelve agents.
2. In a new opencode session, the agent lists the skills `planning-research`, `planning` and
   `planning-council`, and the subagents from the plugin's README.
3. In a project with an unfinished plan under `plans/`, ask the agent to quote the lines of its
   context that start with `planning-plugin:` or `Plan:`; in a folder without `plans/` there are
   none.

## How tools become permissions

An agent without `tools` gets every tool, as in Claude Code. An agent with `tools` gets
`edit: deny` unless its list names `Write`, `Edit`, `MultiEdit` or `NotebookEdit`; `bash: deny`
unless it names `Bash` or `PowerShell`; and `webfetch`, `websearch` and `task` allowed only when it
names `WebFetch`, `WebSearch` or `Agent`. So the executor, whose list has every tool but `Agent`,
can edit and reach the web but gets `task: deny`: it hands no work to a subagent. `LSP` and
`TodoWrite` have no opencode permission and are left to its defaults. A tool name outside these
sets stops the install, so a new tool in an agent is added to the script first.

## Known limits

- The model of each role in a plan's policy (`plan.review.model` and the others) is not applied:
  opencode gives a subagent the model of its own config. The skill then keeps the client's default,
  as for `inherit`.
- The script writes `opencode.json` only. If your settings live in `opencode.jsonc`, check that
  opencode still sees the `skills` entry (not verified).
- Only one `SessionStart` hook is supported; a second one stops the install.
