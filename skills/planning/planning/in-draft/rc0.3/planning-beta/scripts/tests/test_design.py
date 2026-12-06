import unittest
from pathlib import Path

from helpers import ProjectCase, fill_slots, read, run, write
from planlib.markdown import parse_frontmatter, set_field
from planlib.prompts import PromptLibrary


def with_route(policy: Path, steps: str, why: str | None = "new components and a changed contract") -> None:
    text = set_field(read(policy), "steps", steps)
    if why is not None:
        text = text.replace("**Why this route:** [one line, required whenever `steps` or `review` is not the default]", f"**Why this route:** {why}")
    write(policy, text)


class DesignCase(ProjectCase):
    def research_with_design(self, steps: str = "[research, design, plan, tasks]") -> Path:
        self.ok("new", "demo")
        plan = Path("plans/plan-demo")
        with_route(plan / "policy.md", steps)
        fill_slots(plan / "research.md")
        self.ok("approve", str(plan), "research")
        return plan

    def approved_design(self, steps: str = "[research, design, plan, tasks]") -> Path:
        plan = self.research_with_design(steps)
        self.ok("design", str(plan))
        fill_slots(plan / "design.md")
        self.ok("approve", str(plan), "design")
        return plan


class DesignStepTest(DesignCase):
    def test_design_is_not_in_the_default_route(self):
        plan = self.approved_research()
        err = self.refused("design", str(plan))
        self.assertIn("does not include the `design` step", err)

    def test_a_design_route_without_a_reason_fails_the_check(self):
        # seed: design-step-opt-in (the script's part)
        self.ok("new", "demo")
        plan = Path("plans/plan-demo")
        with_route(plan / "policy.md", "[research, design, plan, tasks]", why=None)
        code, out, _ = run("check", str(plan))
        self.assertEqual(code, 1)
        self.assertIn("Why this route", out)

    def test_design_draft_is_stamped_and_next_points_at_its_gate(self):
        plan = self.research_with_design()
        out = self.ok("design", str(plan))
        meta, _ = parse_frontmatter(read(plan / "design.md"))
        self.assertEqual((meta["type"], meta["status"]), ("design", "draft"))
        self.assertRegex(str(meta["drafted"]), r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("plan.py help design", out)

    def test_status_names_the_design_step(self):
        plan = self.research_with_design()
        first = self.ok("status", str(plan)).strip().split("\n")[0]
        self.assertIn("· design ·", first)
        self.ok("design", str(plan))
        second = self.ok("status", str(plan)).strip().split("\n")[1]
        self.assertTrue(second.startswith("Design: "), second)

    def test_design_with_slots_left_is_refused(self):
        plan = self.research_with_design()
        self.ok("design", str(plan))
        err = self.refused("approve", str(plan), "design")
        self.assertIn("{{...}}", err)

    def test_a_requirement_missing_from_the_design_is_refused(self):
        # seed: design-covers-reqs (the script's part)
        plan = self.research_with_design()
        self.ok("design", str(plan))
        fill_slots(plan / "design.md", **{"REQ-001 |": "— |"})
        err = self.refused("approve", str(plan), "design")
        self.assertIn("REQ-001", err)

    def test_plan_waits_for_the_design_gate(self):
        plan = self.research_with_design()
        err = self.refused("plan", str(plan))
        self.assertIn("design gate", err)
        self.ok("design", str(plan))
        err = self.refused("plan", str(plan))
        self.assertIn("design gate", err)

    def test_approved_design_opens_the_plan_step(self):
        plan = self.approved_design()
        meta, _ = parse_frontmatter(read(plan / "design.md"))
        self.assertEqual(meta["status"], "approved")
        out = self.ok("plan", str(plan))
        self.assertIn("created", out)

    def test_tasks_without_plan_wait_for_the_design_gate(self):
        plan = self.research_with_design("[research, design, tasks]")
        err = self.refused("task", str(plan), "make", "--satisfies", "REQ-001")
        self.assertIn("design gate", err)
        self.ok("design", str(plan))
        fill_slots(plan / "design.md")
        self.ok("approve", str(plan), "design")
        self.ok("task", str(plan), "make", "--satisfies", "REQ-001")

    def test_a_design_file_outside_the_route_fails_the_check(self):
        plan = self.approved_research()
        write(plan / "design.md", "---\ntype: design\nstatus: draft\ndrafted: 2026-01-01\n---\n")
        code, out, _ = run("check", str(plan))
        self.assertEqual(code, 1)
        self.assertIn("does not include the `design` step", out)

    def test_a_design_approved_by_hand_with_slots_fails_the_check(self):
        plan = self.research_with_design()
        self.ok("design", str(plan))
        design = plan / "design.md"
        write(design, set_field(read(design), "status", "approved"))
        code, out, _ = run("check", str(plan))
        self.assertEqual(code, 1)
        self.assertIn("design.md", out)


class HelpAndLensesTest(ProjectCase):
    def test_help_design_names_its_gate(self):
        out = self.ok("help", "design")
        self.assertIn("plan.py approve <plan-dir> design", out)
        self.assertIn("Revising:", out)

    def test_review_lenses_are_listed_and_valid(self):
        # seed: review-lenses-separate (the script's part)
        names = {p.name for p in PromptLibrary().all()}
        self.assertTrue({"review-quality", "review-security", "review-conformance"} <= names, names)
        self.assertEqual(PromptLibrary().validate(), [])
        out = self.ok("prompt", "list")
        self.assertIn("prompts/review-security.md", out)


if __name__ == "__main__":
    unittest.main()
