"""The command line. Exit codes: 0 done, 1 problems found (check), 2 refused or bad arguments.

Every command that changes state ends with a `next:` line: where work continues, computed from
the top plan down, and the command that continues it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import spec
from .checks import Checker
from .drafts import Drafts
from .model import Plan, Refused, display, find_top
from .prompts import PromptLibrary
from .state import Handoff, Index, Locator, ReadyReport
from .transitions import Approvals, Transitions

# --------------------------------------------------------------------------- step help

STEP_HELP = {
    "flow": """\
The route: research -> design -> plan -> tasks. policy.md `steps` may leave out any step after
research, never change the order; design is in the route only when policy.md names it.

  research  plan.py new <name> -> fill research.md and policy.md -> disclose -> gate -> plan.py approve <plan-dir> research
  design    plan.py design <plan-dir> -> fill design.md -> disclose -> gate -> plan.py approve <plan-dir> design
  plan      plan.py plan <plan-dir> -> fill plan.md -> disclose -> gate -> plan.py approve <plan-dir> plan
  tasks     plan.py ready -> elaborate -> plan.py task -> fill task.md -> plan.py handoff
  run       plan.py start -> the work -> proof in the Progress Log -> plan.py done
  accept    plan.py accept <plan-dir> [scope] -> run each proof here -> write the verdict

plan.py help <step> says what to do in that step; plan.py help interview, how to ask the user.
Every command that changes state ends with `next:`. Prompts for work outside the flow: plan.py prompt list.""",
    "interview": """\
Ask in rounds. A round holds every question whose prerequisites are settled; a question that
depends on an open one waits for the next round. Facts come from tools, never from questions.

**Q1 — <what is being decided>**
<one line on why it is open>

- A <option> — <consequence>
- B ★ <option> — <consequence>
- C <option> — <consequence>

Reply `1A`, `1B` or `1C`, or describe your own.

`proceed` takes every ★; a skipped question takes its own. Recompute the round after each answer.
The interview ends when nothing is left open, for a small request after one round.""",
    "research": """\
Research — what is true, and the route. Nothing outside plans/ is created, changed or deleted.

1. plan.py new <name> (a plan for a task: plan.py new <name> --in <task-folder>). The name is
   kebab-case, 2-4 words.
2. Read the code, documents and commits the request touches.
3. Interview in rounds (plan.py help interview); question 1 is the goal itself, your draft as ★.
4. Weigh two or three approaches, the recommended one first.
5. Fill research.md: the bracketed text in each section says what goes there. Propose the route
   in policy.md — steps and review, and `**Why this route:**` whenever either is not the default.
   Add `design` when how the thing is built deserves its own review before any task: new
   components, a changed boundary or contract, a data flow that crosses services.
6. Disclose: every open unknown and what it blocks, every call made without asking, the proposed
   route. `None.` for an empty list.
7. Offer the gate (SKILL.md, "The gates"). On the user's word `approve`:
   plan.py approve <plan-dir> research

A route of [research] is finished at the approved research.md.""",
    "design": """\
Design — how it is built, reviewed as one picture before any task. Nothing outside plans/ is
created, changed or deleted.

1. plan.py design <plan-dir>
2. Read the code research.md points at, and any prompt that applies (plan.py prompt list).
3. Fill design.md: the bracketed text in each section says what goes there. Diagrams are
   mermaid. A section the change does not need holds `None.` and the reason.
4. Name every REQ of research.md where the design meets it; approve refuses while one is missing.
   A decision weighed between options says which ones and why this one.
5. Disclose, then offer the gate (SKILL.md, "The gates"). On the user's word `approve`:
   plan.py approve <plan-dir> design

research.md is not reopened here: a fact that changes it is announced as `Revising:`. Tasks carry
the decision itself, never a pointer into design.md.""",
    "plan": """\
Plan — the ordered task list. Nothing outside plans/ is created, changed or deleted.

1. plan.py plan <plan-dir>
2. Fill plan.md: the bracketed text in each section says what goes there. Every REQ in
   research.md is carried by at least one row of the Task List. With design in the route, the
   rows follow its components and boundaries.
3. Disclose, then offer the gate (SKILL.md, "The gates"). On the user's word `approve`:
   plan.py approve <plan-dir> plan

Approving the plan authorises the task list, not the tasks.""",
    "tasks": """\
