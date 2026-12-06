"""Every status change goes through here: `approve` for research.md, design.md and plan.md, and
start / block / done / drop for a task. Each one checks what the change claims before it
writes, and logs the change where the next reader looks.

A status edited by hand is not detected (no stamps on transitions, by design).
"""

from __future__ import annotations

from . import spec
from .checks import Checker, FilesCheck, Finding
from .drafts import rewrite_rows, task_gate
from .markdown import Document, append_revision, placeholder_lines, today
from .model import Plan, Refused, Task, find_top
from .state import Index


def _refuse(subject: str, reasons: list[str]) -> None:
    if reasons:
        raise Refused(f"{subject}:\n" + "\n".join(f"  - {r}" for r in reasons))


class Approvals:
    """The research, design and plan gates. Run only after the user's word `approve`."""

    def __init__(self, plan: Plan):
        self.plan = plan

    def approve(self, which: str) -> list[str]:
        if which == "research":
            return self.research()
        if which == "design":
            return self.design()
        if which == "plan":
            return self.plan_doc()
        raise Refused(f"approve takes one of {', '.join(spec.APPROVABLE)}: {which!r}")

    def research(self) -> list[str]:
        p = self.plan
        if not p.research_path.exists() or not p.policy_path.exists():
            raise Refused("research.md or policy.md does not exist — run plan.py new first")
        if p.research_approved:
            raise Refused("research.md is already approved")
        reasons: list[str] = []
        confidence = p.research_meta.get("confidence")
        if confidence not in spec.CONFIDENCE:
            reasons.append(f"confidence is {confidence!r}; expected one of {', '.join(spec.CONFIDENCE)}")
        elif confidence == "Low":
            reasons.append("confidence is Low — Low means research is not finished")
        if left := placeholder_lines(p.research_body):
            reasons.append(f"research.md still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}")
        if len(p.steps) > 1 and not p.reqs:
            reasons.append(f"section {spec.REQ_SECTION!r} declares no **REQ-NNN**, and the route goes on to {p.steps[1:]}")
        reasons += [str(f) for f in Checker(p).policy()]
        _refuse("research.md cannot be approved", reasons)

        research = Document(p.research_path)
        research.set_field("status", "approved")
        research.set_field("updated", today())
        research.save()
        policy = Document(p.policy_path)
        policy.set_field("decided", today())
        policy.save()
        return [f"approved research.md; policy.md decided: {today()} (route {p.steps}, review {p.review})"]

    def design(self) -> list[str]:
        p = self.plan
        if "design" not in p.steps:
            raise Refused(f"the route in policy.md is {p.steps} — it does not include the `design` step")
        if not p.research_approved:
            raise Refused("research.md is not approved — the research gate comes first")
        if not p.design_path.exists():
            raise Refused("design.md does not exist — run plan.py design first")
        if p.design_approved:
            raise Refused("design.md is already approved")
        reasons: list[str] = []
        if left := placeholder_lines(p.design_body):
            reasons.append(f"design.md still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}")
        reasons += [str(f) for f in Checker(p).design_doc()]
        reasons += [f"{req} from research.md is not named in design.md — the design does not say how it is met" for req in p.reqs if req not in p.design_body]
        _refuse("design.md cannot be approved", reasons)

        doc = Document(p.design_path)
        doc.set_field("status", "approved")
        doc.set_field("updated", today())
        doc.save()
        return [f"approved design.md ({len(p.reqs)} REQ(s) named)"]

    def plan_doc(self) -> list[str]:
        p = self.plan
        if "plan" not in p.steps:
            raise Refused(f"the route in policy.md is {p.steps} — it does not include the `plan` step")
        if not p.research_approved:
            raise Refused("research.md is not approved — the research gate comes first")
        if (gate := p.design_gate()) is not None:
            raise Refused(gate)
        if not p.plan_path.exists():
            raise Refused("plan.md does not exist — run plan.py plan first")
        if p.plan_approved:
            raise Refused("plan.md is already approved")
        reasons: list[str] = []
        if left := placeholder_lines(p.plan_body):
            reasons.append(f"plan.md still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}")
        if not p.rows:
            reasons.append(f"section {spec.TASK_LIST_SECTION!r} has no task row")
        reasons += [str(f) for f in Checker(p).plan_doc()]
        reasons += [str(f) for f in Checker(p).coverage()]
        _refuse("plan.md cannot be approved", reasons)

        doc = Document(p.plan_path)
        doc.set_field("status", "approved")
        doc.set_field("updated", today())
        doc.save()
        return [f"approved plan.md ({len(p.rows)} row(s))"]


