#!/usr/bin/env python3
"""Acceptance tests for scaffold_plugin.py and inspect_plugin.py.
Run: python scripts/test_scaffold_inspect.py -v

Each test scaffolds into a temp dir by subprocess, then validates and inspects
the result the way an author would: scaffold -> validate -> inspect.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


def run(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True, text=True, encoding="utf-8",
    )


def schema_id(version: str, kind: str) -> str:
    return f"https://agent-plugins.org/schemas/{version}/{kind}.schema.json"


class ScaffoldInspect(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.out = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def scaffold(self, *args: str) -> subprocess.CompletedProcess:
        return run("scaffold_plugin.py", "demo", "--out", str(self.out), *args)

    def manifest(self) -> dict:
        return json.loads((self.out / "demo" / "plugin.json").read_text(encoding="utf-8"))

    def test_1_1_0_package_validates_and_inspects(self):
        icon = self.out / "art.png"
        icon.write_bytes(PNG_1X1)
        made = self.scaffold(
            "--spec", "1.1.0", "--display-name", "Demo Plugin",
            "--hook", "SessionStart", "./hooks/start",
            "--hook-arg", "SessionStart=${PLUGIN_ROOT}/config.json",
            "--icon", str(icon),
            "--skill", "greet", "Greet someone. Use when the user asks for a greeting.",
        )
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertIn("Create ./hooks/start", made.stdout)
        root = self.out / "demo"
        self.assertEqual(self.manifest()["$schema"], schema_id("1.1.0", "plugin"))
        self.assertEqual(self.manifest()["displayName"], "Demo Plugin")
        hooks = json.loads((root / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(hooks["$schema"], schema_id("1.1.0", "hooks"))
        self.assertEqual(hooks["hooks"]["SessionStart"][0]["args"], ["${PLUGIN_ROOT}/config.json"])
        self.assertTrue((root / "assets" / "icon.png").is_file())

        checked = run("validate_plugin.py", str(root))
        self.assertEqual(checked.returncode, 0, checked.stdout)
        self.assertIn("./hooks/start does not exist", checked.stdout)
        for dropped in ("REJECTED (", "DISABLED (", "SKIPPED ("):
            self.assertNotIn(dropped, checked.stdout)

        seen = run("inspect_plugin.py", str(root))
        self.assertEqual(seen.returncode, 0, seen.stdout)
        self.assertIn("Agent Plugins version: 1.1.0", seen.stdout)
        self.assertIn("displayName : Demo Plugin", seen.stdout)
        self.assertIn("Hooks discovered (1):", seen.stdout)
        self.assertIn("Icon: assets/icon.png", seen.stdout)

    def test_1_1_0_flag_without_spec_fails(self):
        made = self.scaffold("--display-name", "Demo")
        self.assertNotEqual(made.returncode, 0)
        self.assertIn("needs --spec 1.1.0", made.stderr)
        self.assertFalse((self.out / "demo").exists())

    def test_hook_without_spec_fails(self):
        made = self.scaffold("--hook", "SessionStart", "./hooks/start")
        self.assertNotEqual(made.returncode, 0)
        self.assertIn("needs --spec 1.1.0", made.stderr)

    def test_unknown_hook_event_fails(self):
        made = self.scaffold("--spec", "1.1.0", "--hook", "OnBoot", "./hooks/start")
        self.assertNotEqual(made.returncode, 0)
        self.assertIn("unknown event", made.stderr)

    def test_claude_adapter_rewrites_both_placeholders(self):
        made = self.scaffold(
            "--mcp-stdio", "api", "./bin/api",
            "--mcp-arg", "api=${PLUGIN_DATA}/db",
            "--mcp-env", "api=CONFIG=${PLUGIN_ROOT}/config.json",
            "--target", "claude-code",
        )
        self.assertEqual(made.returncode, 0, made.stderr)
        adapter_path = self.out / "demo" / ".claude-plugin" / "plugin.json"
        adapter = json.loads(adapter_path.read_text(encoding="utf-8"))
        server = adapter["mcpServers"]["api"]
        self.assertEqual(server["args"], ["${CLAUDE_PLUGIN_DATA}/db"])
        self.assertEqual(server["env"], {"CONFIG": "${CLAUDE_PLUGIN_ROOT}/config.json"})
        text = adapter_path.read_text(encoding="utf-8")
        self.assertNotIn("${PLUGIN_DATA}", text)
        self.assertNotIn("${PLUGIN_ROOT}", text)
        # The portable core keeps the spec's own placeholders.
        core = json.loads((self.out / "demo" / "mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(core["mcpServers"]["api"]["args"], ["${PLUGIN_DATA}/db"])

    def test_claude_adapter_warns_on_cwd(self):
        made = self.scaffold(
            "--mcp-stdio", "api", "./bin/api", "--mcp-cwd", "api=${PLUGIN_DATA}",
            "--target", "claude-code",
        )
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertIn("server 'api' sets 'cwd'", made.stderr)

    def test_bad_flag_writes_nothing(self):
        # Flag errors are found before the first write: no half-made plugin is left.
        for bad in (["--spec", "1.1.0", "--hook", "SessionStart", "../escape"],
                    ["--mcp-arg", "nosuch=--x"],
                    ["--skill", "Bad_Name", "desc"]):
            made = self.scaffold(*bad)
            self.assertNotEqual(made.returncode, 0, bad)
            self.assertFalse((self.out / "demo").exists(), f"{bad} left files behind: {made.stdout}")

    def test_default_scaffold_is_1_0_0(self):
        made = self.scaffold("--skill", "greet", "Greet someone. Use when asked.")
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertEqual(self.manifest()["$schema"], schema_id("1.0.0", "plugin"))
        seen = run("inspect_plugin.py", str(self.out / "demo"))
        self.assertIn("Agent Plugins version: 1.0.0", seen.stdout)
        self.assertNotIn("Hooks", seen.stdout)

    def test_into_existing_refuses_a_different_spec(self):
        self.assertEqual(self.scaffold().returncode, 0)
        again = self.scaffold("--into-existing", "--spec", "1.1.0")
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("differs from the existing plugin's version 1.0.0", again.stderr)
        self.assertEqual(self.manifest()["$schema"], schema_id("1.0.0", "plugin"))


if __name__ == "__main__":
    unittest.main()