Tasks — elaborated and written one at a time, before they run.

1. plan.py ready <plan-dir>: what can run now, what waits and on what, what is not written. Say
   which go first by their dependencies; where none constrain the order, the user picks.
2. Read references/elaborate.md before the first task of a session.
3. Elaborate: interview what is open, show the implementation preview and the acceptance
   criteria with their proving commands, offer the task decision (SKILL.md, "Tasks").
4. write: plan.py task <plan-dir> <slug> --row task_NNN
   (a route without plan: --satisfies REQ-NNN [--depends-on task_NNN])
   Fill task.md, then read plan.py handoff <plan-dir> task_NNN: whatever you would still say
   aloud goes into the file.
5. split -> tasks: plan.py split <plan-dir> task_NNN <slug>=REQ-NNN[,REQ-NNN] <slug>=... and
   elaborate the first part. split -> plan: write the task, then
   plan.py new <name> --in <task-folder>, and research starts in that plan.
6. drop: plan.py drop <plan-dir> task_NNN
7. Handing a task to another agent: give it the plan.py handoff output and the paths of the
   prompts that apply to the work (plan.py prompt list).""",
    "run": """\
Run — the only step that touches the repository.

1. plan.py start <plan-dir> task_NNN — it refuses while a dependency is unfinished or the
   check fails.
2. Do what the task file says. Outward-facing steps (deploy, publish, delete, spend) get a
   go-ahead at the moment they happen.
3. Before writing anything outside plans/, see plan.py prompt list for a prompt that applies.
4. Read references/verify.md before the first done of a session.
5. Run every acceptance proof here; paste each command and its literal output under
   `- Verified:` in the Progress Log. When the route says review: required, review the change
   (references/review.md before the first review of a session) and add the `- Review:` line.
6. plan.py done <plan-dir> task_NNN — it refuses until Verified and Review are filled, the
   dependencies are finished, the task's Files hold on the disk and the check passes, and then
   writes the status line itself. It sees that the lines are filled, not that the commands ran
   in this session: that part is yours.
   Stuck on something outside the task: plan.py block <plan-dir> task_NNN --reason "...".""",
    "accept": """\
Accept — whether the requirements in scope are really delivered. Asked for, never required.

1. plan.py accept <plan-dir> [all | task_001 | task_001-task_003]
2. Run each requirement's proof in this session, against the code as it stands, and paste each
   command with its output in section 2.
