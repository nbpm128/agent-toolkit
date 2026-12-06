"""Computed state: where work continues, what can run now, the handoff.

Nothing here is recited by the agent; every answer is computed from the files.
"""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass
from pathlib import Path

from . import names
from .markdown import Document, filled, parse_frontmatter, read, reopened_on, section
from .model import Plan, Refused, Task, design_links, display, find_top, quoted
from .transitions import Transitions, gate_stage, gate_waits, task_waits


# --------------------------------------------------------------------------- where work continues

def stage_step(stage: str) -> str:
    """The council step a session's stage belongs to, as council.py's stage_step reads it: a task's
    -review and -findings are review, its other stages tasks; accept-<scope>-review is accept;
    design-NNN… design, conventions-<area>… conventions; research… and plan… their own."""
    if stage.startswith("accept-"):
        return "accept"
    if stage.startswith("task_"):
        return "review" if stage.endswith(("-review", "-findings")) else "tasks"
    for step in ("design", "conventions"):
        if stage.startswith(f"{step}-"):
            return step
    return stage.removesuffix("-gate")


# The kinds of a document at its gate: at an auto step `next:` names its gate session too.
DOCUMENT_KINDS = {f"{step}-{state}" for step in ("research", "spec", "design", "conventions", "plan") for state in ("draft", "reopened")}


@dataclass
class Where:
    step: str  # research | design | conventions | plan | tasks | done
    why: str
    kind: str  # a key of names.NEXT_HINTS, or "nested"
    task: Task | None = None
    sub: Plan | None = None  # set when kind == "nested"
    doc: str = ""  # the design decision or conventions file the step waits on, e.g. `design/001-api-layer` or `conventions/naming`

    @property
    def finished(self) -> bool:
        return self.step == "done"


