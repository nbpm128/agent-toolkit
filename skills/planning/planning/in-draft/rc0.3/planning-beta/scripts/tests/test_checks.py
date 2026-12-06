import os
import unittest
from pathlib import Path

from helpers import ProjectCase, read, run, write
from planlib.markdown import set_field


class StampTest(ProjectCase):
    def test_a_plan_file_written_by_hand_fails_the_check(self):
        # seed: template-bypass
        self.ok("new", "demo")
        research = Path("plans/plan-demo/research.md")
        text = read(research).replace("drafted:", "written:")
        write(research, text)
        code, out, _ = run("check", "plans/plan-demo")
        self.assertEqual(code, 1)
        self.assertIn("drafted:", out)


class FilesTest(ProjectCase):
    def two_tasks(self) -> Path:
        plan = self.approved_plan(extra_rows=["| task_002 | second | REQ-001 | task_001 |"])
        self.written_task(plan, "task_001", "make", [("Create", "src/new_mod.py")])
        self.written_task(plan, "task_002", "use", [("Modify", "src/new_mod.py")])
        return plan

    def test_a_future_path_does_not_fail_the_check(self):
        # seed: files-check-on-future-paths
        plan = self.two_tasks()
        self.ok("check", str(plan))

    def test_a_done_task_whose_created_file_is_gone_fails(self):
        plan = self.two_tasks()
        task = plan / "tasks/task_001_make/task.md"
        write(Path("src/new_mod.py"), "x = 1\n")
        self.ok("start", str(plan), "task_001")
        self.add_evidence(task)
        self.ok("done", str(plan), "task_001")
        os.remove("src/new_mod.py")
        code, out, _ = run("check", str(plan))
        self.assertEqual(code, 1)
        self.assertIn("create src/new_mod.py, which does not exist", out)

    def test_a_done_delete_whose_file_still_exists_fails(self):
        plan = self.approved_plan()
        task = self.written_task(plan, "task_001", "remove", [("Delete", "old.py")])
        write(Path("old.py"), "")
        self.ok("start", str(plan), "task_001")
        self.add_evidence(task)
        err = self.refused("done", str(plan), "task_001")
        self.assertIn("still exists", err)

    def test_paths_resolve_from_the_plan_root_not_the_current_folder(self):
        plan = self.two_tasks()
        write(Path("src/new_mod.py"), "x = 1\n")
        task = plan / "tasks/task_001_make/task.md"
        self.ok("start", str(plan), "task_001")
        self.add_evidence(task)
        self.ok("done", str(plan), "task_001")
        os.chdir(self.root / "src")
        self.ok("check", str(self.root / plan))


class ManualStatusTest(ProjectCase):
    def test_a_done_set_by_hand_is_still_checked_on_the_next_check(self):
        plan = self.approved_plan()
        task = self.written_task(plan, "task_001", "make", [("Create", "src/a.py")])
        write(task, set_field(read(task), "status", "done"))
        self.ok("sync", str(plan))
        code, out, _ = run("check", str(plan))
        self.assertEqual(code, 1)
        self.assertIn("Verified", out)
        self.assertIn("src/a.py", out)


class ColdReadTest(ProjectCase):
    def test_a_pointer_at_the_conversation_fails_the_check(self):
        plan = self.approved_plan()
        task = self.written_task(plan, "task_001", "make", [("Create", "src/a.py")])
        write(task, read(task).replace("## Files", "As we discussed, write CSV.\n\n## Files", 1))
        code, out, _ = run("check", str(plan))
        self.assertEqual(code, 1)
        self.assertIn("as we discussed", out)


if __name__ == "__main__":
    unittest.main()