3. Write the verdict. It stays NOT ACCEPTED until every row passes with its output beside it,
   and plan.py check exits 0.""",
}


# --------------------------------------------------------------------------- output


def emit(lines: list[str]) -> None:
    for line in lines:
        print(line)


def emit_next(plan_dir: Path) -> None:
    print(Locator.next_line(plan_dir))


# --------------------------------------------------------------------------- commands


def cmd_new(args) -> int:
    plan_dir, lines = Drafts().new_plan(args.name, args.root, args.in_task, args.title)
    emit(lines)
    emit_next(plan_dir)
    return 0


def cmd_design(args) -> int:
    emit(Drafts().design_doc(Plan(args.plan_dir), args.title))
    emit_next(args.plan_dir)
    return 0


def cmd_plan(args) -> int:
    emit(Drafts().plan_doc(Plan(args.plan_dir), args.title))
    emit_next(args.plan_dir)
    return 0


def cmd_task(args) -> int:
    emit(Drafts().task(Plan(args.plan_dir), args.slug, args.row, args.satisfies, args.depends_on))
    emit_next(args.plan_dir)
    return 0


def cmd_split(args) -> int:
    emit(Drafts().split(Plan(args.plan_dir), args.task, args.parts))
    emit_next(args.plan_dir)
    return 0


def cmd_accept(args) -> int:
    emit(Drafts().acceptance(Plan(args.plan_dir), args.scope))
    emit_next(args.plan_dir)
    return 0


def cmd_approve(args) -> int:
    emit(Approvals(Plan(args.plan_dir)).approve(args.document))
    emit_next(args.plan_dir)
    return 0


def cmd_start(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).start(args.task))
    emit_next(args.plan_dir)
    return 0


def cmd_block(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).block(args.task, args.reason))
    emit_next(args.plan_dir)
    return 0


def cmd_done(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).done(args.task))
    emit_next(args.plan_dir)
    return 0


def cmd_drop(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).drop(args.task))
    emit_next(args.plan_dir)
    return 0


def cmd_status(args) -> int:
    trail, plan, where = Locator.locate(Plan(args.plan_dir))
    emit(Locator.header(plan, trail, where))
    # The header is computed from statuses, which can be edited by hand; say so when the check
    # disagrees. stderr keeps the two header lines on stdout pasteable.
    problems, _ = Checker(Plan(find_top(args.plan_dir))).run()
    if problems:
        print(
            f"warning: plan.py check finds {len(problems)} problem(s) — the header may rest on a status "
            f"set by hand; run plan.py check {display(args.plan_dir)} before going on",
            file=sys.stderr,
        )
    if not args.verbose:
        return 0
    print()
    print(f"plan    : {display(plan.dir)}")
    print(f"route   : steps {plan.steps}, review {plan.review}")
    print(f"research: {plan.research_meta.get('status', 'missing')}, confidence {plan.research_meta.get('confidence', '—')}")
    if "design" in plan.steps:
        print(f"design  : {plan.design_meta.get('status', 'missing')}")
    if "plan" in plan.steps:
        print(f"plan.md : {plan.plan_meta.get('status', 'missing')}, {len(plan.rows)} row(s), {len(plan.unwritten())} not written")
    if plan.tasks:
        print(f"tasks   : {Index.counts(plan.tasks)[12:]}")
        for t in plan.tasks:
            if t.status in ("blocked", "in-progress"):
                last = [ln for ln in t.progress.split("\n") if ln.strip().startswith("-")]
                note = last[-1].strip()[2:] if last else "no Progress Log entry"
                print(f"          {t.name}: {t.status} — {note}")
    for path in plan.acceptances():
        from .markdown import parse_frontmatter, read

        print(f"accept  : {path.name} — {parse_frontmatter(read(path))[0].get('verdict')}")
    print(f"prompts : {len(PromptLibrary().files())} available — plan.py prompt list")
    print(f"step    : {where.step}")
    print(f"          {where.why}")
    return 0


def cmd_ready(args) -> int:
    plan = Plan(args.plan_dir)
    from .drafts import task_gate

    if (reason := task_gate(plan)) is not None:
        print(f"no task can run yet: {reason}")
        return 0
    emit(ReadyReport(plan).render())
    return 0


def cmd_handoff(args) -> int:
    plan = Plan(args.plan_dir)
    task = plan.task(args.task)
    if task is None or not task.path.is_file():
        known = ", ".join(t.name for t in plan.tasks) or "(none)"
        raise Refused(f"no written task {args.task}. Known: {known}")
    print(Handoff.render(plan, task))
    # Addressed to the handing agent, not part of the package: stderr keeps stdout pasteable.
    print(Handoff.reminder(len(PromptLibrary().files())), file=sys.stderr)
    return 0


def cmd_sync(args) -> int:
    plan = Plan(args.plan_dir)
    emit([f"sync: {n}" for n in Index.sync(plan)])
    print(f"sync: {len(plan.tasks)} task(s) -> tasks/{spec.INDEX_FILE}" + (", plan.md section 4" if plan.plan_path.exists() else ""))
    return 0


def cmd_check(args) -> int:
    plan = Plan(args.plan_dir)
    problems, warnings = Checker(plan).run()
    warnings += PromptLibrary().validate()
    for w in warnings:
        print(f"warning: {w}")
    if problems:
        print(f"\n{len(problems)} problem(s) in {display(plan.dir)}:")
        for p in problems:
            print(f"  - {p}")
        return 1
    tail = f" — {Index.counts(plan.tasks)[12:]}" if plan.tasks else ""
    print(f"OK: {display(plan.dir)} is consistent ({len(plan.tasks)} task(s)){tail}")
    return 0


def cmd_help(args) -> int:
    print(STEP_HELP[args.step or "flow"])
    return 0


def cmd_prompt(args) -> int:
    library = PromptLibrary()
    if args.action == "list":
        emit(library.render_list())
        for w in library.validate():
            print(f"warning: {w}", file=sys.stderr)
        return 0
    if not args.name:
        raise Refused("prompt show needs a name — see plan.py prompt list")
    print(library.get(args.name).text.rstrip())
    return 0


# --------------------------------------------------------------------------- parser


NEEDS_PLAN_DIR = {"design", "plan", "task", "split", "accept", "approve", "start", "block", "done", "drop", "status", "ready", "handoff", "sync", "check"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plan.py",
        description="Create, move and check a plan folder and every plan nested in it.",
        epilog="plan.py help [step] says what to do in each step of the flow.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add(name: str, help_text: str, func, plan_dir: bool = True):
        p = sub.add_parser(name, help=help_text, description=help_text)
        if plan_dir:
            p.add_argument("plan_dir", type=Path, help="plans/plan-<name>, or a nested plan folder")
        p.set_defaults(func=func)
        return p

    p = add("new", "create policy.md and research.md for a new plan", cmd_new, plan_dir=False)
    p.add_argument("name", help="kebab-case plan name, 2-4 words")
    p.add_argument("--root", default=spec.DEFAULT_PLANS_DIR, help="where top-level plans live (default: plans); Files paths resolve from the folder above it")
    p.add_argument("--in", dest="in_task", metavar="TASK_DIR", help="create the plan inside this task folder")
    p.add_argument("--title", help="human title for the H1 (default: from the name)")

    p = add("design", "create design.md (after research is approved, when the route has design)", cmd_design)
    p.add_argument("--title")

    p = add("plan", "create plan.md (after research, and design when the route has it, is approved)", cmd_plan)
    p.add_argument("--title")

    p = add("task", "create tasks/task_NNN_<slug>/task.md from a plan.md row", cmd_task)
    p.add_argument("slug", help="kebab-case, 2-4 words")
    p.add_argument("--row", metavar="TASK", help="the plan.md row, e.g. task_003 (required when the route has `plan`)")
    p.add_argument("--satisfies", nargs="+", metavar="REQ", help="REQ ids (required when the route has no `plan`)")
    p.add_argument("--depends-on", nargs="+", metavar="TASK", help="task ids, when the route has no `plan`")

    p = add("split", "replace one task with several sibling tasks", cmd_split)
    p.add_argument("task", help="task_003 or the full folder name")
    p.add_argument("parts", nargs="+", help="slug=REQ-001[,REQ-002] per part, two or more")

    p = add("accept", "create acceptance-<scope>.md for an accept verdict", cmd_accept)
    p.add_argument("scope", nargs="?", default="all", help="all (default), task_001 or task_001-task_003")

    p = add("approve", "approve research.md (and date the route), design.md or plan.md — only on the user's word", cmd_approve)
    p.add_argument("document", choices=spec.APPROVABLE)

    for name, text in (
        ("start", "not-started or blocked -> in-progress, when its dependencies are finished and the check passes"),
        ("done", "in-progress -> done, when Verified/Review are filled, Files hold and the check passes"),
        ("drop", "mark a task (or its unwritten row) dropped"),
    ):
        p = add(name, text, globals()[f"cmd_{name}"])
        p.add_argument("task", help="task_003 or the full folder name")

    p = add("block", "in-progress -> blocked, with the reason in the Progress Log", cmd_block)
    p.add_argument("task")
    p.add_argument("--reason", required=True)

    p = add("status", "where work continues, as the two header lines", cmd_status)
    p.add_argument("--verbose", action="store_true", help="also the route, counts, running and blocked tasks, verdicts")
    add("ready", "what can run now, across this plan and every nested plan", cmd_ready)
    p = add("handoff", "print exactly what an agent carrying out this task is given", cmd_handoff)
    p.add_argument("task", help="task_003 or the full folder name")
    add("sync", "regenerate tasks/_index.md and plan.md section 4", cmd_sync)
    add("check", "read-only; exit 1 if anything is wrong, across the whole tree", cmd_check)

    p = add("help", "what to do in one step of the flow, or the whole flow", cmd_help, plan_dir=False)
    p.add_argument("step", nargs="?", choices=[k for k in STEP_HELP if k != "flow"])

    p = add("prompt", "the prompt library: list it, or show one prompt", cmd_prompt, plan_dir=False)
    p.add_argument("action", choices=["list", "show"])
    p.add_argument("name", nargs="?")
    return parser


def main(argv: list[str] | None = None) -> int:
    # Messages carry `—` and `›`; a console on a legacy code page would mangle them.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    if args.cmd in NEEDS_PLAN_DIR and not args.plan_dir.is_dir():
        print(f"not a directory: {args.plan_dir}", file=sys.stderr)
        return 2
    try:
        return args.func(args)
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        return 2
