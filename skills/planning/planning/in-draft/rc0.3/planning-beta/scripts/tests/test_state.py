import unittest
from pathlib import Path

from helpers import ProjectCase, fill_slots, read, write
from planlib.markdown import set_field


class NestedNextTest(ProjectCase):
    def test_closing_a_nested_plan_points_next_at_the_parent_task(self):
        # seed: next-from-nested
        plan = self.approved_plan("top")
        self.written_task(plan, "task_001", "parent", [("Create", "src/a.py")])
        task_dir = plan / "tasks" / "task_001_parent"
        out = self.ok("new", "sub", "--in", str(task_dir))
        self.assertIn("plan-top › task_001 › plan-001-sub", out)

        sub = task_dir / "plan-001-sub"
        policy = sub / "policy.md"
        text = set_field(read(policy), "steps", "[research]")
        hint = "**Why this route:** [one line, required whenever `steps` or `review` is not the default]"
        self.assertIn(hint, text)
        write(policy, text.replace(hint, "**Why this route:** a question to settle; no code follows from it"))
        fill_slots(sub / "research.md")
        out = self.ok("approve", str(sub), "research")
        self.assertIn("next: plan-top", out)
        self.assertIn("plan.py start plans/plan-top task_001", out)

    def test_status_walks_down_into_the_nested_plan(self):
        plan = self.approved_plan("top")
        self.written_task(plan, "task_001", "parent", [("Create", "src/a.py")])
        self.ok("new", "sub", "--in", str(plan / "tasks" / "task_001_parent"))
        out = self.ok("status", str(plan))
        self.assertTrue(out.startswith("Plan: plan-top › task_001 › plan-001-sub · research"))


class ReadyTest(ProjectCase):
    def test_ready_groups_tasks_that_share_a_file(self):
        plan = self.approved_plan(extra_rows=["| task_002 | second | REQ-001 | — |"])
        self.written_task(plan, "task_001", "one", [("Modify", "src/a.py")])
        self.written_task(plan, "task_002", "two", [("Modify", "src/a.py")])
        out = self.ok("ready", str(plan))
        self.assertIn("one at a time", out)

    def test_header_names_the_next_task_to_write(self):
        plan = self.approved_plan(extra_rows=["| task_002 | Workflow agents | REQ-001 | — |"])
        self.written_task(plan, "task_001", "one", [("Modify", "src/a.py")])
        first = self.ok("status", str(plan)).strip().split("\n")[0]
        self.assertIn("task_001 is written and ready to run", first)
        self.assertIn("· next to write: task_002 (Workflow agents)", first)
        self.written_task(plan, "task_002", "two", [("Modify", "src/b.py")])
        first = self.ok("status", str(plan)).strip().split("\n")[0]
        self.assertNotIn("next to write", first)


if __name__ == "__main__":
    unittest.main()
