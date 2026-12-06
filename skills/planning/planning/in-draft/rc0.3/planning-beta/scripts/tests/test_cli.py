import subprocess
import sys
import unittest
from pathlib import Path

from helpers import SCRIPTS, ProjectCase, run
from planlib.cli import STEP_HELP


class HelpTest(ProjectCase):
    def test_every_step_has_help(self):
        for step in ("research", "design", "plan", "tasks", "run", "accept"):
            out = self.ok("help", step)
            self.assertIn("plan.py", out, step)

    def test_interview_help_carries_the_question_format(self):
        out = self.ok("help", "interview")
        self.assertIn("**Q1 —", out)
        self.assertIn("★", out)
        self.assertIn("proceed", out)

    def test_flow_help_names_every_step(self):
        out = self.ok("help")
        for step in ("research", "design", "plan", "tasks", "run", "accept"):
            self.assertIn(step, out)

    def test_help_points_at_the_references_the_skill_ships(self):
        for ref in ("references/elaborate.md", "references/verify.md", "references/review.md"):
            self.assertTrue((SCRIPTS.parent / ref).is_file(), ref)
            self.assertTrue(any(ref in text for text in STEP_HELP.values()), ref)


class ExitCodeTest(ProjectCase):
    def test_a_missing_plan_dir_exits_2(self):
        code, _, err = run("status", "plans/plan-nope")
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)

    def test_a_read_only_command_prints_no_next_line(self):
        self.ok("new", "demo")
        self.assertNotIn("next:", self.ok("check", "plans/plan-demo"))

    def test_status_is_the_header_alone_unless_verbose(self):
        self.ok("new", "demo")
        short = self.ok("status", "plans/plan-demo").strip().split("\n")
        self.assertEqual(len(short), 2)
        self.assertTrue(short[0].startswith("Plan: plan-demo · research"))
        self.assertIn("route   :", self.ok("status", "plans/plan-demo", "--verbose"))

    def test_the_entry_point_runs_as_a_script(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "plan.py"), "help"],
            capture_output=True, text=True, encoding="utf-8", cwd=str(self.root),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("research", result.stdout)


class StatusWarningTest(ProjectCase):
    def test_status_warns_on_stderr_when_a_status_was_set_by_hand(self):
        self.ok("new", "demo")
        research = Path("plans/plan-demo/research.md")
        text = research.read_text(encoding="utf-8").replace("status: draft", "status: approved", 1)
        research.write_text(text, encoding="utf-8", newline="\n")
        code, out, err = run("status", "plans/plan-demo")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().split("\n")), 2, out)
        self.assertIn("warning: plan.py check finds", err)

    def test_a_clean_plan_has_no_status_warning(self):
        self.ok("new", "demo")
        code, _, err = run("status", "plans/plan-demo")
        self.assertEqual((code, err), (0, ""))


if __name__ == "__main__":
    unittest.main()
