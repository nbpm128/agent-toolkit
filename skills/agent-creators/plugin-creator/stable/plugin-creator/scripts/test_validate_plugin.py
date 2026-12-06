#!/usr/bin/env python3
"""Acceptance tests for validate_plugin.py. Run: python scripts/test_validate_plugin.py -v

Each test copies assets/example-plugin into a temp dir, applies one defect,
runs the validator as a subprocess (the way an author runs it) and checks the
report section and the exit code. ValidatorLevels covers Agent Plugins 1.0.0
(one test per level: REJECTED, DISABLED, SKIPPED, WARNINGS); Validator110 turns
the copy into a clean 1.1.0 package (displayName, hooks.json, assets/icon.png)
and covers the 1.1.0 rules.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
VALIDATOR = SCRIPTS / "validate_plugin.py"
EXAMPLE = SCRIPTS.parent / "assets" / "example-plugin"
SECTIONS = ("REJECTED", "DISABLED", "SKIPPED", "WARNINGS")


def run_validator(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(VALIDATOR), str(root)],
        capture_output=True, text=True, encoding="utf-8",
    )


def sections_in(output: str) -> set[str]:
    """Section titles present in the report, e.g. 'REJECTED (1) -- ...'."""
    return {s for s in SECTIONS if any(line.startswith(f"{s} (") for line in output.splitlines())}


class PluginCase(unittest.TestCase):
    """A temp copy of the example plugin, edited per test, validated as a subprocess."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "example-plugin"
        shutil.copytree(EXAMPLE, self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def edit_json(self, rel: str, change):
        path = self.root / rel
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def assertLevel(self, expected_sections: set[str], expected_code: int):
        result = run_validator(self.root)
        self.assertEqual(sections_in(result.stdout), expected_sections, result.stdout)
        self.assertEqual(result.returncode, expected_code, result.stdout)
        return result


class ValidatorLevels(PluginCase):
    """Agent Plugins 1.0.0: one defect per failure level."""

    def test_clean_example_passes(self):
        result = self.assertLevel(set(), 0)
        self.assertIn("No issues found. Plugin looks spec-conformant.", result.stdout)

    def test_bad_plugin_name_is_rejected(self):
        self.edit_json("plugin.json", lambda m: m.update(name="My-Plugin"))
        self.assertLevel({"REJECTED"}, 1)

    def test_invalid_mcp_json_disables_mcp_only(self):
        (self.root / "mcp.json").write_text("{ not json", encoding="utf-8")
        result = self.assertLevel({"DISABLED"}, 1)
        self.assertIn("mcp.json", result.stdout)
        self.assertNotIn("skills/greet", result.stdout)

    def test_skill_name_mismatch_skips_that_skill(self):
        skill_md = self.root / "skills" / "greet" / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        self.assertIn("name: greet", text)
        skill_md.write_text(text.replace("name: greet", "name: hello", 1), encoding="utf-8")
        result = self.assertLevel({"SKIPPED"}, 1)
        self.assertIn("skills/greet/SKILL.md", result.stdout)

    def test_bad_server_entry_is_skipped_not_rejected(self):
        def break_first_server(cfg):
            name = next(iter(cfg["mcpServers"]))
            cfg["mcpServers"][name]["env"] = {"PLUGIN_ROOT": "/tmp"}
        self.edit_json("mcp.json", break_first_server)
        self.assertLevel({"SKIPPED"}, 1)

    def test_unknown_manifest_field_is_only_a_warning(self):
        # displayName is not a 1.0.0 field, so it is an unknown top-level field there.
        self.edit_json("plugin.json", lambda m: m.update(displayName="Example"))
        self.assertLevel({"WARNINGS"}, 0)

    def test_unsupported_plugin_version_is_rejected(self):
        self.edit_json("plugin.json", lambda m: m.update({"$schema": schema_id("9.9.9", "plugin")}))
        self.assertLevel({"REJECTED"}, 1)

    def test_non_object_extensions_is_a_warning_in_1_0_0(self):
        self.edit_json("plugin.json", lambda m: m.update(extensions="none"))
        self.assertLevel({"WARNINGS"}, 0)

    def test_1_0_0_plugin_with_1_1_0_mcp_json_disables_mcp(self):
        self.edit_json("mcp.json", lambda c: c.update({"$schema": schema_id("1.1.0", "mcp")}))
        result = self.assertLevel({"DISABLED"}, 1)
        self.assertIn("version mismatch", result.stdout)


def schema_id(version: str, kind: str) -> str:
    return f"https://agent-plugins.org/schemas/{version}/{kind}.schema.json"


PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


class Validator110(PluginCase):
    """The same example turned into a clean 1.1.0 package, then one defect each."""

    def make_1_1_0(self, hooks=None):
        self.edit_json("plugin.json", lambda m: m.update({"$schema": schema_id("1.1.0", "plugin"), "displayName": "Example Plugin"}))
        self.edit_json("mcp.json", lambda c: c.update({"$schema": schema_id("1.1.0", "mcp")}))
        (self.root / "assets").mkdir()
        (self.root / "assets" / "icon.png").write_bytes(PNG_1X1)
        (self.root / "hooks").mkdir()
        (self.root / "hooks" / "start").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        config = {
            "$schema": schema_id("1.1.0", "hooks"),
            "hooks": hooks if hooks is not None else {"SessionStart": [{"command": "./hooks/start"}]},
        }
        (self.root / "hooks.json").write_text(json.dumps(config, indent=2), encoding="utf-8")

    def test_clean_1_1_0_package_passes(self):
        self.make_1_1_0()
        result = self.assertLevel(set(), 0)
        self.assertIn("Agent Plugins version: 1.1.0", result.stdout)
        self.assertIn("No issues found. Plugin looks spec-conformant.", result.stdout)

    def test_unknown_hook_event_is_skipped(self):
        self.make_1_1_0(hooks={"SessionStart": [{"command": "./hooks/start"}], "OnBoot": [{"command": "./hooks/start"}]})
        result = self.assertLevel({"SKIPPED"}, 1)
        self.assertIn("OnBoot", result.stdout)

    def test_bad_hook_handler_is_skipped(self):
        self.make_1_1_0(hooks={"SessionStart": [{"command": "./hooks/start", "timeout": 5}]})
        self.assertLevel({"SKIPPED"}, 1)

    def test_hooks_json_version_mismatch_disables_hooks(self):
        self.make_1_1_0()
        self.edit_json("hooks.json", lambda c: c.update({"$schema": schema_id("1.0.0", "hooks")}))
        result = self.assertLevel({"DISABLED"}, 1)
        self.assertIn("hooks.json", result.stdout)

    def test_non_object_extensions_is_rejected_in_1_1_0(self):
        self.make_1_1_0()
        self.edit_json("plugin.json", lambda m: m.update(extensions="none"))
        self.assertLevel({"REJECTED"}, 1)

    def test_1_1_0_plugin_with_1_0_0_mcp_json_disables_mcp(self):
        self.make_1_1_0()
        self.edit_json("mcp.json", lambda c: c.update({"$schema": schema_id("1.0.0", "mcp")}))
        result = self.assertLevel({"DISABLED"}, 1)
        self.assertIn("version mismatch", result.stdout)

    def test_server_extensions_allowed_in_1_1_0(self):
        self.make_1_1_0()
        self.edit_json("mcp.json", lambda c: c["mcpServers"]["echo"].update(extensions={"com.example.client": {"x": 1}}))
        self.assertLevel(set(), 0)

    def test_stray_asset_is_a_warning(self):
        self.make_1_1_0()
        (self.root / "assets" / "Logo.PNG").write_bytes(PNG_1X1)
        result = self.assertLevel({"WARNINGS"}, 0)
        self.assertIn("assets/Logo.PNG", result.stdout)

    def test_hooks_json_in_1_0_0_plugin_is_only_a_warning(self):
        (self.root / "hooks.json").write_text("{}", encoding="utf-8")
        self.assertLevel({"WARNINGS"}, 0)


if __name__ == "__main__":
    unittest.main()
