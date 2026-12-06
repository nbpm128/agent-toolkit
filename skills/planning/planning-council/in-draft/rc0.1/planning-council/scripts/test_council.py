#!/usr/bin/env python3
"""Acceptance tests for council.py. Run: python scripts/test_council.py -v"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

COUNCIL_PY = Path(__file__).resolve().parent / "council.py"
PLAN_PY = COUNCIL_PY.parents[2] / "planning-alpha" / "scripts" / "plan.py"
ROLES = ("architect", "skeptic", "implementer")


def run(*args: str, script: Path = COUNCIL_PY) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_plan(root: Path, plan: bool = False, task: bool = False) -> Path:
    folder = root / "plans" / "plan-t"
    write(folder / "policy.md", "")
    if plan:
        write(folder / "plan.md", "")
    if task:
        write(folder / "tasks" / "task_001_x" / "task.md", "")
    return folder


def write_brief(session: Path, questions: dict[str, str], roles=ROLES, rounds: int = 3, notes: str = "None.") -> None:
    blocks = []
    for q, letters in questions.items():
        options = "\n".join(f"- {letter} option {letter.lower()} — consequence" for letter in letters)
        blocks.append(f"**{q} — title**\nwhy it is open\n\n{options}")
    write(
        session / "brief.md",
        "---\ntype: council-brief\nstage: research\n"
        f"roles: [{', '.join(roles)}]\nrounds: {rounds}\nopened: 2026-10-17\n---\n\n"
        "# Council brief\n\n## Context\n\nNothing.\n\n## Questions\n\n"
        + "\n\n".join(blocks)
        + f"\n\n## Out of bounds\n\nNone.\n\n## Moderator notes\n\n{notes}\n",
    )


def write_position(
    session: Path,
    n: int,
    role: str,
    choices: dict[str, str],
    new_options: str = "None.",
    new_questions: str = "None.",
    would_invent: str = "None.",
) -> None:
    rows = "\n".join(f"| {q} | {c} | high | because |" for q, c in choices.items())
    write(
        session / f"round-{n}" / f"{role}.md",
        f"---\ntype: council-position\nrole: {role}\nround: {n}\n---\n\n# {role} — round {n}\n\n"
        "## Findings\n\nNone.\n\n## Positions\n\n"
        f"| Q | Choice | Confidence | Argument |\n|---|---|---|---|\n{rows}\n\n"
        f"## New options\n\n{new_options}\n\n## New questions\n\n{new_questions}\n\n"
        f"## Would invent\n\n{would_invent}\n",
    )


SLOT_ROW = re.compile(r"^\| \{\{Q1\}\}.*\n", flags=re.M)


def fill_synthesis(text: str, sources: dict[str, str], actions: str = "None.") -> str:
    """Fill the synthesis template's slots: one Resolutions row per question, Dissent, Moderator actions."""
    rows = "".join(f"| {q} | decision | {src} | research.md |\n" for q, src in sources.items())
    text, n = SLOT_ROW.subn(lambda _: rows, text)
    if n != 1 or "{{dissent}}" not in text or "{{moderator actions}}" not in text:
        raise AssertionError("assets/synthesis.template.md changed its slots; update fill_synthesis")
    return text.replace("{{dissent}}", "None.").replace("{{moderator actions}}", actions)


def close_ready(session: Path, sources: dict[str, str], actions: str = "None.") -> None:
    """Make the synthesis `tally` wrote closable."""
    path = session / "synthesis.md"
    path.write_text(fill_synthesis(path.read_text(encoding="utf-8"), sources, actions), encoding="utf-8")


def write_synthesis(session: Path, status: str, sources: dict[str, str]) -> None:
    """A synthesis made from the template by hand, for check tests that `close` would refuse to produce."""
    template = (COUNCIL_PY.parents[1] / "assets" / "synthesis.template.md").read_text(encoding="utf-8")
    text = template.replace("{{stage}}", "research").replace("{{date}}", "2026-10-17").replace("{{tally}}", "none")
    text = re.sub(r"^status: \S+", f"status: {status}", text, count=1, flags=re.M)
    write(session / "synthesis.md", fill_synthesis(text, sources))


class CouncilPyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ------------------------------------------------------------------ helpers

    def refused(self, r: subprocess.CompletedProcess, fragment: str, stream: str = "stderr") -> None:
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(fragment, getattr(r, stream), f"{stream} was: {getattr(r, stream)!r}")
        if stream == "stderr":
            self.assertTrue(r.stderr.startswith("error: "), f"stderr was: {r.stderr!r}")

    def session(self, questions: dict[str, str] | None = None, rounds: int = 3) -> Path:
        """A plan with an opened research session and a filled brief."""
        plan = make_plan(self.root)
        r = run("open", str(plan), "research")
        self.assertEqual(r.returncode, 0, r.stderr)
        session = plan / "council" / "01-research"
        write_brief(session, questions or {"Q1": "AB"}, rounds=rounds)
        return session

    def forced_round(self, session: Path, n: int, choices_by_role: dict[str, dict[str, str]], **extra) -> None:
        """Scaffold round n past the guard (`--force`) and write each role's position."""
        r = run("round", str(session), "--force")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for role, choices in choices_by_role.items():
            write_position(session, n, role, choices, **extra.get(role, {}))

    def all_roles(self, choices: dict[str, str]) -> dict[str, dict[str, str]]:
        return {role: choices for role in ROLES}

    # ------------------------------------------------------------------ open

    def test_01_open_ok(self) -> None:
        plan = make_plan(self.root)
        r = run("open", str(plan), "research")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("open:", r.stdout)
        brief = (plan / "council" / "01-research" / "brief.md").read_text(encoding="utf-8")
        self.assertIn("roles: [architect, skeptic, implementer]", brief)
        self.assertIn("rounds: 3", brief)
        self.assertIn("{{", brief)

    def test_02_open_no_policy(self) -> None:
        (self.root / "plans" / "plan-t").mkdir(parents=True)
        self.refused(run("open", str(self.root / "plans" / "plan-t"), "research"), "is not a plan folder")

    def test_03_open_bad_stage(self) -> None:
        self.refused(run("open", str(make_plan(self.root)), "bogus"), "stage must be")

    def test_04_open_plan_without_plan_md(self) -> None:
        self.refused(run("open", str(make_plan(self.root)), "plan"), "no plan.md yet")
        r = run("open", str(make_plan(self.root, plan=True)), "plan")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_05_open_task_not_written(self) -> None:
        self.refused(run("open", str(make_plan(self.root)), "task_001"), "is not written")

    def test_06_open_one_role(self) -> None:
        self.refused(run("open", str(make_plan(self.root)), "research", "--roles", "solo"), "need two or more")

    def test_07_open_second_open_session(self) -> None:
        plan = make_plan(self.root)
        self.assertEqual(run("open", str(plan), "research").returncode, 0)
        self.refused(run("open", str(plan), "research"), "is still open")

    def test_08_open_roles_and_rounds_land_in_brief(self) -> None:
        plan = make_plan(self.root, task=True)
        r = run("open", str(plan), "task_001", "--roles", "a,b", "--rounds", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        brief = (plan / "council" / "01-task_001" / "brief.md").read_text(encoding="utf-8")
        self.assertIn("roles: [a, b]", brief)
        self.assertIn("rounds: 2", brief)

    # ------------------------------------------------------------------ round

    def test_09_round_no_brief(self) -> None:
        session = self.root / "plans" / "plan-t" / "council" / "01-research"
        session.mkdir(parents=True)
        self.refused(run("round", str(session)), "no brief.md")

    def test_10_round_closed_session(self) -> None:
        session = self.session()
        write_synthesis(session, "closed", {"Q1": "user 2026-10-17 1A"})
        self.refused(run("round", str(session)), "session is closed")

    def test_11_round_placeholders(self) -> None:
        plan = make_plan(self.root)
        run("open", str(plan), "research")
        self.refused(run("round", str(plan / "council" / "01-research")), "still has")

    def test_12_round_no_question(self) -> None:
        session = self.session()
        write_brief(session, {})
        self.refused(run("round", str(session)), "has no **Qn")

    def test_13_round_one_option(self) -> None:
        session = self.session({"Q1": "A"})
        self.refused(run("round", str(session)), "two or more options")

    def test_14_round_incomplete_previous(self) -> None:
        session = self.session()
        self.assertEqual(run("round", str(session)).returncode, 0)
        write_position(session, 1, "architect", {"Q1": "A"})
        self.refused(run("round", str(session)), "is not complete")

    def test_15_round_new_option_guard(self) -> None:
        session = self.session()
        self.forced_round(
            session, 1, self.all_roles({"Q1": "A"}),
            skeptic={"new_options": "- Q1 C a third way — consequence"},
        )
        r = run("round", str(session))
        self.refused(r, "Before the next round", stream="stdout")
        self.assertIn("skeptic proposed Q1 C", r.stdout)
        self.assertFalse((session / "round-2").exists())
        write_brief(session, {"Q1": "ABC"})
        r = run("round", str(session))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((session / "round-2").exists())

    def test_16_round_new_question_guard_after_added(self) -> None:
        # A New question cannot be matched to the brief as free text, so adding it is not enough:
        # the next round waits for a `Round 1 → 2:` block in Moderator notes.
        session = self.session()
        self.forced_round(
            session, 1, self.all_roles({"Q1": "A"}),
            implementer={"new_questions": "- Q2 — which fixture to use"},
        )
        write_brief(session, {"Q1": "AB", "Q2": "AB"})
        r = run("round", str(session))
        self.refused(r, "Before the next round", stream="stdout")
        self.assertIn("implementer raised 1 new question(s)", r.stdout)
        write_brief(session, {"Q1": "AB", "Q2": "AB"}, notes="Round 1 -> 2: added Q2 (implementer).")
        r = run("round", str(session))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((session / "forced.txt").exists())

    def test_17_round_force_passes_guard(self) -> None:
        session = self.session()
        self.forced_round(
            session, 1, self.all_roles({"Q1": "A"}),
            skeptic={"new_options": "- Q1 C a third way — consequence"},
        )
        r = run("round", str(session), "--force")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((session / "round-2" / "skeptic.md").exists())
        self.assertEqual((session / "forced.txt").read_text(encoding="utf-8"), "round 2\n")
        for role in ROLES:
            write_position(session, 2, role, {"Q1": "A"})
        run("tally", str(session))
        close_ready(session, {"Q1": "council round 2"})
        r = run("close", str(session))
        self.refused(r, "not closed:", stream="stdout")
        self.assertIn("does not name 'round 2 forced'", r.stdout)
        path = session / "synthesis.md"
        path.write_text(path.read_text(encoding="utf-8").rstrip()
                        + "\n- round 2 forced: the skeptic's Q1 C was left out on purpose.\n", encoding="utf-8")
        r = run("close", str(session))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_18_round_rounds_exhausted(self) -> None:
        session = self.session(rounds=1)
        self.forced_round(session, 1, self.all_roles({"Q1": "A"}))
        self.refused(run("round", str(session)), "rounds used")

    def test_19_round_ok_creates_files_and_prompts(self) -> None:
        session = self.session()
        r = run("round", str(session))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("round 1/3", r.stdout)
        for role in ROLES:
            self.assertTrue((session / "round-1" / f"{role}.md").exists())
            self.assertIn(f"--- {role} ---", r.stdout)
            self.assertIn(f"round-1/{role}.md", r.stdout)

    # ------------------------------------------------------------------ tally

    def test_20_tally_no_round(self) -> None:
        self.refused(run("tally", str(self.session())), "no round yet")

    def test_21_tally_incomplete(self) -> None:
        session = self.session()
        run("round", str(session))
        write_position(session, 1, "architect", {"Q1": "A"})
        self.refused(run("tally", str(session)), "is not complete")

    def test_22_tally_choice_outside_options(self) -> None:
        session = self.session()
        self.forced_round(session, 1, self.all_roles({"Q1": "Z"}))
        self.refused(run("tally", str(session)), "cannot count")

    def test_23_tally_all_agree_exit_0(self) -> None:
        session = self.session()
        self.forced_round(session, 1, self.all_roles({"Q1": "B"}))
        r = run("tally", str(session))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("agreed B", r.stdout)
        self.assertIn("agreed B", (session / "synthesis.md").read_text(encoding="utf-8"))
        self.forced_round(session, 2, {"architect": {"Q1": "A"}, "skeptic": {"Q1": "B"}, "implementer": {"Q1": "B"}})
        run("tally", str(session))
        synthesis = (session / "synthesis.md").read_text(encoding="utf-8")
        self.assertIn("Round 2/3", synthesis)
        self.assertNotIn("Round 1/3", synthesis)
        self.assertEqual(synthesis.count("<!-- BEGIN GENERATED"), 1)

    def test_24_tally_split_round_left_exit_3(self) -> None:
        session = self.session()
        self.forced_round(session, 1, {"architect": {"Q1": "A"}, "skeptic": {"Q1": "B"}, "implementer": {"Q1": "A"}})
        r = run("tally", str(session))
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("| Q1 | split |", r.stdout)
        self.assertIn("next: council.py round", r.stdout)

    def test_25_tally_split_no_round_exit_4(self) -> None:
        session = self.session(rounds=1)
        self.forced_round(session, 1, {"architect": {"Q1": "A"}, "skeptic": {"Q1": "B"}, "implementer": {"Q1": "A"}})
        r = run("tally", str(session))
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("next: escalate to the user", r.stdout)

    def test_26_tally_would_invent_blocks_agreement(self) -> None:
        session = self.session()
        self.forced_round(
            session, 1, self.all_roles({"Q1": "A"}),
            implementer={"would_invent": "- the restore method"},
        )
        r = run("tally", str(session))
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("| Q1 | agreed A |", r.stdout)
        self.assertIn("the restore method", r.stdout)
        last = self.root / "last"
        last.mkdir()
        plan = make_plan(last)
        run("open", str(plan), "research")
        session = plan / "council" / "01-research"
        write_brief(session, {"Q1": "AB"}, rounds=1)
        self.forced_round(session, 1, self.all_roles({"Q1": "A"}), implementer={"would_invent": "- the restore method"})
        r = run("tally", str(session))
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("escalate to the user", r.stdout)

    def test_27_tally_unanimous_new_option_is_split(self) -> None:
        session = self.session()
        self.forced_round(
            session, 1, self.all_roles({"Q1": "C"}),
            **{role: {"new_options": f"- Q1 C {role}'s own idea — consequence"} for role in ROLES},
        )
        r = run("tally", str(session))
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("| Q1 | split |", r.stdout)

    def test_28_tally_slot_in_backticks_not_unfilled(self) -> None:
        session = self.session()
        self.forced_round(
            session, 1, self.all_roles({"Q1": "A"}),
            architect={"new_questions": "- should the fixture replace `{{dissent}}`?"},
            skeptic={"new_questions": "- a quoted slot in a fence:\n\n```\n| {{Q1}} | {{decision}} |\n```"},
        )
        r = run("tally", str(session))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    # ------------------------------------------------------------------ close

    def test_29_close_no_synthesis(self) -> None:
        self.refused(run("close", str(self.session())), "no synthesis.md")

    def test_30_close_unfilled_synthesis(self) -> None:
        session = self.session()
        self.forced_round(session, 1, self.all_roles({"Q1": "A"}))
        run("tally", str(session))
        r = run("close", str(session))
        self.refused(r, "not closed:", stream="stdout")
        self.assertIn("closed with", r.stdout)
        self.assertIn("status: open", (session / "synthesis.md").read_text(encoding="utf-8"))

    def test_31_close_council_source_on_split(self) -> None:
        session = self.session(rounds=1)
        self.forced_round(session, 1, {"architect": {"Q1": "A"}, "skeptic": {"Q1": "B"}, "implementer": {"Q1": "A"}})
        run("tally", str(session))
        close_ready(session, {"Q1": "council round 1"})
        r = run("close", str(session))
        self.refused(r, "not closed:", stream="stdout")
        self.assertIn("only the user can settle it", r.stdout)

    def test_32_close_missing_resolution_row(self) -> None:
        session = self.session({"Q1": "AB", "Q2": "AB"})
        self.forced_round(session, 1, self.all_roles({"Q1": "A", "Q2": "B"}))
        run("tally", str(session))
        close_ready(session, {"Q1": "council round 1"})
        r = run("close", str(session))
        self.refused(r, "not closed:", stream="stdout")
        self.assertIn("closed without a Resolutions row for Q2", r.stdout)

    def test_33_close_ok_user_source(self) -> None:
        session = self.session(rounds=1)
        self.forced_round(session, 1, {"architect": {"Q1": "A"}, "skeptic": {"Q1": "B"}, "implementer": {"Q1": "A"}})
        run("tally", str(session))
        close_ready(session, {"Q1": "user 2026-10-17 1A"})
        r = run("close", str(session))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("closed:", r.stdout)
        self.assertIn("status: closed", (session / "synthesis.md").read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ check, status, cli

    def test_34_check_earlier_round_may_lack_later_question(self) -> None:
        session = self.session()
        self.forced_round(session, 1, self.all_roles({"Q1": "A"}))
        write_brief(session, {"Q1": "AB", "Q2": "AB"})
        self.forced_round(session, 2, self.all_roles({"Q1": "A", "Q2": "B"}))
        r = run("check", str(session.parent.parent))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("OK: 1 council session(s) consistent", r.stdout)
        write_position(session, 2, "skeptic", {"Q1": "A"})
        r = run("check", str(session.parent.parent))
        self.refused(r, "problem(s)", stream="stdout")
        self.assertIn("round-2/skeptic.md: no position on Q2", r.stdout)

    def test_35_check_bad_source(self) -> None:
        session = self.session()
        self.forced_round(session, 1, self.all_roles({"Q1": "A"}))
        write_synthesis(session, "closed", {"Q1": "the moderator"})
        r = run("check", str(session.parent.parent))
        self.refused(r, "problem(s)", stream="stdout")
        self.assertIn("must start with council or user", r.stdout)
        self.assertNotIn("Moderator actions", r.stdout)
        path = session / "synthesis.md"
        path.write_text(path.read_text(encoding="utf-8").split("## Moderator actions")[0], encoding="utf-8")
        r = run("check", str(session.parent.parent))
        self.assertIn("closed without a ## Moderator actions section", r.stdout)

    def test_36_check_bad_status(self) -> None:
        session = self.session()
        self.forced_round(session, 1, self.all_roles({"Q1": "A"}))
        write_synthesis(session, "maybe", {"Q1": "council round 1"})
        r = run("check", str(session.parent.parent))
        self.refused(r, "problem(s)", stream="stdout")
        self.assertIn("allowed: open, closed", r.stdout)

    def test_37_status_lines(self) -> None:
        plan = make_plan(self.root)
        r = run("status", str(plan))
        self.assertEqual(r.returncode, 0)
        self.assertIn("council: no sessions", r.stdout)
        session = self.session()
        self.assertRegex(run("status", str(plan)).stdout, r"01-research\s+ready for round 1")
        write_synthesis(session, "closed", {"Q1": "user 2026-10-17 1A"})
        r = run("status", str(plan))
        self.assertEqual(r.returncode, 0)
        self.assertRegex(r.stdout, r"01-research\s+closed")

    def test_38_usage_error_exit_2(self) -> None:
        r = run("tally")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("usage:", r.stderr)

    def test_39_smoke_with_planning_alpha(self) -> None:
        # Depends on planning-alpha beside this skill: its plan.py must lay out a plan folder that
        # council.py accepts. Fails loudly if planning-alpha renames what council.py reads.
        # (A comment, not a docstring: `-v` would print a docstring in place of the test name.)
        r = run("new", "t", "--root", str(self.root / "plans"), script=PLAN_PY)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = run("open", str(self.root / "plans" / "plan-t"), "research")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