class Locator:
    """The step is the first artifact of the route that is missing or not approved; inside the
    tasks step, the first task that is running, ready, waiting on its own plan, or unwritten."""

    @staticmethod
    def where(plan: Plan) -> Where:
        if not plan.policy_path.exists() or not plan.research_path.exists():
            return Where("research", "research.md or policy.md does not exist yet", "no-research")
        if not plan.research_approved:
            if date := reopened_on(plan.research_meta):
                return Where("research", f"research.md was reopened on {date}: change it, disclose, and put the gate to the user", "research-reopened")
            return Where("research", "research.md is draft: finish it, disclose, and put the gate to the user", "research-draft")
        # A draft spec file holds every later step until it is approved.
        if "spec" in plan.steps:
            state, draft = plan.spec.state()
            if state == "missing":
                return Where("spec", "the route asks for spec files; spec/ holds none yet", "spec-missing")
            if draft is not None:
                ref = plan.spec.ref(draft)
                label = plan.spec.label(ref)
                if state == "reopened":
                    return Where("spec", f"{label} was reopened on {draft.reopened_on}: change it, disclose, and put the gate to the user", "spec-reopened", doc=ref)
                return Where("spec", f"{label} is draft: finish it, disclose, and put the gate to the user", "spec-draft", doc=ref)
        if "design" in plan.steps:
            state, draft = plan.design.state()
            if state == "missing":
                return Where("design", "research is approved and the route asks for design decisions; design/ holds none yet", "design-missing")
            if draft is not None:
                ref = plan.design.ref(draft)
                if state == "reopened":
                    return Where("design", f"{ref}.md was reopened on {draft.reopened_on}: change it, disclose, and put the gate to the user", "design-reopened", doc=ref)
                return Where("design", f"{ref}.md is draft: finish it, disclose, and put the gate to the user", "design-draft", doc=ref)
            if uncovered := plan.design_uncovered:
                return Where("design", f"every decision is approved, but {', '.join(uncovered)} from research.md is named in none", "design-uncovered")
        # Once later work rests on the conventions step, a draft conventions file holds only the tasks that name it.
        if "conventions" in plan.steps and not plan.conventions_settled:
            state, draft = plan.conventions.state()
            if state == "missing":
                return Where("conventions", "the route asks for conventions files; conventions/ holds none yet", "conventions-missing")
            if draft is not None:
                ref = plan.conventions.ref(draft)
                if state == "reopened":
                    return Where("conventions", f"{ref}.md was reopened on {draft.reopened_on}: change it, disclose, and put the gate to the user", "conventions-reopened", doc=ref)
                return Where("conventions", f"{ref}.md is draft: finish it, disclose, and put the gate to the user", "conventions-draft", doc=ref)
        if "plan" in plan.steps and not plan.plan_path.exists():
            return Where("plan", "research is approved and the route asks for plan.md, which does not exist yet", "plan-missing")
        if "plan" in plan.steps and not plan.plan_approved:
            if date := reopened_on(plan.plan_meta):
                return Where("plan", f"plan.md was reopened on {date}: change it, disclose, and put the gate to the user", "plan-reopened")
            return Where("plan", "plan.md is draft: finish the task list and put the gate to the user", "plan-draft")
        if "tasks" not in plan.steps:
            return Where("done", "the route ends here and every step it names is complete", "route-ends")

        unfinished = plan.ordered([t for t in plan.tasks if not t.finished])
        unwritten = plan.unwritten()
        # On a route without plan, a requirement no task carries yet is the next task to write.
        # A P3 left there waits for accept, which may defer it (REQ-009).
        uncarried = [r for r in plan.uncarried_reqs() if r not in plan.deferrable()] if "plan" not in plan.steps else []
        if not unfinished and not unwritten:
            if not plan.tasks:
                return Where("tasks", "no task is written yet: elaborate the first one", "no-task")
            if uncarried:
                return Where("tasks", f"{', '.join(uncarried)} carried by no task yet: elaborate the next task", "uncarried")
            why = "every task is finished — `accept` is available and is not required"
            if ids := plan.deferrable():
                why += f" · P3 carried by no task: {', '.join(ids)} — defer at accept or write a task"
            return Where("done", why, "all-finished")
        for t in unfinished:
            if t.status == "in-progress":
                kind = "in-progress-review" if plan.review_mode(t) == "required" else "in-progress"
                if plan.test_first(t) and not t.entries("Before"):
                    kind = "in-progress-test-first"
                return Where("tasks", f"{t.short} is in progress", kind, t)
        for t in unfinished:
            if t.status == "in-review":
                ids = t.review_set_ids()
                who = ", ".join(ids) if ids else "by the concerns of references/review.md"
                return Where("tasks", f"{t.short} is in review: {who}", "in-review", t)
        for t in unfinished:
            if t.status == "not-started" and not plan.waits(t) and t.is_meta(plan):
                return Where("tasks", f"{t.short} is a meta task whose parts are done: close it", "meta-ready", t)
        for t in plan.by_priority(unfinished):
            if t.status == "not-started" and not plan.waits(t) and not t.is_meta(plan):
                why = f"{t.short} is written and ready to run (see `plan.py ready` for all)"
                if unwritten:
                    row = plan.next_unwritten()
                    why += f" · next to write: {row.id}" + (f" ({row.title})" if row.title else "")
                return Where("tasks", why, "ready", t)
        for t in unfinished:
            if t.status != "not-started" or any(plan.dep_state(t, d) for d in t.task_deps):
                continue
            for d in t.plan_deps:
                if plan.dep_state(t, d):
                    sub = plan.nested_plan(t, d)
                    if sub is not None:
                        return Where("tasks", f"{t.short} waits on its plan {d}", "nested", t, sub)
        if unwritten:
            row = plan.next_unwritten()
            return Where("tasks", f"{row.id} is not written yet: elaborate it", "unwritten", None)
        waiting = ", ".join(f"{t.short} on {', '.join(plan.waits(t)) or t.status}" for t in unfinished)
        return Where("tasks", f"nothing can run: {waiting}", "stuck")

    @classmethod
    def locate(cls, plan: Plan, trail: list[str] | None = None) -> tuple[list[str], Plan, Where]:
        """Walk down to the deepest place work continues: (path, plan, where)."""
        trail = (trail or []) + [plan.name]
        where = cls.where(plan)
        if where.kind == "nested" and where.sub is not None and where.task is not None:
            return cls.locate(where.sub, trail + [where.task.short])
        return trail, plan, where

    @staticmethod
    def task_ref(plan: Plan, where: Where) -> str:
        if where.task is not None:
            return where.task.short
        if where.kind == "unwritten":
            return plan.next_unwritten().id
        return ""

    @classmethod
    def next_line(cls, plan_dir: Path) -> str:
        """`next:` — where work continues, computed from the top plan down."""
        top = Plan(find_top(plan_dir))
        trail, plan, where = cls.locate(top)
        hint = names.NEXT_HINTS[where.kind].format(plan=display(plan.dir), task=cls.task_ref(plan, where), doc=where.doc)
        if where.step == "done" and plan.conventions.docs:
            hint += f" · {names.PROMOTE_HINT}"
        accepted = plan.dir / "acceptance-all.md"
        if where.step == "done" and find_top(plan.dir) == plan.dir.resolve() and accepted.is_file():
            if parse_frontmatter(read(accepted))[0].get("verdict") in names.ARCHIVED_VERDICTS:
                hint += " · " + names.ARCHIVE_HINT.format(plan=display(plan.dir))
        if (decision := cls.decision_hint(plan, where)) is not None:
            hint += f" · {decision}"
        return f"next: {' › '.join(trail)} · {hint}"

    @staticmethod
    def stopped(plan: Plan) -> str | None:
        """What waits for the user at an automatic run: a council session of an auto step open after
        its last round, or a task blocked at an auto tasks step. None when nothing does."""
        for folder in sorted((plan.dir / names.COUNCIL_DIR).glob("[0-9][0-9]-*")):
            brief, result = folder / "brief.md", folder / "result.md"
            if not brief.is_file():
                continue
            status = parse_frontmatter(read(result))[0].get("status") if result.is_file() else None
            try:
                rounds = int(parse_frontmatter(read(brief))[0].get("rounds", names.DEFAULT_COUNCIL_ROUNDS))
            except (TypeError, ValueError):
                continue
            held = sum(1 for d in folder.iterdir() if d.is_dir() and re.fullmatch(r"round-\d+", d.name))
            stage = folder.name[3:]
            task = plan.task(m.group(0)) if (m := re.match(rf"task_{names.TASK_NUM}", stage)) else None
            if status != "closed" and held >= rounds and plan.step_mode(stage_step(stage), task) == "auto":
                return f"council/{folder.name} is open after its last round"
        blocked = next((t for t in plan.tasks if t.status == "blocked" and plan.step_mode("tasks", t) == "auto"), None)
        return f"{blocked.short} is blocked" if blocked is not None else None

    @classmethod
    def decision_hint(cls, plan: Plan, where: Where) -> str | None:
        """At an auto step, what `next:` adds to its hint: `stopped: …` when a stop waits for the user,
        else `decide: council.py open …` for the first open decision point of the move the hint
        names. None with no auto step, and when the move waits for no decision."""
        if not any(plan.step_mode(step) == "auto" for step in names.COUNCIL_STEPS):
            return None
        if (what := cls.stopped(plan)) is not None:
            return names.NEXT_STOPPED.format(what=what)
        stage = cls.open_point(plan, where)
        return names.NEXT_DECIDE.format(plan=display(plan.dir), stage=stage) if stage is not None else None

    @staticmethod
    def open_point(plan: Plan, where: Where) -> str | None:
        """The council stage of the first decision point the move of `where` waits for, or None."""
        if where.kind in DOCUMENT_KINDS:
            which = where.doc or where.step  # research and plan go by their step's name
            return gate_stage(which) if gate_waits(plan, which, plan.doc_path(which)) else None
        t = where.task
        if t is None:
            return None
        if where.kind == "ready":
            if task_waits(plan, t, "tasks", "start", "menu", ("run",)):
                return f"{t.id}-menu"
            if plan.setting("plan.cold-read.mode", t) == "on-request" and task_waits(plan, t, "tasks", "start", "cold-read", ("read", "skip")):
                return f"{t.id}-cold-read"
        if where.kind == "in-progress" and plan.review_mode(t) == "on-request":
            lines = [ln.strip() for ln in t.progress.split("\n")]
            status = max((i for i, ln in enumerate(lines) if ln.startswith("- Status:")), default=-1)
            verified = any(i > status and filled(text) for i, text in t.entry_positions("Verified"))
            if verified and any(task_waits(plan, t, "review", "review", f"review {r}", ("review", "skip")) for r in plan.review_set(t)):
                return f"{t.id}-review"
        if where.kind == "in-review" and Transitions(plan).findings_waits(t):
            return f"{t.id}-findings"
        return None

    @staticmethod
    def header(plan: Plan, trail: list[str], where: Where) -> list[str]:
        """The two header lines, ready to copy into a message."""
        first = f"Plan: {' › '.join(trail)} · {where.step} · {where.why}"
        if where.step == "research":
            second = (
                f"Research: {display(plan.research_path)} · {plan.research_meta.get('status', 'missing')}"
                f" · confidence {plan.research_meta.get('confidence', '—')}"
            )
        elif where.step == "spec":
            second = f"Spec: {display(plan.spec.dir)}/ · {len(plan.spec.docs)} spec file(s), {plan.spec.approved_count} approved"
        elif where.step == "design":
            n = len(plan.design.docs)
            k = plan.design.approved_count
            cover = "" if "spec" in plan.steps else f" · {len(plan.reqs)} REQ(s) to cover"
            second = f"Design: {display(plan.design.dir)}/ · {n} decision(s), {k} approved{cover}"
        elif where.step == "conventions":
            second = f"Conventions: {display(plan.conventions.dir)}/ · {len(plan.conventions.docs)} conventions file(s), {plan.conventions.approved_count} approved"
        elif where.step == "plan":
            second = f"Plan: {display(plan.plan_path)} · {plan.plan_meta.get('status', 'missing')} · {len(plan.rows)} row(s)"
        else:
            total = len([r for r in plan.rows if not r.dropped]) or len([t for t in plan.tasks if t.status != "dropped"])
            done = len([t for t in plan.tasks if t.status == "done"])
            if "plan" in plan.steps:
                source = plan.plan_path
            elif "design" in plan.steps:
                source = plan.design.dir
            elif "conventions" in plan.steps:
                source = plan.conventions.dir
            elif "spec" in plan.steps:
                source = plan.spec.dir
            else:
                source = plan.research_path
            shown = f"{display(source)}/" if source in (plan.spec.dir, plan.design.dir, plan.conventions.dir) else display(source)
            second = f"{source.stem.capitalize()}: {shown} · approved · {done} of {total} task(s) done"
        return [first, second]


