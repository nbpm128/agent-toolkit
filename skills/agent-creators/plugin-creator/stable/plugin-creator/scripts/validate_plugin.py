#!/usr/bin/env python3
"""
Validate an Agent Plugins package against Agent Plugins Specification 1.0.0
or the 1.1.0 working draft (https://github.com/agentplugins/agent-plugins-spec)
and, for bundled skills, the Agent Skills specification
(https://agentskills.io/specification).

The version is the one plugin.json's `$schema` names, as a conformant client
selects it (§5.1). mcp.json and hooks.json must name the same version.

Usage:
    python3 validate_plugin.py <path-to-plugin-root>

Exit code 0 = only WARNINGS (or nothing): a conformant client drops nothing.
Exit code 1 = at least one REJECTED (whole plugin), DISABLED (a component
              type) or SKIPPED (one skill, server, hook event or handler) finding.
Exit code 2 = usage error, or PyYAML is not installed.

This script intentionally re-implements the spec's normative rules directly
(rather than only running the JSON Schema) because several requirements
--- a skill's name matching its directory, path containment, the closed
mcp.json server variants, the reserved PLUGIN_ROOT/PLUGIN_DATA env keys ---
are not expressible in JSON Schema alone. The official schemas are in
references/schemas/<version>/.

Not examined: runtime hook behaviour (event inputs, handler outputs, decision
combining, §7.3.3-§7.3.8), whether a bare `command` resolves on the PATH, and
image contents beyond the PNG signature of assets/icon.png.
"""
import json
import os
import re
import sys

PLUGIN_NAME_RE = re.compile(r"^(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")
SKILL_NAME_RE = re.compile(r"^(?!.*--)[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
CWD_RE = re.compile(r"^(?:\./|\$\{PLUGIN_ROOT\}(?:/|$)|\$\{PLUGIN_DATA\}(?:/|$))")
ICON_CANDIDATE_RE = re.compile(r"^icon\.[a-z0-9]+$")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

AUTHOR_ALLOWED_FIELDS = {"name", "email", "url"}
MCP_JSON_ALLOWED_FIELDS = {"$schema", "mcpServers"}
HOOKS_JSON_ALLOWED_FIELDS = {"$schema", "hooks"}
HOOK_HANDLER_FIELDS = {"command", "args", "extensions"}
HOOK_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop")

_BASE_MANIFEST = {
    "$schema", "name", "version", "description", "author", "homepage",
    "repository", "license", "keywords", "extensions",
}


def _ids(v):
    base = f"https://agent-plugins.org/schemas/{v}"
    return f"{base}/plugin.schema.json", f"{base}/mcp.schema.json", f"{base}/hooks.schema.json"


# One row per supported Agent Plugins version. Every version-dependent rule reads
# from here; a version missing a key is a programming error and fails loudly.
VERSIONS = {
    "1.0.0": {
        "plugin_id": _ids("1.0.0")[0],
        "mcp_id": _ids("1.0.0")[1],
        "hooks_id": None,
        "manifest_fields": _BASE_MANIFEST,
        "stdio_fields": {"type", "command", "args", "env", "cwd"},
        "http_fields": {"type", "url", "headers"},
        "extensions_non_object": "warn",   # §8.1 of 1.0.0: report and ignore
        "hooks": False,
        "assets": False,
    },
    "1.1.0": {
        "plugin_id": _ids("1.1.0")[0],
        "mcp_id": _ids("1.1.0")[1],
        "hooks_id": _ids("1.1.0")[2],
        "manifest_fields": _BASE_MANIFEST | {"displayName"},
        "stdio_fields": {"type", "command", "args", "env", "cwd", "extensions"},
        "http_fields": {"type", "url", "headers", "extensions"},
        "extensions_non_object": "reject",  # §5.2 of 1.1.0: only unknown fields are non-fatal
        "hooks": True,
        "assets": True,
    },
}
DEFAULT_VERSION = "1.0.0"


def version_for(schema_id, kind):
    """The version whose `<kind>_id` equals schema_id, or None."""
    for v, rules in VERSIONS.items():
        if rules[f"{kind}_id"] is not None and rules[f"{kind}_id"] == schema_id:
            return v
    return None


class Report:
    """Findings at the four failure levels of Agent Plugins (§5.2, §6.2, §7, §11.3)."""

    SECTIONS = (
        ("rejected", "REJECTED", "plugin.json violates the schema -- a conformant client loads nothing", "[REJECT]"),
        ("disabled", "DISABLED", "one component type is invalid -- it is dropped, the rest still loads", "[DISABLE]"),
        ("skipped", "SKIPPED", "one skill, MCP server, hook event or handler is invalid -- it is dropped, the rest still loads", "[SKIP]"),
        ("warnings", "WARNINGS", "reported and ignored, nothing is dropped", "[WARN]"),
    )

    def __init__(self):
        self.rejected = []
        self.disabled = []
        self.skipped = []
        self.warnings = []

    def reject(self, msg):
        self.rejected.append(msg)

    def disable(self, msg):
        self.disabled.append(msg)

    def skip(self, msg):
        self.skipped.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)

    def ok(self):
        """True when a conformant client would drop nothing."""
        return not (self.rejected or self.disabled or self.skipped)

    def print_report(self, root, version):
        print(f"Validating plugin at: {root}")
        print(f"Agent Plugins version: {version or 'unknown (plugin.json $schema not recognized)'}\n")
        for attr, title, meaning, tag in self.SECTIONS:
            items = getattr(self, attr)
            if items:
                print(f"{title} ({len(items)}) -- {meaning}:")
                for msg in items:
                    print(f"  {tag} {msg}")
                print()
        if self.rejected:
            print("Fix every REJECTED finding first: no component of this plugin loads until plugin.json is valid.")
        elif not self.ok():
            print("The plugin loads, but some components would be dropped. Fix them before distributing this plugin.")
        elif self.warnings:
            print("Nothing would be dropped. Plugin is loadable by a conformant client.")
        else:
            print("No issues found. Plugin looks spec-conformant.")


