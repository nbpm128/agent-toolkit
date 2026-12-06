import unittest

import helpers  # noqa: F401  (puts scripts/ on the path)
from planlib.markdown import append_to_section, parse_frontmatter, set_field


DOC = "---\nstatus: draft   # draft | approved\nitems: [a, b]\nnote: '# kept'\n---\n\n# T\n\n## Log\n\n- one\n\n## Next\n"


class FrontmatterTest(unittest.TestCase):
    def test_comments_are_dropped_and_lists_parsed(self):
        meta, body = parse_frontmatter(DOC)
        self.assertEqual(meta["status"], "draft")
        self.assertEqual(meta["items"], ["a", "b"])
        self.assertEqual(meta["note"], "# kept")
        self.assertTrue(body.startswith("# T"))

    def test_set_field_keeps_the_comment(self):
        text = set_field(DOC, "status", "approved")
        self.assertRegex(text, r"status: approved\s+# draft \| approved")

    def test_set_field_on_a_missing_key_raises(self):
        with self.assertRaises(ValueError):
            set_field(DOC, "absent", "x")


class AppendTest(unittest.TestCase):
    def test_append_lands_at_the_end_of_its_section(self):
        text = append_to_section(DOC, "Log", ["- two"])
        self.assertLess(text.index("- two"), text.index("## Next"))
        self.assertGreater(text.index("- two"), text.index("- one"))

    def test_append_to_a_missing_section_raises(self):
        with self.assertRaises(ValueError):
            append_to_section(DOC, "Absent", ["x"])


if __name__ == "__main__":
    unittest.main()
