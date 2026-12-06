#!/usr/bin/env python3
"""Acceptance tests for skill.py. Run: python scripts/test_skill.py -v"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_PY = Path(__file__).resolve().parent / "skill.py"
sys.path.insert(0, str(SKILL_PY.parent))
from skill import set_frontmatter_field, tree_sha256  # noqa: E402

GOOD_SKILL_MD = """---
name: {name}
description: Does one thing. Use when the user asks for that thing.
---

# {name}

Body text. Read `references/guide.md` before the first run.
"""


GOOD_EVALS = """{
  "skill_name": "demo-skill",
  "covers": {"thing": "The skill does the thing", "again": "It does it again"},
  "evals": [
    {"id": 1, "name": "case-one", "covers": ["thing"], "prompt": "Do the thing.", "expectations": ["does the thing"]},
    {"id": 2, "name": "case-two", "covers": ["again"], "prompt": "Again.", "context": "after case one",
     "expectations": ["does it again", "SECRET-EXPECTATION"]}
  ]
}
"""


def sampled_evals() -> str:
    """Five cases over two laws: the default run takes one per law."""
    cases = [{"id": i, "name": f"c{i}", "covers": [law], "prompt": "p", "expectations": ["x"]}
             for i, law in ((1, "a"), (2, "a"), (3, "b"), (4, "b"), (5, "a"))]
    return json.dumps({"skill_name": "demo-skill", "covers": {"a": "law a", "b": "law b"}, "evals": cases})


def grade_all(iteration: Path, passed: bool = True) -> None:
    """Write a grading.json for every run directory, as a grader would."""
    for run_dir in iteration.glob("eval-*/*/run-1"):
        exp = [{"text": "x", "passed": passed, "evidence": "seen in transcript"}]
        g = {"expectations": exp, "summary": {"passed": int(passed), "failed": int(not passed),
                                               "total": 1, "pass_rate": float(passed)}}
        (run_dir / "grading.json").write_text(json.dumps(g), encoding="utf-8")


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SKILL_PY), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_skill(root: Path, name: str = "demo-skill", body: str | None = None) -> Path:
    skill = root / name
    write(skill / "SKILL.md", body if body is not None else GOOD_SKILL_MD.format(name=name))
    write(skill / "references" / "guide.md", "guide\n")
    return skill


def set_status(design: Path, status: str) -> None:
    text = design.read_text(encoding="utf-8").replace("status: draft", f"status: {status}", 1)
    design.write_text(text, encoding="utf-8")


def fill_placeholders(design: Path) -> None:
    """Replace every placeholder form the template uses with real-looking text."""
    text = re.sub(r"\{\{[^{}]*\}\}", "filled", design.read_text(encoding="utf-8"))
    out = []
    for part in re.split(r"(\n\s*\n)", text):
        s = part.strip()
        out.append("Filled section text." if s.startswith("[") and s.endswith("]") else part)
    design.write_text("".join(out), encoding="utf-8")


class SkillPyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def design_of(self, name: str = "demo-skill") -> Path:
        return self.root / f"{name}-workspace" / "skill-design.md"

    def evals_of(self, name: str = "demo-skill") -> Path:
        return self.root / f"{name}-workspace" / "evals" / "evals.json"

    def approved_skill(self) -> Path:
        """A new skill, designed, approved and written, with cases seeded in the workspace."""
        skill = self.root / "demo-skill"
        run("new", str(skill))
        design = self.design_of()
        fill_placeholders(design)
        set_status(design, "approved")
        make_skill(self.root)
        write(self.evals_of(), GOOD_EVALS)
        return skill

    # 1
    def test_new_fresh(self) -> None:
        r = run("new", str(self.root / "demo-skill"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        design = self.design_of()
        text = design.read_text(encoding="utf-8")
        self.assertIn("mode: new", text)
        self.assertIn("status: draft", text)
        self.assertIn("skill: demo-skill", text)
        self.assertNotIn("{{name}}", text)
        self.assertNotIn("{{YYYY-MM-DD}}", text)
        self.assertFalse((self.root / "demo-skill").exists(), "skill folder must not be created")

    # 2
    def test_new_existing(self) -> None:
        skill = make_skill(self.root)
        r = run("new", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.design_of().read_text(encoding="utf-8")
        self.assertIn("mode: existing", text)
        self.assertIn(f"baseline: {tree_sha256(skill)}", text)

    # 3
    def test_new_refuses_overwrite(self) -> None:
        run("new", str(self.root / "demo-skill"))
        design = self.design_of()
        design.write_text(design.read_text(encoding="utf-8") + "\nmy notes\n", encoding="utf-8")
        r = run("new", str(self.root / "demo-skill"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("already exists", r.stdout)
        self.assertIn("my notes", design.read_text(encoding="utf-8"))

    # 4
    def test_check_draft_passes(self) -> None:
        run("new", str(self.root / "demo-skill"))
        r = run("check", str(self.root / "demo-skill"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("OK:", r.stdout)
        self.assertIn("design: draft", r.stdout)

    # 5
    def test_gate_new(self) -> None:
        run("new", str(self.root / "demo-skill"))
        make_skill(self.root)
        r = run("check", str(self.root / "demo-skill"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("exists while skill-design.md is draft", r.stdout)

    # 6
    def test_gate_existing(self) -> None:
        skill = make_skill(self.root)
        run("new", str(skill))
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout)
        with (skill / "SKILL.md").open("a", encoding="utf-8") as f:
            f.write("\nA sneaky edit.\n")
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("changed while skill-design.md is draft", r.stdout)

    # 7
    def test_approved_placeholder(self) -> None:
        run("new", str(self.root / "demo-skill"))
        design = self.design_of()
        set_status(design, "approved")
        r = run("check", str(self.root / "demo-skill"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("approved but placeholder left", r.stdout)
        # Filled in completely, the same approved design passes (with a skill present).
        fill_placeholders(design)
        set_status(design, "approved")
        text = design.read_text(encoding="utf-8")
        self.assertIn("status: approved", text)
        make_skill(self.root)
        r = run("check", str(self.root / "demo-skill"))
        self.assertEqual(r.returncode, 0, r.stdout)

    # 8
    def test_frontmatter_all_errors(self) -> None:
        bad = (
            "---\n"
            "name: other-name\n"
            "colour: blue\n"
            f"description: <b>{'x' * 1100}</b>\n"
            "---\n\nBody mentions `references/guide.md`.\n"
        )
        skill = make_skill(self.root, body=bad)
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("unknown frontmatter key(s): colour", r.stdout)
        self.assertIn("does not match folder", r.stdout)
        self.assertIn("max 1024", r.stdout)
        self.assertIn("contains < or >", r.stdout)

    # 9
    def test_references(self) -> None:
        body = GOOD_SKILL_MD.format(name="demo-skill").replace(
            "Read `references/guide.md` before the first run.",
            "Read `references/missing.md` first. Pattern: `references/<topic>.md`.",
        )
        skill = make_skill(self.root, body=body)
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("references/guide.md is never mentioned", r.stdout)
        self.assertIn("mentions references/missing.md, which does not exist", r.stdout)
        self.assertNotIn("<topic>", r.stdout)

    # 11 (no false positives): a placeholder named inside code is prose about placeholders
    def test_placeholder_in_code_is_skipped(self) -> None:
        body = GOOD_SKILL_MD.format(name="demo-skill").replace(
            "Body text.", "Fill every `{{placeholder}}` in the template.\n\n```\n{{also skipped}}\n```"
        )
        skill = make_skill(self.root, body=body)
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout)
        body = body.replace("Fill every", "Fill {{this one}} and every")
        write(skill / "SKILL.md", body)
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("placeholder left: {{this one}}", r.stdout)

    def step_of(self, skill: Path) -> str:
        r = run("status", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        line = next(l for l in r.stdout.splitlines() if l.startswith("step: "))
        return line.split()[1]

    # task 004, criterion 1; the run steps after evals
    def test_status_steps(self) -> None:
        skill = self.root / "demo-skill"
        self.assertEqual(self.step_of(skill), "start")
        run("new", str(skill))
        self.assertEqual(self.step_of(skill), "design")
        design = self.design_of()
        fill_placeholders(design)
        self.assertEqual(self.step_of(skill), "approval")
        set_status(design, "approved")
        self.assertEqual(self.step_of(skill), "write")
        make_skill(self.root)
        self.assertEqual(self.step_of(skill), "evals")
        # Old in-skill cases do not close the step: the run does not read them there.
        write(skill / "evals" / "evals.json", GOOD_EVALS)
        self.assertEqual(self.step_of(skill), "evals")
        write(self.evals_of(), GOOD_EVALS)
        # Cases existing is not enough: the step is the run.
        self.assertEqual(self.step_of(skill), "run")
        good = (skill / "SKILL.md").read_text(encoding="utf-8")
        write(skill / "SKILL.md", good.replace("name: demo-skill", "name: Wrong Name"))
        self.assertEqual(self.step_of(skill), "fix")
        write(skill / "SKILL.md", good)
        self.assertEqual(self.step_of(skill), "run")
        r = run("iterate", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.step_of(skill), "run")  # not graded
        iteration = self.root / "demo-skill-workspace" / "iteration-1"
        grade_all(iteration)
        self.assertEqual(self.step_of(skill), "run")  # graded, not benchmarked
        r = run("bench", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.step_of(skill), "done")

    # task 004, criterion 2
    def test_status_existing(self) -> None:
        skill = make_skill(self.root)
        self.assertEqual(self.step_of(skill), "start")
        run("new", str(skill))
        self.assertEqual(self.step_of(skill), "design")
        design = self.design_of()
        text = design.read_text(encoding="utf-8")
        baseline = next(l for l in text.splitlines() if l.startswith("baseline:"))
        fill_placeholders(design)
        # fill_placeholders must not touch the recorded baseline
        text = design.read_text(encoding="utf-8")
        self.assertIn(baseline, text)
        set_status(design, "approved")
        self.assertEqual(self.step_of(skill), "write")

    # task 005, criterion 1: the workspace schema
    def test_evals_validation(self) -> None:
        skill = make_skill(self.root)
        evals = self.evals_of()
        write(evals, GOOD_EVALS)
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout)

        def case(**over):
            c = {"id": 1, "name": "a", "covers": ["law"], "prompt": "p", "expectations": ["x"]}
            c.update(over)
            return c

        def doc(*cases, **top):
            d = {"skill_name": "demo-skill", "covers": {"law": "the law"}, "evals": list(cases)}
            d.update(top)
            return json.dumps(d)

        bad = {
            "{not json": "not valid JSON",
            "[]": "top level must be an object",
            doc(): "no cases",
            doc(case(), skill_name="other"): "skill_name is 'other'",
            doc(case(expectations=[])): "expectations must be a non-empty list",
            doc(case(), case(id=2)): "duplicate name 'a'",
            doc(case(), case(name="b")): "duplicate id 1",
            doc(case(id="1")): "id must be an integer",
            doc(case(name="Not Kebab")): "name must be kebab-case",
            doc(case(context=["x"])): "context must be a string",
            doc(case(files=["evals/files/a/missing.txt"])): "does not exist",
            doc(case(), pass_threshold=0): "pass_threshold must be a number",
            doc(case(), covers={}): "covers must map each law",
            doc(case(covers=[])): "covers must list the law(s)",
            doc(case(covers=["other"])): "covers 'other' is not a key of the covers map",
            doc(case(), covers={"law": "the law", "lonely": "no case"}): "law 'lonely' has no case",
            doc(case(), covers={"Bad Key": "x", "law": "y"}): "needs a kebab-case key",
        }
        for text, message in bad.items():
            with self.subTest(message=message):
                write(evals, text)
                r = run("check", str(skill))
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(message, r.stdout)

        write(evals, GOOD_EVALS)
        trigger = evals.parent / "trigger_evals.json"
        write(trigger, '[{"query": "q", "should_trigger": "yes"}]')
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("should_trigger boolean", r.stdout)
        write(trigger, '[{"query": "q", "should_trigger": false}]')
        self.assertEqual(run("check", str(skill)).returncode, 0)

    def test_iterate_layout_and_no_leak(self) -> None:
        skill = self.approved_skill()
        ws = self.root / "demo-skill-workspace"
        write(ws / "evals" / "files" / "case-two" / "src" / "a.txt", "state\n")
        r = run("iterate", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout)
        it = ws / "iteration-1"
        manifest = json.loads((it / "run.json").read_text(encoding="utf-8"))
        # A new skill has no snapshot: the baseline runs without any skill.
        self.assertEqual(manifest["configurations"], ["with_skill", "without_skill"])
        self.assertTrue(manifest["isolated"])
        self.assertTrue((it / "eval-case-two" / "with_skill" / "run-1" / "outputs" / "src" / "a.txt").is_file())
        for path in it.rglob("*"):
            if path.is_file():
                self.assertNotIn("SECRET-EXPECTATION", path.read_text(encoding="utf-8"), path)
        task = (it / "eval-case-two" / "with_skill" / "run-1" / "task.md").read_text(encoding="utf-8")
        self.assertIn("after case one", task)
        self.assertIn("Again.", task)
        base = (it / "eval-case-two" / "without_skill" / "run-1" / "task.md").read_text(encoding="utf-8")
        self.assertIn("work without any skill", base)
        self.assertEqual(run("iterate", str(skill)).returncode, 0)
        self.assertTrue((ws / "iteration-2").is_dir())

    def test_iterate_inline_and_no_baseline(self) -> None:
        skill = self.approved_skill()
        ws = self.root / "demo-skill-workspace"
        run("iterate", str(skill), "--inline")
        m = json.loads((ws / "iteration-1" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(m["configurations"], ["with_skill"])
        self.assertFalse(m["isolated"])
        grade_all(ws / "iteration-1")
        run("bench", str(skill))
        self.assertIn("step: done — (not isolated)", run("status", str(skill)).stdout)
        run("iterate", str(skill), "--no-baseline")
        m = json.loads((ws / "iteration-2" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(m["configurations"], ["with_skill"])
        self.assertTrue(m["isolated"])

    def test_existing_snapshot_is_baseline(self) -> None:
        skill = make_skill(self.root)
        write(skill / "evals" / "evals.json", GOOD_EVALS)  # old in-skill cases
        write(skill / "scripts" / "__pycache__" / "x.pyc", "junk")
        run("new", str(skill))
        snap = self.root / "demo-skill-workspace" / "skill-snapshot"
        self.assertTrue((snap / "SKILL.md").is_file())
        self.assertFalse((snap / "evals").exists(), "old cases must not reach the baseline")
        self.assertFalse((snap / "scripts" / "__pycache__").exists())
        design = self.design_of()
        fill_placeholders(design)
        set_status(design, "approved")
        write(skill / "SKILL.md", GOOD_SKILL_MD.format(name="demo-skill") + "\nchanged\n")
        write(self.evals_of(), GOOD_EVALS)
        run("iterate", str(skill))
        it = self.root / "demo-skill-workspace" / "iteration-1"
        m = json.loads((it / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(m["configurations"], ["with_skill", "old_skill"])
        task = (it / "eval-case-one" / "old_skill" / "run-1" / "task.md").read_text(encoding="utf-8")
        self.assertIn("skill-snapshot", task)

    def test_stale_run_and_threshold(self) -> None:
        skill = self.approved_skill()
        ws = self.root / "demo-skill-workspace"
        run("iterate", str(skill))
        it = ws / "iteration-1"
        r = run("bench", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing; grade that run first", r.stdout)
        grade_all(it, passed=False)
        self.assertEqual(run("bench", str(skill)).returncode, 0)
        r = run("status", str(skill))
        self.assertIn("step: fix", r.stdout)
        self.assertIn("failing: case-one, case-two", r.stdout)
        bench = json.loads((it / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual(bench["run_summary"]["with_skill"]["pass_rate"]["mean"], 0.0)
        self.assertEqual(bench["metadata"]["triggers"]["status"], "none")
        md = (it / "benchmark.md").read_text(encoding="utf-8")
        self.assertIn("| case-one | with_skill | x | FAIL |", md)
        # The threshold and covers only read or pick: editing them leaves the run fresh,
        # and status applies the current threshold at once.
        data = json.loads(self.evals_of().read_text(encoding="utf-8"))
        data["pass_threshold"] = 0.5
        data["covers"]["again"] = "It does it again, reworded"
        write(self.evals_of(), json.dumps(data))
        r = run("status", str(skill))
        self.assertNotIn("stale", r.stdout)
        self.assertIn("pass rate 0% below 50%", r.stdout)
        # What a run depends on does make it stale: an expectation, or a start state.
        data["evals"][0]["expectations"] = ["does the thing, checked differently"]
        write(self.evals_of(), json.dumps(data))
        self.assertIn("is stale (evals changed)", run("status", str(skill)).stdout)
        data["evals"][0]["expectations"] = ["does the thing"]
        write(self.evals_of(), json.dumps(data))
        self.assertNotIn("stale", run("status", str(skill)).stdout)
        write(ws / "evals" / "files" / "case-one" / "state.txt", "start state\n")
        self.assertIn("is stale (evals changed)", run("status", str(skill)).stdout)
        run("iterate", str(skill))
        grade_all(ws / "iteration-2", passed=True)
        run("bench", str(skill))
        self.assertIn("step: done", run("status", str(skill)).stdout)
        # Any edit to the skill, not only SKILL.md, makes the run stale.
        write(skill / "references" / "guide.md", "guide, edited\n")
        r = run("status", str(skill))
        self.assertIn("step: run", r.stdout)
        self.assertIn("stale (skill changed)", r.stdout)
        r = run("bench", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("is stale", r.stdout)

    def test_triggers_not_run_and_run(self) -> None:
        skill = self.approved_skill()
        write(self.evals_of().parent / "trigger_evals.json", '[{"query": "q", "should_trigger": false}]')
        run("iterate", str(skill), "--no-baseline")
        it = self.root / "demo-skill-workspace" / "iteration-1"
        grade_all(it)
        run("bench", str(skill), "--triggers-reason", "no claude CLI")
        bench = json.loads((it / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual(bench["metadata"]["triggers"], {"status": "not run", "reason": "no claude CLI"})
        self.assertIn("step: done", run("status", str(skill)).stdout)  # not blocking
        write(it / "triggers.json", json.dumps({"results": [{"query": "q", "pass": True}],
                                                 "summary": {"total": 1, "passed": 1, "failed": 0}}))
        run("bench", str(skill))
        bench = json.loads((it / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual(bench["metadata"]["triggers"]["status"], "run")

    def test_run_is_asked_with_its_cost(self) -> None:
        skill = self.approved_skill()
        r = run("status", str(skill))
        self.assertIn("step: run", r.stdout)
        self.assertIn("ask the user before starting it", r.stdout)
        self.assertIn("`run` ★ sample: 4 sub-agents (2 of 2 cases × 2 configurations) / `run --all`: 4 / `not now`",
                      r.stdout)
        self.assertFalse((self.root / "demo-skill-workspace" / "iteration-1").exists(), "status starts nothing")

    def test_task_keeps_temp_files_in_run_dir(self) -> None:
        skill = self.approved_skill()
        run("iterate", str(skill), "--no-baseline")
        run_dir = self.root / "demo-skill-workspace" / "iteration-1" / "eval-case-one" / "with_skill" / "run-1"
        task = (run_dir / "task.md").read_text(encoding="utf-8")
        self.assertIn(f"Keep every temporary file (screenshots, scratch scripts) inside {run_dir.resolve().as_posix()}", task)

    def test_timing(self) -> None:
        skill = self.approved_skill()
        self.assertEqual(run("timing", str(skill), "case-one", "--tokens", "5", "--ms", "1500").returncode, 1)
        run("iterate", str(skill))
        r = run("timing", str(skill), "case-one", "--tokens", "65207", "--ms", "54448")
        self.assertEqual(r.returncode, 0, r.stdout)
        path = self.root / "demo-skill-workspace" / "iteration-1" / "eval-case-one" / "with_skill" / "run-1" / "timing.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                         {"total_tokens": 65207, "duration_ms": 54448, "total_duration_seconds": 54.4})
        r = run("timing", str(skill), "no-such-case", "--tokens", "1", "--ms", "1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("does not exist", r.stdout)
        r = run("timing", str(skill), "case-one", "--config", "without_skill", "--tokens", "1", "--ms", "1")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_case_feedback_collected(self) -> None:
        skill = self.approved_skill()
        run("iterate", str(skill), "--no-baseline")
        it = self.root / "demo-skill-workspace" / "iteration-1"
        grade_all(it)
        run("bench", str(skill))
        self.assertIn("## Case feedback\n\nNone.", (it / "benchmark.md").read_text(encoding="utf-8"))
        g = it / "eval-case-two" / "with_skill" / "run-1" / "grading.json"
        data = json.loads(g.read_text(encoding="utf-8"))
        data["eval_feedback"] = {"suggestions": [{"assertion": "x", "reason": "not reachable in one turn: needs approve"}]}
        g.write_text(json.dumps(data), encoding="utf-8")
        run("bench", str(skill))
        md = (it / "benchmark.md").read_text(encoding="utf-8")
        self.assertIn('- case-two / with_skill — on "x": not reachable in one turn: needs approve', md)

    def test_sample_one_per_law_then_failed_and_new(self) -> None:
        skill = self.approved_skill()
        write(self.evals_of(), sampled_evals())
        ws = self.root / "demo-skill-workspace"
        r = run("status", str(skill))
        self.assertIn("sample: 4 sub-agents (2 of 5 cases × 2 configurations) / `run --all`: 10", r.stdout)
        run("iterate", str(skill), "--no-baseline")
        m = json.loads((ws / "iteration-1" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((m["scope"], m["selected"]), ("sample", ["c1", "c3"]))
        self.assertFalse((ws / "iteration-1" / "eval-c2").exists())
        # c3 fails; a new case c6 appears: the next sample reruns c3 and takes c6.
        for name in ("c1", "c3"):
            run_dir = ws / "iteration-1" / f"eval-{name}" / "with_skill" / "run-1"
            ok = name == "c1"
            (run_dir / "grading.json").write_text(json.dumps({
                "expectations": [{"text": "x", "passed": ok, "evidence": "e"}],
                "summary": {"passed": int(ok), "failed": int(not ok), "total": 1, "pass_rate": float(ok)}}),
                encoding="utf-8")
        run("bench", str(skill))
        bench = json.loads((ws / "iteration-1" / "benchmark.json").read_text(encoding="utf-8"))
        self.assertEqual((bench["metadata"]["evals_run"], bench["metadata"]["scope"]), ([1, 3], "sample"))
        data = json.loads(self.evals_of().read_text(encoding="utf-8"))
        data["evals"].append({"id": 6, "name": "c6", "covers": ["b"], "prompt": "p", "expectations": ["x"]})
        write(self.evals_of(), json.dumps(data))
        run("iterate", str(skill), "--no-baseline")
        m = json.loads((ws / "iteration-2" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(m["selected"], ["c1", "c3", "c6"])
        run("iterate", str(skill), "--no-baseline", "--all")
        m = json.loads((ws / "iteration-3" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((m["scope"], len(m["selected"])), ("all", 6))
        # A case whose content changed counts as new for the next sample; a covers edit does not.
        data = json.loads(self.evals_of().read_text(encoding="utf-8"))
        data["evals"][3]["prompt"] = "p, reworded"  # c4
        data["covers"]["a"] = "law a, reworded"
        write(self.evals_of(), json.dumps(data))
        run("iterate", str(skill), "--no-baseline")
        m = json.loads((ws / "iteration-4" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(m["selected"], ["c1", "c3", "c4"])

    def test_done_after_sample_says_so(self) -> None:
        skill = self.approved_skill()
        write(self.evals_of(), sampled_evals())
        run("iterate", str(skill), "--no-baseline")
        grade_all(self.root / "demo-skill-workspace" / "iteration-1")
        run("bench", str(skill))
        self.assertIn("step: done — (sample: 2 of 5 cases; run --all before finalizing)",
                      run("status", str(skill)).stdout)
        run("iterate", str(skill), "--no-baseline", "--all")
        grade_all(self.root / "demo-skill-workspace" / "iteration-2")
        run("bench", str(skill))
        r = run("status", str(skill))
        self.assertIn("step: done — nothing left", r.stdout)

    def test_lock_and_write_cover_the_whole_tree(self) -> None:
        skill = make_skill(self.root)
        run("new", str(skill))
        write(skill / "references" / "guide.md", "guide, edited during the draft\n")
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("changed while skill-design.md is draft", r.stdout)
        write(skill / "references" / "guide.md", "guide\n")
        self.assertEqual(run("check", str(skill)).returncode, 0)
        design = self.design_of()
        fill_placeholders(design)
        set_status(design, "approved")
        self.assertEqual(self.step_of(skill), "write")
        write(skill / "scripts" / "helper.py", "print('a script-only amendment')\n")
        self.assertEqual(self.step_of(skill), "evals")

    def test_legacy_skill_md_baseline(self) -> None:
        skill = make_skill(self.root)
        run("new", str(skill))
        design = self.design_of()
        set_frontmatter_field(design, "baseline", hashlib.sha256((skill / "SKILL.md").read_bytes()).hexdigest())
        self.assertEqual(run("check", str(skill)).returncode, 0)
        with (skill / "SKILL.md").open("a", encoding="utf-8") as f:
            f.write("\nA sneaky edit.\n")
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("changed while skill-design.md is draft", r.stdout)

    def test_reopen(self) -> None:
        skill = self.approved_skill()
        self.assertEqual(run("reopen", str(skill)).returncode, 0)
        text = self.design_of().read_text(encoding="utf-8")
        self.assertIn("status: draft", text)
        self.assertIn("mode: existing", text)
        self.assertIn(f"baseline: {tree_sha256(skill)}", text)
        self.assertIn("# draft | approved", text)
        self.assertEqual(self.step_of(skill), "approval")
        self.assertEqual(run("check", str(skill)).returncode, 0)
        r = run("reopen", str(skill))
        self.assertEqual(r.returncode, 1)
        self.assertIn("only an approved design is reopened", r.stdout)

    # 10
    def test_utf8(self) -> None:
        body = GOOD_SKILL_MD.format(name="demo-skill").replace(
            "Body text.", "Текст на русском → со стрелкой и «кавычками»."
        )
        skill = make_skill(self.root, body=body)
        r = run("new", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = run("check", str(skill))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