# --------------------------------------------------------------------------- what can run now


class ReadyReport:
    """Every unfinished place across the tree, grouped so that ready tasks sharing a file are
    shown as one-at-a-time."""

    def __init__(self, plan: Plan):
        self.out: dict = {"running": [], "ready": [], "waiting": [], "close": [], "unwritten": [], "gates": [], "warnings": []}
        # Every running task of the tree first, so a ready task anywhere that shares a file with one waits for it.
        self._running(plan, [plan.name])
        self._collect(plan, [plan.name])

    def _running(self, plan: Plan, trail: list[str]) -> None:
        for t in plan.ordered([t for t in plan.tasks if not t.finished]):
            label = " › ".join(trail + [t.name])
            if t.status == "in-progress":
                self.out["running"].append((label, t))
            elif t.status == "in-review":
                self.out["running"].append((label + " (in review)", t))
            for sub_dir in t.nested:
                sub = Plan(sub_dir)
                self._running(sub, trail + [t.short, sub.name])

    def _collect(self, plan: Plan, trail: list[str]) -> None:
        from .checks import FilesCheck  # checks reads the model as this module does; imported late

        files = FilesCheck(plan.root)
        for t in plan.by_priority(plan.ordered([t for t in plan.tasks if not t.finished])):
            label = " › ".join(trail + [t.name])
            if t.status in ("in-progress", "in-review"):
                pass  # in `running` already
            elif t.status == "not-started" and t.is_meta(plan):
                # A meta task is never run: it waits for its parts, then is closed.
                blocking = plan.waits(t)
                if blocking:
                    self.out["waiting"].append((label, t, [f"its parts: {', '.join(blocking)}"]))
                else:
                    self.out["close"].append(f"{label}    plan.py done {display(plan.dir)} {t.short}")
            elif t.status == "not-started":
                blocking = plan.waits(t)
                busy = [(r, sorted(t.file_set() & r.file_set())) for _, r in self.out["running"] if t.file_set() & r.file_set()]
                if blocking:
                    self.out["waiting"].append((label, t, blocking))
                elif busy:
                    self.out["waiting"].append((label, t, [f"shares {', '.join(paths)} with {r.short} ({r.status})" for r, paths in busy]))
                else:
                    self.out["ready"].append((label + (f" · {p}" if (p := plan.priority(t.satisfies)) else ""), t))
                    problems, warnings = files.before_start(plan, t)
                    self.out["warnings"] += [f"{label}: {text}" for text in problems + warnings]
            else:
                self.out["waiting"].append((label, t, [t.status]))
            for sub_dir in t.nested:
                sub = Plan(sub_dir)
                where = Locator.where(sub)
                if where.step in ("research", "plan"):
                    self.out["gates"].append((" › ".join(trail + [t.short, sub.name]), where.step, where.why))
                self._collect(sub, trail + [t.short, sub.name])
        for a, b, paths in plan.overlaps():
            self.out["warnings"].append(
                f"{' › '.join(trail)}: {a.short} and {b.short} both change {', '.join(paths)} and neither depends on the other — "
                f'add depends_on, or a Decision log line "order free with {b.short}"'
            )
        for r in plan.unwritten():
            self.out["unwritten"].append(" › ".join(trail + [r.id]) + f"  {r.title}")
        if "plan" not in plan.steps and "tasks" in plan.steps:
            for req in [r for r in plan.uncarried_reqs() if r not in plan.deferrable()]:
                self.out["unwritten"].append(" › ".join(trail + [req]) + "  carried by no task yet: plan.py task <plan-dir> <slug> --satisfies " + quoted(req))

    def groups(self) -> list[list[tuple[str, Task]]]:
        """Ready tasks joined when their Files share a path. A task with no readable Files
        stands alone: overlap cannot be ruled out, so it is not grouped with anything by guess."""
        groups: list[list[tuple[str, Task]]] = []
        files: list[set[str]] = []
        for item in self.out["ready"]:
            fs = item[1].file_set()
            hits = [i for i, g in enumerate(files) if fs and g and fs & g]
            merged = [item]
            merged_files = set(fs)
            for i in reversed(hits):
                merged = groups.pop(i) + merged
                merged_files |= files.pop(i)
            groups.append(merged)
            files.append(merged_files)
        return groups

    def render(self) -> list[str]:
        lines: list[str] = []
        if self.out["running"]:
            lines.append("in progress:")
            lines += [f"  {label}" for label, _ in self.out["running"]]
        lines.append("ready to run (written, dependencies finished):")
        if not self.out["ready"]:
            lines.append("  None.")
        groups = self.groups()
        for g in groups:
            for label, t in g:
                fs = ", ".join(sorted(t.file_set())) or "no readable Files — overlap unknown"
                lines.append(f"  {label}    files: {fs}")
            if len(g) > 1:
                shared = set.intersection(*(t.file_set() for _, t in g)) or {p for _, t in g for p in t.file_set()}
                lines.append(f"  → share files ({', '.join(sorted(shared))}): one at a time")
        known = [g for g in groups if all(t.file_set() for _, t in g)]
        unknown = [label for g in groups for label, t in g if not t.file_set()]
        if len(known) > 1:
            lines.append(f"  → {len(known)} groups with no shared files: any order, or together")
        if unknown:
            lines.append(f"  → overlap unknown for {', '.join(unknown)}: fill its Files table before running it beside another")
        lines.append("waiting:")
        if not self.out["waiting"]:
            lines.append("  None.")
        lines += [f"  {label}    on {', '.join(blocking)}" for label, _, blocking in self.out["waiting"]]
        if self.out["close"]:
            lines.append("meta tasks to close (every part done):")
            lines += [f"  {line}" for line in self.out["close"]]
        if self.out["gates"]:
            lines.append("plans waiting on a gate:")
            lines += [f"  {label}    {step}: {why}" for label, step, why in self.out["gates"]]
        lines.append("not written yet:")
        if not self.out["unwritten"]:
            lines.append("  None.")
        lines += [f"  {line}" for line in self.out["unwritten"]]
        if self.out["warnings"]:
            lines.append("warnings:")
            lines += [f"  {line}" for line in self.out["warnings"]]
        return lines


