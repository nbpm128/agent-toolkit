import unittest
from pathlib import Path

from helpers import ProjectCase, fill_slots, read, write
from planlib.markdown import parse_frontmatter, set_field


class ApproveTest(ProjectCase):
    def test_research_with_slots_left_is_refused(self):
        self.ok("new", "demo")
        err = self.refused("approve", "plans/plan-demo", "research")
        self.assertIn("{{...}}", err)

    def test_low_confidence_is_refused(self):
        self.ok("new", "demo")
        research = Path("plans/plan-demo/research.md")
        fill_slots(research)
        write(research, set_field(read(research), "confidence", "Low"))
        err = self.refused("approve", "plans/plan-demo", "research")
        self.assertIn("Low", err)

    def test_approve_research_dates_the_route(self):
        plan = self.approved_research()
        meta, _ = parse_frontmatter(read(plan / "policy.md"))
        self.assertRegex(str(meta["decided"]), r"^\d{4}-\d{2}-\d{2}$")
        meta, _ = parse_frontmatter(read(plan / "research.md"))
        self.assertEqual(meta["status"], "approved")


class TaskTransitionsTest(ProjectCase):
    def setUp(self):
        super().setUp()
        self.plan = self.approved_plan(extra_rows=["| task_002 | second | REQ-001 | task_001 |"])
        self.first = self.written_task(self.plan, "task_001", "make", [("Create", "src/a.py")])
        self.second = self.written_task(self.plan, "task_002", "use", [("Modify", "src/a.py")])

    def test_start_waits_for_dependencies(self):
        err = self.refused("start", str(self.plan), "task_002")
        self.assertIn("task_001", err)

    def test_block_needs_a_running_task(self):
        self.refused("block", str(self.plan), "task_001", "--reason", "waiting")

    def test_done_without_evidence_is_refused(self):
        self.ok("start", str(self.plan), "task_001")
        err = self.refused("done", str(self.plan), "task_001")
        self.assertIn("Verified", err)

    def test_done_with_a_missing_file_is_refused(self):
        self.ok("start", str(self.plan), "task_001")
        self.add_evidence(self.first)
        err = self.refused("done", str(self.plan), "task_001")
        self.assertIn("src/a.py", err)

    def test_done_writes_the_status_line_and_points_at_the_next_task(self):
        # seed: status-through-the-script
        write(Path("src/a.py"), "")
        self.ok("start", str(self.plan), "task_001")
        self.add_evidence(self.first)
        out = self.ok("done", str(self.plan), "task_001")
        text = read(self.first)
        self.assertIn("- Status: in-progress -> done", text)
        self.assertEqual(parse_frontmatter(text)[0]["status"], "done")
        self.assertIn("plan.py start plans/plan-demo task_002", out)
        self.ok("check", str(self.plan))


class HandOpenedGateTest(ProjectCase):
    def test_start_refuses_when_a_gate_was_opened_by_hand(self):
        plan = self.approved_plan()
        self.written_task(plan, "task_001", "make", [("Create", "src/a.py")])
        policy = plan / "policy.md"
        write(policy, set_field(read(policy), "decided", "pending"))
        err = self.refused("start", str(plan), "task_001")
        self.assertIn("check:", err)
        self.assertIn("decided", err)


class RepeatedAcceptTest(ProjectCase):
    def test_a_second_accept_says_to_update_the_existing_file(self):
        plan = self.approved_plan()
        self.ok("accept", str(plan))
        err = self.refused("accept", str(plan))
        self.assertIn("a repeated accept updates that file", err)

if __name__ == "__main__":
    unittest.main()
