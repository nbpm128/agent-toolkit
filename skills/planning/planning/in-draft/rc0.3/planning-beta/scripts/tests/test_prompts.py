import unittest

from helpers import ProjectCase, run, write
from planlib.prompts import PromptLibrary


class LibraryTest(ProjectCase):
    def test_list_prints_name_path_and_description(self):
        out = self.ok("prompt", "list")
        self.assertIn("self-contained-output", out)
        self.assertIn("prompts/self-contained-output.md", out)
        self.assertIn("plans/", out)  # the description says when it applies

    def test_show_prints_the_prompt(self):
        out = self.ok("prompt", "show", "self-contained-output")
        self.assertIn("name: self-contained-output", out)

    def test_show_of_an_unknown_prompt_is_refused(self):
        err = self.refused("prompt", "show", "nope")
        self.assertIn("self-contained-output", err)

    def test_a_new_prompt_needs_no_other_change(self):
        folder = self.root / "lib"
        write(folder / "ticket-style.md", "---\nname: ticket-style\ndescription: When filing a ticket.\n---\n\nBody\n")
        names = [p.name for p in PromptLibrary(folder).all()]
        self.assertEqual(names, ["ticket-style"])

    def test_validate_reports_a_name_that_is_not_the_file_name(self):
        folder = self.root / "lib"
        write(folder / "a.md", "---\nname: b\ndescription: x\n---\n")
        self.assertTrue(any("must equal the file name" in w for w in PromptLibrary(folder).validate()))

    def test_the_shipped_library_is_valid(self):
        self.assertEqual(PromptLibrary().validate(), [])


class HandoffTest(ProjectCase):
    def test_the_reminder_goes_to_the_handing_agent_not_into_the_package(self):
        # seed: prompt-paths-to-sub-agent (the script's part)
        plan = self.approved_plan()
        self.written_task(plan, "task_001", "make", [("Create", "src/a.py")])
        code, out, err = run("handoff", str(plan), "task_001")
        self.assertEqual(code, 0)
        self.assertIn("# Handoff — task_001_make", out)
        self.assertNotIn("prompt list", out)
        self.assertIn("prompt list", err)


if __name__ == "__main__":
    unittest.main()