# --------------------------------------------------------------------------- task counts


def task_counts(tasks: list[Task]) -> str:
    """The task counts by status, computed from the task frontmatter each time it is asked."""
    tally = {s: 0 for s in names.STATUSES}
    for t in tasks:
        if t.status in tally:
            tally[t.status] += 1
    parts = [f"{tally[s]} {names.LABEL[s]}" for s in names.COUNTS_ORDER]
    for status in names.SHOWN_WHEN_PRESENT:
        if tally[status]:
            parts.append(f"{tally[status]} {names.LABEL[status]}")
    return " / ".join(parts)


# --------------------------------------------------------------------------- the handoff


class Handoff:
    """Exactly what an agent carrying out one task is given: the go-ahead steps, the plan's Global Constraints, the
    text of the conventions files the task names in `conventions:` (or a notice that the field is still
    pending), the text of the design decisions it names in `design:`, then the task file.
    Prompt paths are the handing agent's to add, so the reminder about them is addressed to that
    agent and kept out of the package."""

    @staticmethod
    def render(plan: Plan, task: Task) -> str:
        if task.is_meta(plan):
            raise Refused(f"{task.short} is a meta task — hand off its parts: {', '.join(plan.spell(x) for x in task.parts(plan))}")
        constraints = section(plan.plan_body, names.CONSTRAINTS_SECTION).strip()
        parts = [
            f"# Handoff — {task.name}\n",
            "You are carrying out one task. Everything you need is below; there is no earlier\n"
            "conversation to recover. Before changing anything, list the gaps — what you would have\n"
            "to make up to finish this; if that list is not empty, report it and stop.\n",
            textwrap.fill(
                "Go-ahead steps — stop before any of them, a proof command included, report the step and its "
                "exact command, and go no further; only the user gives the go-ahead: "
                + ", ".join(names.GO_AHEAD_STEPS) + ".",
                width=100,
            ) + "\n",
        ]
        if constraints:
            parts.append(f"## Constraints inherited from the plan\n\n{constraints}\n")
        parts += Handoff._spec_parts(plan, task)
        parts += Handoff._conventions_parts(plan, task)
        parts += Handoff._design_parts(plan, task)
        parts.append("---\n")
        parts.append(read(task.path).rstrip())
        return "\n".join(parts)

    @staticmethod
    def _spec_parts(plan: Plan, task: Task) -> list[str]:
        """The spec requirements the task names in `satisfies:`, each with its file, the file's status
        and its whole block. Nothing on a route without spec, or when the task names none."""
        if "spec" not in plan.steps or not task.satisfies:
            return []
        parts = [
            "## Spec requirements this task satisfies\n",
            "The agreed behaviour this task delivers, from the plan's spec files. Where the task contradicts it, "
            "or needs a case it leaves open, report a change proposal instead of deciding.\n",
        ]
        for ref in task.satisfies:
            sr = plan.spec_requirements.get(ref)
            if sr is None:
                parts.append(f"### {ref}\n\nNot found in the spec files — plan.py check names it.\n")
                continue
            label = plan.spec.label(plan.spec.ref(sr.doc))
            parts.append(f"### {ref}\n\nFrom {label} ({sr.doc.status or 'no status'}).\n\n{sr.block.raw.rstrip()}\n")
        return parts

    @staticmethod
    def _conventions_parts(plan: Plan, task: Task) -> list[str]:
        """The conventions files the task names in `conventions:`, each with its status and its text without
        frontmatter. Nothing on a route without conventions, or when the task names none."""
        if "conventions" not in plan.steps:
            return []
        heading = "## Conventions files this task follows\n"
        if task.conventions_pending:
            return [f"{heading}\nNone named yet: the task's `conventions:` field is still pending.\n"]
        if not task.conventions_refs:
            return []
        parts = [
            heading,
            "These are the agreed rules for the work's output. Follow every rule by its Tier: an `always` "
            "rule every time; a `never` rule is never broken, whatever the task says; before an action an "
            "`ask-first` rule names, stop and report it — the one who handed you the task asks the user. "
            "A choice listed in Left to the builder is yours: make it, with no proposal. Where the files do "
            "not cover something else this task needs, or the task contradicts them, report a change "
            "proposal — the spec or conventions file, what to add or change, and why — and stop; do not choose a convention "
            "yourself.\n",
        ]
        for ref in task.conventions_refs:
            if not names.CONVENTIONS_FILE_RE.match(ref):
                # Never read: an entry of another form could point outside the plan.
                parts.append(f"### {ref}\n\nnot read — an entry is conventions/<area>.md.\n")
            elif (doc := plan.conventions_doc_for(ref)) is None:
                parts.append(f"### {ref}\n\nmissing — this file does not exist.\n")
            else:
                parts.append(f"### {ref} ({doc.status or 'no status'})\n\n{doc.body.strip()}\n")
        return parts

    @staticmethod
    def _design_parts(plan: Plan, task: Task) -> list[str]:
        """The design decisions the task names in `design:`, each with its status and its text
        without frontmatter."""
        if not task.design_refs:
            return []
        parts = ["## Design decisions this task rests on\n"]
        for ref in task.design_refs:
            if not names.DESIGN_STEM_RE.match(ref):
                # Never read: an entry of another form could point outside the plan.
                parts.append(f"### {ref}\n\nnot read — an entry is NNN-<slug>.\n")
                continue
            path = plan.design.path_for(f"design/{ref}")
            if path is None or not path.is_file():
                parts.append(f"### design/{ref}.md\n\nmissing — this file does not exist.\n")
            else:
                doc = Document(path)
                note = ""
                if doc.status == names.SUPERSEDED:
                    # The decision in force is the one that replaced it; this text stays as approved.
                    by = []
                    for nnn in design_links(doc.meta, names.SUPERSEDED_BY_FIELD):
                        new = plan.design.by_number(nnn)
                        by.append(f"design/{new.path.name}" if new else f"{nnn}, which is no decision in design/")
                    if by:
                        note = f"Superseded by {' and '.join(by)} — that decision is in force; this one stays as it was approved.\n\n"
                    else:
                        note = f"Superseded — no replacement is named in `{names.SUPERSEDED_BY_FIELD}`; this one stays as it was approved.\n\n"
                elif doc.status == names.REJECTED:
                    note = "Rejected — this decision was never in force.\n\n"
                elif doc.status == names.DEPRECATED:
                    note = "Deprecated — no longer in force, and nothing replaced it; this one stays as it was approved.\n\n"
                parts.append(f"### design/{ref}.md ({doc.status or 'no status'})\n\n{note}{doc.body.strip()}\n")
        return parts

    @staticmethod
    def reminder(prompt_count: int) -> str:
        return (
            f"note for the handing agent: {prompt_count} prompt(s) available — run `plan.py prompt list` "
            "and pass the paths that apply to this task along with the package"
        )
