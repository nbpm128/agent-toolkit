# Bootstrap (per-harness injection)

> **Verified row.** The table below has a `Verified` row. "2026-11-14, <source>" means that harness's cell was checked against that primary source on that date; "not verified" means it comes from earlier notes and must be checked against the harness's current docs before you build on it.

A plugin's skills are inert until the harness is told, at the start of a session,
that the skills exist and that the model must check for a relevant skill before
acting. That injection is the **bootstrap**, and it is the whole integration.
Without it the skill files sit on disk, discovered but never invoked. (Reference:
Superpowers, `docs/porting-to-a-new-harness.md`: "The bootstrap is the entire
integration.")

Skills and MCP are portable; a bootstrap usually is not. Each harness needs its
own, delivered through that harness's own install mechanism. The exception is the
Agent Plugins 1.1.0 working draft: its portable `SessionStart` hook returns
`additional_context`, which a client that implements 1.1.0 hooks adds to the
first model request (spec 1.1.0 §7.3.4). One `hooks.json` can then bootstrap
every such client.

## What the bootstrap does

1. Injects an entry skill (for example `skills/using-<plugin>/SKILL.md`) into the
   model's context at session start.
2. Appends the harness's tool-mapping (`references/<harness>-tools.md`, see
   `tool-mapping.md`) so the model reads only its own vocabulary.
3. Teaches the model to look for a relevant skill before acting.

## Per-harness mechanism

| Harness | Bootstrap mechanism |
|---|---|
| Verified | Claude Code: 2026-11-14, https://code.claude.com/docs/en/hooks and https://code.claude.com/docs/en/plugins-reference. Copilot CLI: 2026-11-14, https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference. Agent Plugins 1.1.0: `references/spec/1.1.0.md`. Gemini CLI, Kimi, Codex, Cursor: not verified |
| Agent Plugins 1.1.0 (draft) | root `hooks.json` with a `SessionStart` handler that writes `{"additional_context": "..."}` to stdout (§7.3.4); only clients implementing 1.1.0 hooks run it |
| Claude Code | a `SessionStart` command hook in the plugin's `hooks/hooks.json` (or the manifest `hooks` key): event → matcher groups → `{ "type": "command", "command": ... }`. The hook adds context either as plain stdout or as JSON `{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "..."}}`. Stdout that looks like JSON but does not parse is a failure, not context |
| Copilot CLI | Copilot-specific hooks go in `com.github.copilot/hooks/hooks.json` (Agent Plugins format) or `hooks.json` / `hooks/hooks.json` (legacy). The page read does not document hook events or a context-injection field, so a Copilot bootstrap is not confirmed |
| Gemini CLI | `gemini-extension.json` `contextFileName` → a `GEMINI.md` shipped **inside the extension** (may `@./`-import skill files) |
| Kimi | client `plugin.json` `sessionStart.skill` + a `skillInstructions` string carrying the tool mapping inline |
| Codex | a skill with `policy.allow_implicit_invocation: true` (in its `agents/openai.yaml`) plus a broad `description`; and/or a repo `AGENTS.md` |
| Cursor | an always-applied Cursor rule, or a hook, under `.cursor-plugin/` |

This skill's scaffolder emits no bootstrap today. With `--spec 1.1.0` it can write
the portable `SessionStart` hook (`--hook SessionStart ./hooks/<file>`), but the
handler file is yours to write. The rest are documented here as the projection
each target needs.

## Two invariants (from the reference port guide)

1. **Ship the bootstrap through the harness's own install mechanism.** Never reach
   into the user's global or personal config (`~/.gemini/…`, `settings.json`,
   `trustedFolders.json`, `.bashrc`) to inject anything. The harness owns what it
   loads; your install artifact is the only thing you write. Gemini's context file
   is fine only because it ships *inside* the installed extension and is declared by
   the manifest's `contextFileName`, not as a file you edited in the user's home.
2. **The bootstrap carries the mapping; skills stay action-only.** Porting adds a
   mapping file + a bootstrap injector. It never edits `skills/*/SKILL.md` to swap
   tool names in.

If a harness's install mechanism genuinely cannot carry a bootstrap, that is a
portability *limitation to surface*, never a license to hand-edit the user's files.

## Relationship to hooks (spec note)

The bootstrap on most harnesses is a **hook**. Hooks are not a component in Agent
Plugins 1.0.0, so there a bootstrap always lives in a client adapter or extension
directory (Claude `hooks/hooks.json`, Cursor `.cursor-plugin/`,
`com.github.copilot/hooks/`, …), never in the portable core. The 1.1.0 working draft
adds portable hooks (`hooks.json`, `SessionStart` with `additional_context`), which
only clients implementing 1.1.0 hooks run. A client that can't bootstrap still loads
the skills, just without auto-triggering. See `adapters.md`.
