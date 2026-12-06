# Client adapters

> **Verified rows.** Every per-client table has a `Verified` row. "2026-11-14, <source>" means that column was checked against that primary source on that date; "not verified" means it comes from earlier notes and must be checked against the client's current docs before you rely on it. Sources: Claude Code: https://code.claude.com/docs/en/plugins-reference; Copilot CLI: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference.

The agent-plugins-spec files at the plugin root (`plugin.json`, `mcp.json`,
`skills/`, and in 1.1.0 `hooks.json` and `assets/`) are **canonical**. A *client
adapter* is a thin, generated projection of that core into the native layout of a
client that does not read the core itself, emitted with
`scaffold_plugin.py --target <client>`. A client that reads the core natively
(Copilot CLI) needs no adapter.

## Contract

1. **Core is the source of truth.** Adapters are derived and never hand-edited.
   Re-run `--target` after changing the core so they cannot drift.
2. **Adapters are additive and ignorable.** They live in their own top-level
   directory (for example `.claude-plugin/`). The spec assigns no meaning to an
   unknown top-level directory, and other clients ignore it, so the package stays
   spec-valid.
   - **Precision:** the spec's own mechanism for client files is an *extension
     directory*, a top-level directory named for a reverse-domain namespace such
     as `com.example.client`. A client may use it, or `extensions` data in
     `plugin.json`, or both (spec §8). `.claude-plugin/` is not such a namespace:
     it is just an unknown directory to every other client. Copilot CLI does use
     the mechanism: `com.github.copilot/hooks/hooks.json` and
     `com.github.copilot/agents/`.
   - Each client finds its own files by its own rules. Claude Code scans root
     `commands/`, `agents/` and `hooks/hooks.json` by default.
3. **`skills/` is shared, not copied.** The spec's fixed discovery location is
   `skills/` (immediate children only, no recursion; there is **no** `skills`
   field in the portable `plugin.json`). Client manifests may declare extra skill
   paths in their own schema: Claude Code's `.claude-plugin/plugin.json` `skills`
   key adds to `skills/`, and Copilot's legacy manifest has a `skills` field.

## claude-code

Claude Code does not read the root `plugin.json` / `mcp.json`, so it needs this
adapter for anything beyond skills.

Emitted files:

| File | Derived from | Notes |
|---|---|---|
| `.claude-plugin/plugin.json` | `plugin.json` metadata + `mcp.json` | Carries `name` (required) + `version`/`description`/`author`/`homepage`/`repository`/`license`/`keywords`. Drops `$schema` (Claude Code ignores it at load time), `displayName` and `extensions`. Inlines `mcpServers` only when the core has MCP. |
| `.claude-plugin/marketplace.json` | `plugin.json` | Self-listing catalog: `name: "<plugin>-marketplace"`, `owner.name`, `plugins: [{ name, source: "./" }]`. Lets the repo act as its own marketplace for `claude plugin marketplace add`. |

Field / placeholder mapping:

| Spec core | Claude Code adapter |
|---|---|
| root `plugin.json` | `.claude-plugin/plugin.json` |
| root `mcp.json` (`mcpServers`) | inline `mcpServers` in `.claude-plugin/plugin.json` (Claude Code also reads a root `.mcp.json`, with a dot) |
| `skills/<name>/SKILL.md` | unchanged, auto-discovered at plugin root |
| `${PLUGIN_ROOT}` | `${CLAUDE_PLUGIN_ROOT}`, rewritten in `args` / `env` / `cwd` |
| `${PLUGIN_DATA}` | `${CLAUDE_PLUGIN_DATA}` (persists across updates), rewritten in `args` / `env` / `cwd` |
| stdio `cwd` | copied as is. Claude Code substitutes placeholders only in `command`, `args`, `env` and does not document `cwd`, so the scaffolder warns |
| `hooks.json` (1.1.0) | not projected. Claude Code's hooks use their own format in `hooks/hooks.json` (event → matcher groups → `{type: "command", command, args?}`), and the portable stdin/stdout contract differs |
| `assets/icon.png` (1.1.0) | not projected |

Install commands: see `references/install.md`.

## What differs per harness

An adapter is not always "another `plugin.json`." Harnesses differ along six axes,
and the projection has to answer each one:

| Axis | Claude Code | Codex | Cursor | Copilot CLI |
|---|---|---|---|---|
| Verified | 2026-11-14, Claude Code plugins reference | not verified | not verified | 2026-11-14, Copilot CLI plugin reference |
| Manifest shape / location | `.claude-plugin/plugin.json` (optional) + `marketplace.json` | none for skills; per-skill `agents/openai.yaml` | `.cursor-plugin/plugin.json` | the Agent Plugins root `plugin.json`, read natively (1.0.0 and 1.1.0); without that `$schema`, Copilot's legacy manifest |
| Skill discovery | `skills/` at root, auto | user/repo dirs (`.agents/skills/`, `~/.agents/skills`, …) | `skills` path in manifest; `/skill-name` | `skills/<name>/SKILL.md`, fixed |
| Skill trigger | auto + `/plugin:cmd` (this cell not verified) | implicit `description` match + `$name` | manual `/name` | client-defined |
| Hooks | `hooks/hooks.json` (default) or the manifest `hooks` key | none | Cursor hooks (stdio-JSON) in `.cursor-plugin/` | `com.github.copilot/hooks/hooks.json` (Agent Plugins format); `hooks.json` / `hooks/hooks.json` (legacy) |
| Commands | `commands/*.md` (default scan; `skills/` preferred for new plugins) | none | Cursor commands | agents: `com.github.copilot/agents/` (Agent Plugins format); `agents/*.agent.md` (legacy) |
| Bootstrap | `SessionStart` hook (see `bootstrap.md`) | implicit-invocation skill / `AGENTS.md` | rule / hook | not documented on the page read |

Two cross-cutting layers ride on top of every adapter and are documented separately:

- **Tool mapping:** the action → concrete-tool translation per harness. See
  `references/tool-mapping.md`. Without it a spec-valid plugin is still
  non-functional on a second harness.
- **Bootstrap:** the per-harness session-start injection that makes skills
  auto-trigger at all. See `references/bootstrap.md`.

Design rule: keep the portable core clean. Put everything client-specific
(client hooks, commands, bootstrap, store metadata, tool-mapping delivery) in that
client's adapter or extension directory, which other clients ignore. In 1.0.0 the
portable components are skills and MCP. The 1.1.0 draft adds portable hooks, but a
client reads them only if it implements 1.1.0 hooks. A harness that can't do
commands or hooks still runs on the shared skills alone.

## Adding a new client

1. Write a `build_<client>_adapter(root, manifest, mcp_config)` in
   `scaffold_plugin.py` and register it in `ADAPTER_BUILDERS`.
2. Add its row to the table below and an install section in `install.md`, each
   with a verification status.
3. Keep the projection mechanical (metadata copy + placeholder/location mapping).
   Anything requiring real content authoring belongs in the core, not the adapter.

| Client | Adapter dir / files | Manifest | Hooks/commands | Bootstrap | Status |
|---|---|---|---|---|---|
| Verified | — | — | — | — | claude-code and copilot: 2026-11-14 (sources above); codex and cursor: not verified |
| claude-code | `.claude-plugin/` (+ root `commands/`, `agents/`, `hooks/`) | `.claude-plugin/plugin.json` + `marketplace.json`; placeholders `${CLAUDE_PLUGIN_ROOT}`, `${CLAUDE_PLUGIN_DATA}` | root `commands/*.md`, `hooks/hooks.json` | `SessionStart` hook | implemented (code) |
| codex | per-skill `agents/openai.yaml`; skills placed in a discovery dir | no skill manifest; `openai.yaml` = `interface` + `policy` + `dependencies.tools[]` | none | implicit-invocation skill / `AGENTS.md` | specified (builder pending) |
| cursor | `.cursor-plugin/` | `.cursor-plugin/plugin.json` (own schema: `skills`, `hooks`, commands, rules) | Cursor hooks (stdio-JSON), commands | rule / hook | specified (builder pending) |
| copilot | none: reads the core natively; client files in `com.github.copilot/` | the Agent Plugins `plugin.json` | `com.github.copilot/hooks/hooks.json`, `com.github.copilot/agents/` | not documented on the page read | native, no adapter needed |

"specified (builder pending)" means the projection is documented here but
`scaffold_plugin.py` does not emit it yet; only `claude-code` has a code builder.