def resolves_within(root, candidate_path):
    """§4.1: filesystem-resolved path must remain within the plugin root."""
    root_resolved = os.path.realpath(root)
    cand_resolved = os.path.realpath(candidate_path)
    return cand_resolved == root_resolved or cand_resolved.startswith(root_resolved + os.sep)


def load_json_file(path):
    """(value, None) or (None, error text). Text is read as UTF-8 explicitly."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.loads(f.read()), None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return None, str(e)


def extensions_problem(value):
    """§8.1: an object whose member values are objects. Returns a reason or None."""
    if not isinstance(value, dict):
        return "'extensions' must be an object keyed by client namespace"
    bad = sorted(ns for ns, v in value.items() if not isinstance(v, dict))
    if bad:
        return f"extensions{bad} must be objects (client-specific data keyed by namespace)"
    return None


def check_command(root, prefix, command, fail, report):
    """§7.2.1 / §7.3.1 `command`: one executable token, a bare name or a './' path
    inside the plugin root. `fail` is the report method for an invalid command."""
    if not isinstance(command, str) or not command:
        fail(f"{prefix}: requires a non-empty string 'command' -- entry skipped")
        return
    if " " in command and not command.startswith("./"):
        report.warn(
            f"{prefix}: 'command' looks like it may contain arguments ('{command}'). "
            f"It MUST be a single executable token; put extra args in 'args'."
        )
    elif command.startswith(".") and not command.startswith("./"):
        fail(f"{prefix}: relative 'command' must begin with './' exactly (got '{command}')")
    elif command.startswith("./"):
        resolved = os.path.join(root, command)
        if not resolves_within(root, resolved):
            fail(f"{prefix}: 'command' resolves outside the plugin root -- entry skipped")
        elif not os.path.exists(resolved):
            report.warn(f"{prefix}: 'command' {command} does not exist in the package")


def check_string_array(value):
    return isinstance(value, list) and all(isinstance(a, str) for a in value)


def validate_plugin_name(name, report, context="plugin.json name"):
    if not isinstance(name, str):
        report.reject(f"{context}: must be a string")
        return
    if not (1 <= len(name) <= 64):
        report.reject(f"{context}: must be 1-64 characters (got {len(name)})")
        return
    if not PLUGIN_NAME_RE.match(name):
        report.reject(
            f"{context}: '{name}' violates naming rules "
            f"(lowercase a-z, 0-9, '-', '.' only; must start/end alphanumeric; "
            f"no '--' or '..')"
        )


def validate_manifest(root, report):
    """Returns (manifest or None, version or None)."""
    path = os.path.join(root, "plugin.json")
    if not resolves_within(root, path):
        report.reject("plugin.json path escapes plugin root -- plugin rejected")
        return None, None
    if not os.path.isfile(path):
        report.reject("plugin.json is missing at plugin root (§5.1, required)")
        return None, None

    manifest, err = load_json_file(path)
    if err:
        report.reject(f"plugin.json is not valid JSON: {err}")
        return None, None
    if not isinstance(manifest, dict):
        report.reject("plugin.json top level must be a JSON object")
        return None, None

    version = None
    if "$schema" not in manifest:
        report.reject("plugin.json: missing required '$schema' field")
    else:
        version = version_for(manifest["$schema"], "plugin")
        if version is None:
            supported = ", ".join(r["plugin_id"] for r in VERSIONS.values())
            report.reject(
                f"plugin.json: '$schema' names no supported Agent Plugins version "
                f"(got '{manifest['$schema']}'; supported: {supported})"
            )
    rules = VERSIONS[version or DEFAULT_VERSION]

    # Unknown top-level fields: report + ignore (non-fatal), per §5.2
    for field in sorted(set(manifest.keys()) - rules["manifest_fields"]):
        report.warn(f"plugin.json: unknown top-level field '{field}' (reported and ignored)")

    if "name" not in manifest:
        report.reject("plugin.json: missing required 'name' field")
    else:
        validate_plugin_name(manifest["name"], report)

    # Metadata field types (§5.4: type only, no format checks)
    string_fields = ["version", "description", "homepage", "repository", "license"]
    if "displayName" in rules["manifest_fields"]:
        string_fields.append("displayName")
    for field in string_fields:
        if field in manifest and not isinstance(manifest[field], str):
            report.reject(f"plugin.json: '{field}' must be a string")
    if "author" in manifest:
        author = manifest["author"]
        if not isinstance(author, dict):
            report.reject("plugin.json: 'author' must be an object")
        else:
            bad = set(author.keys()) - AUTHOR_ALLOWED_FIELDS
            if bad:
                report.reject(f"plugin.json: 'author' has disallowed fields: {sorted(bad)}")
            for k in AUTHOR_ALLOWED_FIELDS & set(author.keys()):
                if not isinstance(author[k], str):
                    report.reject(f"plugin.json: 'author.{k}' must be a string")
    if "keywords" in manifest and not check_string_array(manifest["keywords"]):
        report.reject("plugin.json: 'keywords' must be an array of strings")

    if "extensions" in manifest:
        ext = manifest["extensions"]
        if not isinstance(ext, dict) and rules["extensions_non_object"] == "warn":
            report.warn("plugin.json: 'extensions' is not an object (reported and ignored, 1.0.0 §8.1)")
        else:
            problem = extensions_problem(ext)
            if problem:
                report.reject(f"plugin.json: {problem}")

    return manifest, version


def validate_skills(root, report):
    skills_dir = os.path.join(root, "skills")
    if not resolves_within(root, skills_dir):
        report.disable("skills/ path escapes plugin root")
        return
    if not os.path.exists(skills_dir):
        return  # §6.2 missing location is not an error
    if not os.path.isdir(skills_dir):
        report.disable("'skills' exists but is not a directory -- skills component treated as invalid, other components still load")
        return

    found_any = False
    for entry in sorted(os.listdir(skills_dir)):
        skill_dir = os.path.join(skills_dir, entry)
        if not os.path.isdir(skill_dir):
            continue
        skill_md = os.path.join(skill_dir, "SKILL.md")
        if not (os.path.isfile(skill_md) and resolves_within(root, skill_md)):
            continue  # not a skill per §7.1 (no recursive search)
        found_any = True
        validate_skill_md(skill_md, entry, report)

    if not found_any:
        report.warn("skills/ directory exists but no immediate child has a SKILL.md -- no skills will be discovered")


def validate_skill_md(skill_md_path, dir_name, report):
    with open(skill_md_path, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.DOTALL)
    if not m:
        report.skip(f"skills/{dir_name}/SKILL.md: missing YAML frontmatter delimited by '---' -- skill will be skipped")
        return
    frontmatter_raw, body = m.group(1), m.group(2)
    try:
        import yaml
    except ImportError:
        # A missing parser is this tool's problem, not the skill's: stop with a
        # usage error instead of reporting every skill as invalid YAML.
        print("validate_plugin.py needs PyYAML to read SKILL.md frontmatter: pip install pyyaml", file=sys.stderr)
        sys.exit(2)
    try:
        frontmatter = yaml.safe_load(frontmatter_raw) or {}
    except Exception as e:
        report.skip(f"skills/{dir_name}/SKILL.md: frontmatter is not valid YAML: {e} -- skill will be skipped")
        return
    if not isinstance(frontmatter, dict):
        report.skip(f"skills/{dir_name}/SKILL.md: frontmatter must be a YAML mapping -- skill will be skipped")
        return

    name = frontmatter.get("name")
    if not name:
        report.skip(f"skills/{dir_name}/SKILL.md: missing required 'name' field -- skill will be skipped")
    else:
        if name != dir_name:
            report.skip(
                f"skills/{dir_name}/SKILL.md: name '{name}' must match parent directory name '{dir_name}'"
            )
        if len(name) > 64 or not SKILL_NAME_RE.match(name):
            report.skip(
                f"skills/{dir_name}/SKILL.md: name '{name}' invalid "
                f"(lowercase a-z, 0-9, '-'; no leading/trailing/double hyphen; max 64 chars)"
            )

    description = frontmatter.get("description")
    if not description:
        report.skip(f"skills/{dir_name}/SKILL.md: missing required 'description' field -- skill will be skipped")
    elif not isinstance(description, str) or not (1 <= len(description) <= 1024):
        report.skip(f"skills/{dir_name}/SKILL.md: 'description' must be 1-1024 characters")

    if "compatibility" in frontmatter and len(str(frontmatter["compatibility"])) > 500:
        report.skip(f"skills/{dir_name}/SKILL.md: 'compatibility' exceeds 500 characters")

    if not body.strip():
        report.warn(f"skills/{dir_name}/SKILL.md: body has no instructions after frontmatter")

    line_count = len(text.splitlines())
    if line_count > 500:
        report.warn(f"skills/{dir_name}/SKILL.md: {line_count} lines -- recommended to stay under 500, move detail to references/")


def component_version(file_name, kind, schema_id, plugin_version, report):
    """Check a component's `$schema` against the plugin's version (§10.1) and
    return the version to validate its contents with. A mismatch disables the
    component; its contents are still checked so every finding comes in one run."""
    named = version_for(schema_id, kind)
    if plugin_version is not None:
        expected = VERSIONS[plugin_version][f"{kind}_id"]
        if schema_id != expected:
            if named is not None:
                report.disable(
                    f"{file_name}: targets Agent Plugins {named} but plugin.json targets {plugin_version} "
                    f"-- version mismatch disables this component (expected '{expected}')"
                )
            else:
                report.disable(f"{file_name}: '$schema' must be exactly '{expected}' (got '{schema_id}') -- component disabled")
        return named or plugin_version
    if named is None:
        report.disable(f"{file_name}: '$schema' names no supported Agent Plugins version (got '{schema_id}') -- component disabled")
    return named or DEFAULT_VERSION


def validate_mcp(root, plugin_version, report):
    path = os.path.join(root, "mcp.json")
    if not resolves_within(root, path):
        report.disable("mcp.json path escapes plugin root")
        return
    if not os.path.exists(path):
        return  # §6.2 missing location, not an error
    if not os.path.isfile(path):
        report.disable("'mcp.json' exists but is not a regular file -- MCP disabled, other components still load")
        return

    config, err = load_json_file(path)
    if err:
        report.disable(f"mcp.json is not valid JSON: {err} -- MCP disabled for this plugin, other components still load")
        return
    if not isinstance(config, dict):
        report.disable("mcp.json top level must be an object -- MCP disabled")
        return

    unknown = set(config.keys()) - MCP_JSON_ALLOWED_FIELDS
    if unknown:
        report.disable(f"mcp.json: unexpected top-level fields {sorted(unknown)} -- schema is closed, MCP disabled per §7.2.1")

    version = component_version("mcp.json", "mcp", config.get("$schema"), plugin_version, report)

    servers = config.get("mcpServers")
    if not isinstance(servers, dict):
        report.disable("mcp.json: 'mcpServers' must be an object -- MCP disabled")
        return

    for server_name, server in servers.items():
        validate_mcp_server(root, server_name, server, VERSIONS[version], report)


def validate_mcp_server(root, name, server, rules, report):
    prefix = f"mcp.json mcpServers['{name}']"
    if not isinstance(server, dict):
        report.skip(f"{prefix}: must be an object -- server entry skipped")
        return
    stype = server.get("type")

    if stype in ("stdio", "streamable-http", "sse") and "extensions" in server:
        allowed = rules["stdio_fields"] if stype == "stdio" else rules["http_fields"]
        if "extensions" in allowed:
            problem = extensions_problem(server["extensions"])
            if problem:
                report.skip(f"{prefix}: {problem} -- entry skipped")

    if stype == "stdio":
        unknown = set(server.keys()) - rules["stdio_fields"]
        if unknown:
            report.skip(f"{prefix}: unknown fields for stdio server {sorted(unknown)} -- entry skipped")
        check_command(root, prefix, server.get("command"), report.skip, report)

        env = server.get("env")
        if env is not None:
            if not isinstance(env, dict):
                report.skip(f"{prefix}: 'env' must be an object of strings")
            else:
                reserved = {"PLUGIN_ROOT", "PLUGIN_DATA"} & set(env.keys())
                if reserved:
                    report.skip(f"{prefix}: 'env' must not set reserved keys {sorted(reserved)} -- entry invalid")
                for k, v in env.items():
                    if not isinstance(v, str):
                        report.skip(f"{prefix}: env['{k}'] must be a string")

        cwd = server.get("cwd")
        if cwd is not None:
            if not isinstance(cwd, str) or not CWD_RE.match(cwd):
                report.skip(
                    f"{prefix}: 'cwd' must start with './' or '${{PLUGIN_ROOT}}' or '${{PLUGIN_DATA}}' (got '{cwd}')"
                )
            elif cwd.startswith("./"):
                resolved = os.path.join(root, cwd)
                if not resolves_within(root, resolved):
                    report.skip(f"{prefix}: 'cwd' resolves outside the plugin root -- entry skipped")

        args = server.get("args")
        if args is not None and not check_string_array(args):
            report.skip(f"{prefix}: 'args' must be an array of strings")

    elif stype in ("streamable-http", "sse"):
        unknown = set(server.keys()) - rules["http_fields"]
        if unknown:
            report.skip(f"{prefix}: unknown fields for {stype} server {sorted(unknown)} -- entry skipped")
        url = server.get("url")
        if not isinstance(url, str) or not url:
            report.skip(f"{prefix}: {stype} server requires non-empty string 'url' -- entry skipped")
        else:
            if not re.match(r"^https?://", url):
                report.skip(f"{prefix}: 'url' must be an absolute http/https URL -- entry skipped")
            if "@" in url.split("://", 1)[-1].split("/")[0]:
                report.skip(f"{prefix}: 'url' must not contain user info -- entry skipped")
            if "#" in url:
                report.skip(f"{prefix}: 'url' must not contain a fragment -- entry skipped")
            if url.startswith("http://"):
                authority = url[len("http://"):].split("/")[0]
                # Strip an optional [IPv6] literal correctly before splitting off the port.
                if authority.startswith("["):
                    host = authority[1:authority.index("]")] if "]" in authority else authority[1:]
                else:
                    host = authority.split(":")[0]
                is_loopback = (
                    host == "localhost"
                    or host == "::1"
                    or re.match(r"^127\.\d{1,3}\.\d{1,3}\.\d{1,3}$", host) is not None
                )
                if not is_loopback:
                    report.skip(
                        f"{prefix}: plain HTTP only allowed for localhost/loopback -- non-loopback endpoints must use HTTPS"
                    )
        headers = server.get("headers")
        if headers is not None:
            if not isinstance(headers, dict):
                report.skip(f"{prefix}: 'headers' must be an object of strings")
            else:
                seen_lower = {}
                for k, v in headers.items():
                    if not isinstance(v, str):
                        report.skip(f"{prefix}: headers['{k}'] must be a string")
                    lk = k.lower()
                    if lk in seen_lower:
                        report.skip(f"{prefix}: duplicate header '{k}' differing only by case")
                    seen_lower[lk] = k

    elif stype is None:
        report.skip(f"{prefix}: missing required 'type' field -- entry skipped")
    else:
        report.skip(f"{prefix}: unknown type '{stype}' (must be 'stdio', 'streamable-http', or 'sse') -- entry skipped")


def validate_hooks(root, plugin_version, report):
    """§7.3.1-§7.3.2: outer config -> DISABLED, event member or handler -> SKIPPED."""
    path = os.path.join(root, "hooks.json")
    if not os.path.lexists(path):
        return  # §6.2 missing location, not an error
    if plugin_version is not None and not VERSIONS[plugin_version]["hooks"]:
        report.warn(f"hooks.json is not a component in Agent Plugins {plugin_version} -- clients ignore it")
        return
    if not resolves_within(root, path):
        report.disable("hooks.json path escapes plugin root -- hooks disabled")
        return
    if not os.path.isfile(path):
        report.disable("'hooks.json' exists but is not a regular file -- hooks disabled, other components still load")
        return

    config, err = load_json_file(path)
    if err:
        report.disable(f"hooks.json is not valid JSON: {err} -- hooks disabled, other components still load")
        return
    if not isinstance(config, dict):
        report.disable("hooks.json top level must be an object -- hooks disabled")
        return
    unknown = set(config.keys()) - HOOKS_JSON_ALLOWED_FIELDS
    if unknown:
        report.disable(f"hooks.json: unexpected top-level fields {sorted(unknown)} -- schema is closed, hooks disabled")
    component_version("hooks.json", "hooks", config.get("$schema"), plugin_version, report)

    hooks = config.get("hooks")
    if not isinstance(hooks, dict):
        report.disable("hooks.json: 'hooks' must be an object -- hooks disabled")
        return

    for event, handlers in hooks.items():
        prefix = f"hooks.json hooks['{event}']"
        if event not in HOOK_EVENTS:
            report.skip(f"{prefix}: unknown event (defined: {', '.join(HOOK_EVENTS)}) -- event skipped")
            continue
        if not isinstance(handlers, list) or not handlers:
            report.skip(f"{prefix}: must be a nonempty array of handlers -- event skipped")
            continue
        for i, handler in enumerate(handlers):
            validate_hook_handler(root, f"{prefix}[{i}]", handler, report)


def validate_hook_handler(root, prefix, handler, report):
    if not isinstance(handler, dict):
        report.skip(f"{prefix}: handler must be an object -- handler skipped")
        return
    unknown = set(handler.keys()) - HOOK_HANDLER_FIELDS
    if unknown:
        report.skip(f"{prefix}: unknown handler fields {sorted(unknown)} -- handler skipped")
    check_command(root, prefix, handler.get("command"), report.skip, report)
    if "args" in handler and not check_string_array(handler["args"]):
        report.skip(f"{prefix}: 'args' must be an array of strings -- handler skipped")
    if "extensions" in handler:
        problem = extensions_problem(handler["extensions"])
        if problem:
            report.skip(f"{prefix}: {problem} -- handler skipped")


def validate_assets(root, plugin_version, report):
    """§4.3: assets/ holds only portable assets; clients ignore anything else,
    so every finding here is a WARNING."""
    if plugin_version is None or not VERSIONS[plugin_version]["assets"]:
        return
    assets = os.path.join(root, "assets")
    if not os.path.exists(assets):
        return
    if not os.path.isdir(assets):
        report.warn("'assets' exists but is not a directory -- clients ignore it")
        return
    candidates = []
    for entry in sorted(os.listdir(assets)):
        full = os.path.join(assets, entry)
        if os.path.isfile(full) and ICON_CANDIDATE_RE.match(entry):
            candidates.append(entry)
        else:
            report.warn(
                f"assets/{entry}: not a path defined by Agent Plugins {plugin_version} "
                f"(only assets/icon.<ext>, lowercase) -- clients ignore it; client files belong in an extension directory"
            )
    if candidates and "icon.png" not in candidates:
        report.warn(f"assets/: icon candidates {candidates} without assets/icon.png -- PNG is the only format clients must support (§4.3.1)")
    if "icon.png" in candidates:
        with open(os.path.join(assets, "icon.png"), "rb") as f:
            if f.read(len(PNG_SIGNATURE)) != PNG_SIGNATURE:
                report.warn("assets/icon.png: does not start with the PNG signature -- clients that display icons will ignore it")


def main():
    # Messages cite spec sections ("§7.2.1"); write UTF-8 whatever the console
    # code page is, so the report is identical on every platform.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        print("Usage: python3 validate_plugin.py <path-to-plugin-root>")
        sys.exit(2)
    root = os.path.abspath(sys.argv[1])
    if not os.path.isdir(root):
        print(f"Not a directory: {root}")
        sys.exit(2)

    report = Report()
    _, version = validate_manifest(root, report)
    validate_skills(root, report)
    validate_mcp(root, version, report)
    validate_hooks(root, version, report)
    validate_assets(root, version, report)
    report.print_report(root, version)
    sys.exit(0 if report.ok() else 1)


if __name__ == "__main__":
    main()
