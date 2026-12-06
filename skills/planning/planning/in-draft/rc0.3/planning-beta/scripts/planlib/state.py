"""Computed state: where work continues, what can run now, the task index, the handoff.

Nothing here is recited by the agent; every answer is computed from the files.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import spec
from .markdown import extract_block, read, replace_block, section, today, write
from .model import Plan, Task, display, find_top


# --------------------------------------------------------------------------- where work continues


@dataclass
class Where:
    step: str  # research | design | plan | tasks | done
    why: str
    kind: str  # a key of spec.NEXT_HINTS, or "nested"
    task: Task | None = None
    sub: Plan | None = None  # set when kind == "nested"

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
            return Where("research", "research.md is draft: finish it, disclose, and put the gate to the user", "research-draft")
        if "design" in plan.steps and not plan.design_path.exists():
            return Where("design", "research is approved and the route asks for design.md, which does not exist yet", "design-missing")
        if "design" in plan.steps and not plan.design_approved:
            return Where("design", "design.md is draft: finish it, disclose, and put the gate to the user", "design-draft")
        if "plan" in plan.steps and not plan.plan_path.exists():
            return Where("plan", "research is approved and the route asks for plan.md, which does not exist yet", "plan-missing")
        if "plan" in plan.steps and not plan.plan_approved:
            return Where("plan", "plan.md is draft: finish the task list and put the gate to the user", "plan-draft")
        if "tasks" not in plan.steps:
            return Where("done", "the route ends here and every step it names is complete", "route-ends")

        unfinished = plan.ordered([t for t in plan.tasks if not t.finished])
        unwritten = plan.unwritten()
        if not unfinished and not unwritten:
            if not plan.tasks:
                return Where("tasks", "no task is written yet: elaborate the first one", "no-task")
            return Where("done", "every task is finished — `accept` is available and is not required", "all-finished")
        for t in unfinished:
            if t.status == "in-progress":
                return Where("tasks", f"{t.short} is in progress", "in-progress", t)
        for t in unfinished:
            if t.status == "not-started" and not plan.blockers(t):
                why = f"{t.short} is written and ready to run (see `plan.py ready` for all)"
                if unwritten:
                    row = unwritten[0]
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
            row = unwritten[0]
            return Where("tasks", f"{row.id} is not written yet: elaborate it", "unwritten", None)
        waiting = ", ".join(f"{t.short} on {', '.join(plan.blockers(t)) or t.status}" for t in unfinished)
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
            return plan.unwritten()[0].id
        return ""

    @classmethod
    def next_line(cls, plan_dir: Path) -> str:
        """`next:` — where work continues, computed from the top plan down."""
        top = Plan(find_top(plan_dir))
        trail, plan, where = cls.locate(top)
        hint = spec.NEXT_HINTS[where.kind].format(plan=display(plan.dir), task=cls.task_ref(plan, where))
        return f"next: {' › '.join(trail)} · {hint}"

    @staticmethod
    def header(plan: Plan, trail: list[str], where: Where) -> list[str]:
        """The two header lines, ready to copy into a message."""
        first = f"Plan: {' › '.join(trail)} · {where.step} · {where.why}"
        if where.step == "research":
            second = (
                f"Research: {display(plan.research_path)} · {plan.research_meta.get('status', 'missing')}"
                f" · confidence {plan.research_meta.get('confidence', '—')}"
            )
        elif where.step == "design":
            second = f"Design: {display(plan.design_path)} · {plan.design_meta.get('status', 'missing')} · {len(plan.reqs)} REQ(s) to cover"
        elif where.step == "plan":
            second = f"Plan: {display(plan.plan_path)} · {plan.plan_meta.get('status', 'missing')} · {len(plan.rows)} row(s)"
        else:
            total = len([r for r in plan.rows if not r.dropped]) or len([t for t in plan.tasks if t.status != "dropped"])
            done = len([t for t in plan.tasks if t.status == "done"])
            source = plan.plan_path if "plan" in plan.steps else plan.design_path if "design" in plan.steps else plan.research_path
            second = f"{source.stem.capitalize()}: {display(source)} · approved · {done} of {total} task(s) done"
        return [first, second]


# --------------------------------------------------------------------------- what can run now


class ReadyReport:
    """Every unfinished place across the tree, grouped so that ready tasks sharing a file are
    shown as one-at-a-time."""

    def __init__(self, plan: Plan):
        self.out: dict = {"running": [], "ready": [], "waiting": [], "unwritten": [], "gates": []}
        self._collect(plan, [plan.name])

    def _collect(self, plan: Plan, trail: list[str]) -> None:
        for t in plan.ordered([t for t in plan.tasks if not t.finished]):
            label = " › ".join(trail + [t.name])
            if t.status == "in-progress":
                self.out["running"].append((label, t))
            elif t.status == "not-started":
                blocking = plan.blockers(t)
                if blocking:
                    self.out["waiting"].append((label, t, blocking))
                else:
                    self.out["ready"].append((label, t))
            else:
                self.out["waiting"].append((label, t, [t.status]))
            for sub_dir in t.nested:
                sub = Plan(sub_dir)
                where = Locator.where(sub)
                if where.step in ("research", "plan"):
                    self.out["gates"].append((" › ".join(trail + [t.short, sub.name]), where.step, where.why))
                self._collect(sub, trail + [t.short, sub.name])
        for r in plan.unwritten():
            self.out["unwritten"].append(" › ".join(trail + [r.id]) + f"  {r.title}")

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
        if self.out["gates"]:
            lines.append("plans waiting on a gate:")
            lines += [f"  {label}    {step}: {why}" for label, step, why in self.out["gates"]]
        lines.append("not written yet:")
        if not self.out["unwritten"]:
            lines.append("  None.")
        lines += [f"  {line}" for line in self.out["unwritten"]]
        return lines


# --------------------------------------------------------------------------- the index


class Index:
    """tasks/_index.md and the counts in plan.md section 4, generated from task frontmatter."""

    @staticmethod
    def counts(tasks: list[Task]) -> str:
        tally = {s: 0 for s in spec.STATUSES}
        for t in tasks:
            if t.status in tally:
                tally[t.status] += 1
        parts = [f"{tally[s]} {spec.LABEL[s]}" for s in spec.COUNTS_ORDER]
        if tally["dropped"]:
            parts.append(f"{tally['dropped']} Dropped")
        return "**Counts:** " + " / ".join(parts)

    @classmethod
    def render(cls, tasks: list[Task]) -> str:
        out = [cls.counts(tasks), f"**Updated:** {today()}", ""]
        for status in spec.GROUP_ORDER:
            group = [t for t in tasks if t.status == status]
            out.append(f"## {spec.LABEL[status]}")
            if not group:
                out += ["_(none)_", ""]
                continue
            out += ["| Task | Deliverable | Satisfies | Depends on |", "|---|---|---|---|"]
            for t in group:
                deps = ", ".join(t.depends_on) if t.depends_on else "—"
                sat = ", ".join(t.satisfies) if t.satisfies else "—"
                deliverable = (t.deliverable or "—").replace("|", "\\|")
                out.append(f"| {t.name} | {deliverable} | {sat} | {deps} |")
            out.append("")
        return "\n".join(out).rstrip() + "\n"

    @staticmethod
    def new_file(plan_name: str, payload: str) -> str:
        return (
            "---\n"
            "type: task-index\n"
            f"plan: {plan_name}\n"
            "---\n\n"
            f"# Task Index — {plan_name}\n\n"
            "> Generated from the task files. Never edited by hand: statuses change through\n"
            "> plan.py start / block / done / drop, which regenerate this file.\n\n"
            f"{spec.BEGIN} -->\n{payload}{spec.END}\n"
        )

    @staticmethod
    def comparable(payload: str) -> str:
        """Drop the one line that changes every day regardless of content."""
        return "\n".join(ln for ln in payload.split("\n") if not ln.startswith("**Updated:**")).strip("\n")

    @classmethod
    def sync(cls, plan: Plan) -> list[str]:
        notes: list[str] = []
        index_path = plan.tasks_dir / spec.INDEX_FILE
        payload = cls.render(plan.tasks)
        if index_path.exists():
            updated = replace_block(read(index_path), payload)
            if updated is None:
                notes.append(f"tasks/{spec.INDEX_FILE}: no BEGIN/END GENERATED markers — rewrote the file")
                updated = cls.new_file(plan.name, payload)
        else:
            updated = cls.new_file(plan.name, payload)
            notes.append(f"tasks/{spec.INDEX_FILE}: created")
        index_path.parent.mkdir(parents=True, exist_ok=True)
        write(index_path, updated)
        if plan.plan_path.exists():
            updated = replace_block(read(plan.plan_path), cls.counts(plan.tasks) + "\n")
            if updated is None:
                notes.append("plan.md: no BEGIN/END GENERATED markers in section 4 — counts not written")
            else:
                write(plan.plan_path, updated)
        return notes


# --------------------------------------------------------------------------- the handoff


class Handoff:
    """Exactly what an agent carrying out one task is given: the task file and the plan's
    Global Constraints. Prompt paths are the handing agent's to add, so the reminder about them
    is addressed to that agent and kept out of the package."""

    @staticmethod
    def render(plan: Plan, task: Task) -> str:
        constraints = section(plan.plan_body, spec.CONSTRAINTS_SECTION).strip()
        parts = [
            f"# Handoff — {task.name}\n",
            "You are carrying out one task. Everything you need is below; there is no earlier\n"
            "conversation to recover. Before changing anything, list what you would have to invent\n"
            "to finish this — if that list is not empty, report it and stop.\n",
        ]
        if constraints:
            parts.append(f"## Constraints inherited from the plan\n\n{constraints}\n")
        parts.append("---\n")
        parts.append(read(task.path).rstrip())
        return "\n".join(parts)

    @staticmethod
    def reminder(prompt_count: int) -> str:
        return (
            f"note for the handing agent: {prompt_count} prompt(s) available — run `plan.py prompt list` "
            "and pass the paths that apply to this task along with the package"
        )
