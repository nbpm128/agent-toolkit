"""Shared fixtures: a throwaway project folder and a plan driven through the real CLI."""

from __future__ import annotations

import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from planlib import cli  # noqa: E402

SLOT = re.compile(r"\{\{[^{}]*\}\}")
FILES_SLOT_ROW = "| {{Create/Modify/Delete}} | {{path}} | {{what changes}} |"


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exc:  # argparse errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def fill_slots(path: Path, **replace: str) -> None:
    """Replace given literal fragments, then every remaining `{{slot}}` with `x`."""
    text = read(path)
    for old, new in replace.items():
        text = text.replace(old, new)
    write(path, SLOT.sub("x", text))


class ProjectCase(unittest.TestCase):
    """Each test runs in its own empty folder, which is the current folder while it runs."""

    def setUp(self) -> None:
        self._old = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        os.chdir(self.root)

    def tearDown(self) -> None:
        os.chdir(self._old)
        self._tmp.cleanup()

    def ok(self, *argv: str) -> str:
        code, out, err = run(*argv)
        self.assertEqual(code, 0, f"{argv} -> {code}\nstdout:\n{out}\nstderr:\n{err}")
        return out

    def refused(self, *argv: str) -> str:
        code, out, err = run(*argv)
        self.assertEqual(code, 2, f"{argv} -> {code}, expected a refusal\nstdout:\n{out}\nstderr:\n{err}")
        return err

    # --- a plan, driven through the real commands

    def approved_research(self, name: str = "demo") -> Path:
        self.ok("new", name)
        plan = Path("plans") / f"plan-{name}"
        fill_slots(plan / "research.md")
        self.ok("approve", str(plan), "research")
        return plan

    def approved_plan(self, name: str = "demo", extra_rows: list[str] | None = None) -> Path:
        plan = self.approved_research(name)
        self.ok("plan", str(plan))
        first = "| task_001 | {{first task title}} | REQ-001 | — |"
        rows = "\n".join([first] + (extra_rows or []))
        fill_slots(plan / "plan.md", **{first: rows})
        self.ok("approve", str(plan), "plan")
        return plan

    def written_task(self, plan: Path, row: str, slug: str, files: list[tuple[str, str]]) -> Path:
        self.ok("task", str(plan), slug, "--row", row)
        path = plan / "tasks" / f"{row}_{slug}" / "task.md"
        table = "\n".join(f"| {action} | {p} | change |" for action, p in files)
        fill_slots(path, **{FILES_SLOT_ROW: table})
        self.ok("sync", str(plan))
        return path

    @staticmethod
    def add_evidence(task_md: Path) -> None:
        text = read(task_md).rstrip("\n")
        text += "\n- Review: files; Critical 0, Important 0, Minor 0; fixed: none; deferred: none\n"
        text += "- Verified:\n  - Run: `python -c 1`\n    Result: exit 0\n"
        write(task_md, text)
