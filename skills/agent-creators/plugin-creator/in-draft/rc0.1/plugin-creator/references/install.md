# Installing a plugin (per client)

> **Status lines.** Each client section opens with `> Status:`. "verified <date> against <URL>" means the statements in that section were checked against that primary source on that date. "not verified" means they come from earlier notes and need checking against the client's current docs before you rely on them. Client behaviour drifts, so re-check whenever a status is old.

An Agent Plugins package is a directory. There is no archive and no build step:
you install from a git repo or a local directory. This file covers how a *user*
installs the plugin the skill produced. It is **not** about publishing to a
public/community marketplace (that is out of scope for this skill).

The spec core (`plugin.json`, `mcp.json`, `skills/`) is vendor-neutral. Some
clients read it as is (Copilot CLI); others read only their own adapter
directory, generated with `scaffold_plugin.py --target <client>` (see
`references/adapters.md`).

## Claude Code

> Status: verified 2026-11-14 against https://code.claude.com/docs/en/plugins-reference, https://code.claude.com/docs/en/plugins/loading, https://code.claude.com/docs/en/plugins/cli-reference and `claude --help` (2.1.257)

Claude Code does **not** read the Agent Plugins root `plugin.json` or `mcp.json`.
Its manifest is `.claude-plugin/plugin.json`, which is optional. MCP servers come
from `.mcp.json` (with a dot) at the plugin root or from the manifest's
`mcpServers`. It auto-discovers `skills/<name>/SKILL.md` at the plugin root. So a
pure Agent Plugins package loads its skills but **not** its MCP servers. Generate
the adapter, which inlines the servers into `.claude-plugin/plugin.json`:

```bash
python3 scripts/scaffold_plugin.py my-plugin --target claude-code ...
```

### Use case 1 — from a git repo on another machine

Push the plugin repo. The generated `.claude-plugin/marketplace.json` self-lists
the plugin with `"source": "./"`, so the repo is its own marketplace:

```bash
claude plugin marketplace add you/my-plugin        # or a .git URL
claude plugin install my-plugin@my-plugin-marketplace
```

`--plugin-url` fetches a **`.zip`** of a plugin for one session only. It does not
take a git URL:

```bash
claude --plugin-url https://example.com/my-plugin.zip
```

### Use case 2 — created in a project, installed locally without git

```bash
# for the current session, from a local directory (or a .zip of one):
claude --plugin-dir ./my-plugin
```

A plugin placed under `~/.claude/skills/<name>/` auto-loads next session as
`<name>@skills-dir`. `claude plugin init <name>` scaffolds one there.

Notes:
- `--plugin-url` and `--plugin-dir` are session-scoped. A marketplace install is
  persistent and version-managed.
- Placeholders: the adapter rewrites the spec's `${PLUGIN_ROOT}` to
  `${CLAUDE_PLUGIN_ROOT}` (the installed version's path; it changes on update)
  and `${PLUGIN_DATA}` to `${CLAUDE_PLUGIN_DATA}` (`~/.claude/plugins/data/<id>/`;
  kept across updates and deleted on the last uninstall unless `--keep-data`).
  Claude Code substitutes them in MCP stdio `command`, `args` and `env`. `cwd` is
  not in that list, and the scaffolder warns when a server sets it.
- Not verified here: whether a `~/.claude/skills/<name>/` plugin needs
  `.claude-plugin/plugin.json`, the `/reload-plugins` command, and how commands
  are namespaced.

## GitHub Copilot CLI

> Status: verified 2026-11-14 against https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference

Copilot CLI reads an Agent Plugins package **natively**, so no adapter is needed.
It treats a root `plugin.json` whose `$schema` is the Agent Plugins 1.0.0 or 1.1.0
id as the manifest, reads skills from `skills/` and MCP servers from the root
`mcp.json`, and sets `PLUGIN_ROOT` / `PLUGIN_DATA` for stdio servers.
Copilot-specific hooks and agents go in its extension directory,
`com.github.copilot/hooks/hooks.json` and `com.github.copilot/agents/`. A manifest
without that `$schema` is read in Copilot's own legacy format instead.

```bash
copilot plugin install ./my-plugin                 # local path
copilot plugin install OWNER/REPO                  # or OWNER/REPO:PATH/TO/PLUGIN, or any git URL
copilot plugin marketplace add OWNER/REPO          # or owner/repo#ref, a URL, a local path
copilot plugin install PLUGIN-NAME@MARKETPLACE-NAME
```

Manage with `copilot plugin list | update | uninstall | enable | disable`. Installs
are cached, so reinstall after editing a local plugin.

## Other clients

The same repo can carry additional adapter directories. Each client reads its own
native layout, so several adapters coexist beside the shared spec core. A
`--target <client>` builder exists only for `claude-code`; other adapters are
written by hand per `references/adapters.md`.

### Codex (OpenAI)

> Status: not verified

Codex has no marketplace-install for a bundled plugin; it **discovers skills** from
fixed dirs, repo-level first. Ship skills so they land in one of
`$CWD/.agents/skills/`, `$REPO_ROOT/.agents/skills/` or `~/.agents/skills/`. Each
skill is a `SKILL.md` (+ optional `agents/openai.yaml`). Enable or disable in
`~/.codex/config.toml`:

```toml
[[skills.config]]
path = "/path/to/skill/SKILL.md"
enabled = true
```

Restart Codex after editing config. Skills auto-trigger on `description` match or
explicit `$skill-name`.

### Cursor

> Status: not verified

```bash
# local development: place the plugin under Cursor's local plugins dir
~/.cursor/plugins/local/<plugin>/         # then reload Cursor
```

Cursor also installs Agent Plugins and Cursor Plugins from a marketplace (Customize
sidebar) or from a Git-repo team marketplace. A portable Agent Plugin (root
`plugin.json` + `skills/`) is said to load directly; Cursor-specific components
need `.cursor-plugin/plugin.json`.

See `references/adapters.md` for the projection each target needs and
`references/bootstrap.md` for the per-harness bootstrap.
