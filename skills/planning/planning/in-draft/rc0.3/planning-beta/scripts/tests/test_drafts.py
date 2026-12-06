import unittest
from pathlib import Path

from helpers import ProjectCase, read
from planlib.drafts import Templates
from planlib.markdown import parse_frontmatter
from planlib.model import Refused


class DraftsTest(ProjectCase):
    def test_new_creates_stamped_drafts_and_says_what_next(self):
        out = self.ok("new", "demo")
        for name in ("policy.md", "research.md"):
            meta, _ = parse_frontmatter(read(Path("plans/plan-demo") / name))
            self.assertRegex(str(meta.get("drafted")), r"^\d{4}-\d{2}-\d{2}$", name)
        self.assertIn("next: plan-demo", out)
        self.assertIn("plan.py help research", out)

    def test_task_file_is_stamped(self):
        plan = self.approved_plan()
        task = self.written_task(plan, "task_001", "first", [("Create", "src/a.py")])
        meta, _ = parse_frontmatter(read(task))
        self.assertIn("drafted", meta)

    def test_a_missing_template_names_its_path(self):
        with self.assertRaises(Refused) as ctx:
            Templates(self.root / "nowhere").fill("policy.template.md")
        self.assertIn("nowhere", str(ctx.exception))

    def test_task_before_the_plan_is_approved_is_refused(self):
        plan = self.approved_research()
        self.ok("plan", str(plan))
        err = self.refused("task", str(plan), "first", "--row", "task_001")
        self.assertIn("plan.md", err)


if __name__ == "__main__":
    unittest.main()