class Transitions:
    """A task's status, moved only along spec.TRANSITIONS."""

    def __init__(self, plan: Plan):
        self.plan = plan

    def _task(self, ref: str) -> Task:
        task = self.plan.task(ref)
        if task is None or not task.path.is_file():
            known = ", ".join(t.name for t in self.plan.tasks) or "(none)"
            raise Refused(f"no written task {ref}. Known: {known}")
        return task

    def _allowed(self, command: str, task: Task) -> str:
        sources, target = spec.TRANSITIONS[command]
        if task.status not in sources:
            raise Refused(f"{task.short} is {task.status!r}; `{command}` moves a task from {' or '.join(sorted(sources))}")
        return target

    def _write(self, task: Task, target: str, extra: list[str] | None = None) -> list[str]:
        doc = Document(task.path)
        lines: list[str] = []
        headings = [ln for ln in doc.section(spec.PROGRESS_SECTION).split("\n") if ln.startswith("#### ")]
        if not headings or headings[-1].strip() != f"#### {today()}":
            lines += ["", f"#### {today()}"]
        lines += (extra or []) + [f"- Status: {task.status} -> {target}"]
        doc.append(spec.PROGRESS_SECTION, lines)
        doc.set_field("status", target)
        doc.set_field("updated", today())
        doc.save()
        out = [f"{task.short}: {task.status} -> {target}"]
        out += [f"sync: {n}" for n in Index.sync(self.plan.reload()) if "created" not in n]
        return out

    def start(self, ref: str) -> list[str]:
        task = self._task(ref)
        target = self._allowed("start", task)
        reasons: list[str] = []
        if (gate := task_gate(self.plan)) is not None:
            reasons.append(gate)
        reasons += [f"dependency {b} is not finished" for b in self.plan.blockers(task)]
        # The same whole-tree check as `done`: a gate opened by hand (a status edited around
        # `plan.py approve`) would otherwise let work start on an unapproved document.
        problems, _ = Checker(Plan(find_top(self.plan.dir))).run()
        reasons += [f"check: {f}" for f in problems]
        _refuse(f"{task.short} cannot start", reasons)
        return self._write(task, target)

    def block(self, ref: str, reason: str) -> list[str]:
        task = self._task(ref)
        target = self._allowed("block", task)
        if not reason.strip():
            raise Refused("--reason is required: the next reader needs to know what it waits on")
        return self._write(task, target, [f"- Blocked: {reason.strip()}"])

    def done(self, ref: str) -> list[str]:
        task = self._task(ref)
        target = self._allowed("done", task)
        p = self.plan
        reasons: list[str] = []
        if not task.has_filled_line("Verified"):
            reasons.append("the Progress Log has no filled `- Verified:` entry — paste the proof command and its literal output")
        if p.review == "required" and not task.has_filled_line("Review"):
            reasons.append("the Progress Log has no filled `- Review:` entry (review: required)")
        reasons += [f"dependency {b} is not finished" for b in p.blockers(task)]
        reasons += [f.message for f in FilesCheck(p.root).verify(task, "")]
        problems, _ = Checker(Plan(find_top(p.dir))).run()
        reasons += [f"check: {f}" for f in problems]
        _refuse(f"{task.short} cannot be done", reasons)
        return self._write(task, target)

    def drop(self, ref: str) -> list[str]:
        p = self.plan
        short = "_".join(ref.split("_")[:2])
        row, task = p.row(short), p.task(short)
        if row is None and task is None:
            raise Refused(f"no task or row {ref}")
        out: list[str] = []
        if task is not None:
            target = self._allowed("drop", task)
            out += self._write(task, target)
        if row is not None and not row.dropped:
            rewrite_rows(
                p.plan_path,
                lambda cells: ["| " + " | ".join([f"{spec.STRIKE}{short}{spec.STRIKE}"] + cells[1:]) + " |"]
                if cells[0].strip("~ ") == short
                else None,
            )
            append_revision(p.plan_path, f"Dropped {short}", "user's decision")
            out.append(f"struck  {short} in plan.md section 3")
            out += [f"sync: {n}" for n in Index.sync(p.reload()) if "created" not in n]
        out += [f"uncovered: {f.message}" for f in Checker(p.reload()).coverage()]
        return out


__all__ = ["Approvals", "Transitions", "Finding"]
