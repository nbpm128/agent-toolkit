"""Every status change goes through here: `approve` for research.md, design decisions, conventions files and
plan.md, and start / review / block / done / drop for a task. Each one checks what the change claims
before it writes, and logs the change where the next reader looks. `reopen` puts an approved
document back to draft when it has to change; that stops work only in its own plan and the plans
below it.

A status edited by hand is not detected (no stamps on transitions, by design). The same holds
for the `- Review set:` line that `plan.py review` writes: it is a record, not a stamp.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from . import agents, names
from .checks import Checker, FilesCheck, Finding, branch_problems, gap_warning
from .drafts import rewrite_rows, task_gate, write_design_log
from .markdown import Decided, Document, append_revision, filled, parse_decided, parse_frontmatter, placeholder_lines, read, refresh_digest, route_digest, stamp_holds, today
from .model import DocFolder, Plan, Refused, Task, canonical_id, design_links, display, find_top, new_id, quoted


def _refuse(subject: str, reasons: list[str]) -> None:
    if reasons:
        raise Refused(f"{subject}:\n" + "\n".join(f"  - {r}" for r in reasons))


# --------------------------------------------------------------------------- decided guard
# At a step the policy makes auto, a transition waits for the newest Decided line of its decision
# point inside its window (planning-council's decision points; design 003). A manual step, and a
# plan without council.steps, is not guarded.


def gate_stage(which: str) -> str:
    """The council stage of a document's gate: research-gate, plan-gate, design-NNN-gate for
    `design/NNN-<slug>`, conventions-<area>-gate for `conventions/<area>`, spec-<capability>-gate
    for `spec/<capability>`, a / written ."""
    folder, _, stem = which.partition("/")
    if folder == names.DESIGN_DIR:
        return f"design-{stem.split('-', 1)[0]}-gate"
    if folder == names.CONVENTIONS_DIR:
        return f"conventions-{stem}-gate"
    if folder == names.SPEC_DIR:
        return f"spec-{stem.replace('/', '.')}-gate"
    return f"{which}-gate"


def _waits_for(plan: Plan, subject: str, step: str, transition: str, point: str, options: tuple[str, ...], stage: str, decided: Decided | None, stale: bool) -> list[str]:
    """Why `transition` waits for its Decided line: [] when the newest line of `point` inside its
    window (`decided`) holds one of `options`; the missing text when there is none — saying so when
    a line of the point lies before the window (`stale`); the another-option text otherwise. Callers
    run it only at an auto step."""
    if decided is not None and decided.option in options:
        return []
    wanted = " or ".join(options)
    if decided is not None:
        return [names.DECIDED_OTHER.format(subject=subject, point=point, option=decided.option, transition=transition, needed=wanted)]
    window = names.DECIDED_WINDOWS.get(point.partition(" ")[0], names.DECIDED_WINDOW_TASK)
    text = names.DECIDED_STALE if stale else names.DECIDED_MISSING
    return [text.format(subject=subject, step=step, transition=transition, point=point, option=wanted, window=window, plan=display(plan.dir), stage=stage)]


def gate_waits(plan: Plan, which: str, path: Path) -> list[str]:
    """Why `approve <which>` waits at an auto step: the document's newest gate line after its last
    Reopened row must be `approve`. [] at a manual step."""
    step = which.partition("/")[0]
    if plan.step_mode(step) != "auto":
        return []
    doc = plan.document(which)
    decided = doc.decided_gate()
    stale = decided is None and any((d := parse_decided(line)) and d.point == "gate" for _, line in doc.decided_rows())
    return _waits_for(plan, path.relative_to(plan.dir).as_posix(), step, "approve", "gate", ("approve",), gate_stage(which), decided, stale)


def task_waits(plan: Plan, task: Task, step: str, transition: str, point: str, options: tuple[str, ...]) -> list[str]:
    """Why a task's `transition` waits at an auto `step` for `point` (`menu`, `review <reviewer>` …)
    to hold one of `options`; [] at a manual step."""
    if plan.step_mode(step, task) != "auto":
        return []
    decided = task.decided(point)
    stale = decided is None and any((d := parse_decided(line)) and d.point == point for _, line in task.decided_lines())
    suffix = names.DECISION_POINTS[point.partition(" ")[0]][1]
    return _waits_for(plan, task.short, step, transition, point, options, f"{task.id}-{suffix}", decided, stale)


def archive(plan: Plan) -> list[str]:
    """Move an accepted top plan, with the plans nested in it, to `<plans>/archive/YYYY-MM-DD-<name>/`
    (REQ-020). Run only on the user's word."""
    if find_top(plan.dir) != plan.dir.resolve():
        raise Refused(f"{display(plan.dir)} is nested in a task — only a top plan is archived, with the plans nested in it")
    accepted = plan.dir / "acceptance-all.md"
    if not accepted.is_file():
        raise Refused(f"{display(plan.dir)} has no acceptance-all.md — accept the whole plan first: plan.py accept {display(plan.dir)} all")
    verdict = parse_frontmatter(read(accepted))[0].get("verdict")
    if verdict not in names.ARCHIVED_VERDICTS:
        raise Refused(f"acceptance-all.md is {verdict} — only an accepted plan is archived")
    if problems := branch_problems(plan.dir):
        raise Refused(f"plan.py check finds {len(problems)} problem(s) — the verdict is not what the files show until it passes")
    target = plan.dir.parent / names.ARCHIVE_DIR / f"{today()}-{plan.name.removeprefix(names.PLAN_DIR_PREFIX)}"
    if target.exists():
        raise Refused(f"{display(target)} already exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(plan.dir), str(target))
    return [
        f"archived {display(plan.dir)} -> {display(target)}",
        "the archive is a record: its Files paths no longer resolve from the project, and no command runs on it",
    ]


class Approvals:
    """The research, spec, design, conventions and plan gates for research.md, spec files, design
    decisions, conventions files and plan.md. Run only after the user's word `approve`."""

    def __init__(self, plan: Plan):
        self.plan = plan

    def reopen(self, which: str, reason: str) -> list[str]:
        """Put an approved document back to draft: something in it has to change, and the user decides."""
        p = self.plan
        doc = p.document(which)
        if not doc.exists:
            raise Refused(f"{doc.label} does not exist — nothing to reopen")
        if not doc.approved:
            raise Refused(f"{doc.label} is not approved — nothing to reopen")
        if not doc.meta.get(names.APPROVED_HASH_FIELD):
            raise Refused(f"{doc.label} is approved without {names.APPROVED_HASH_FIELD} — its gate did not pass through plan.py, so there is no approval to reopen; set status: draft by hand and put it to the gate (plan.py approve)")
        if not reason.strip():
            raise Refused("--reason is required: the user's gate needs to know what changed")
        if "{{" in reason or "}}" in reason:
            raise Refused("--reason holds `{{` or `}}`, which a document reads as an unfilled slot — reword it")
        head, tail = doc.mark_reopened(reason)
        if p.folder_for(which) is p.design:
            write_design_log(p)
        out = list(head)
        is_conventions = p.folder_for(which) is p.conventions
        if is_conventions:
            # A conventions file is reopened to change its rules: say who waits for it and whose finished
            # output the change may leave out of line. A task with `conventions: pending` names no file.
            ref = f"{which}.md"
            naming = p.tasks_naming(doc)
            waiting = ", ".join(t.short for t in naming if not t.finished) or "none"
            finished = ", ".join(t.short for t in naming if t.status == "done") or "none"
            out.append(f"waiting: {waiting} — the unfinished tasks that name {ref}")
            out.append(f"finished, may be affected: {finished} — the change may call for a task to bring each in line")
        # A reopened conventions file holds only the tasks that name it; any other document holds them all.
        pool = p.tasks_naming(doc) if is_conventions else p.tasks
        running = [t.short for t in pool if t.status in ("in-progress", "in-review")]
        if running:
            out.append(f"note: {', '.join(running)} in progress — plan.py block it until {doc.label} is approved again")
        out += tail
        out.append(f"next: {p.name} · change {doc.label}, disclose it and put it to the user's gate — plan.py approve {display(p.dir)} {which}")
        return out

    def reject(self, which: str, reason: str) -> list[str]:
        """Mark a draft design decision that was never approved rejected, on the user's word."""
        return self._out_of_force(which, reason, names.REJECTED)

    def deprecate(self, which: str, reason: str) -> list[str]:
        """Mark an approved design decision deprecated, on the user's word: no longer in force, and
        nothing replaces it."""
        return self._out_of_force(which, reason, names.DEPRECATED)

    def _out_of_force(self, which: str, reason: str, status: str) -> list[str]:
        """Take a decision out of force: a Revision Log row, the status, and design/log.md. The text
        stays; a deprecated decision keeps its approval hash, rewritten past the script's own row."""
        p = self.plan
        verb = "reject" if status == names.REJECTED else "deprecate"
        if "design" not in p.steps:
            raise Refused(f"the route in policy.md is {p.steps} — it does not include the `design` step")
        if p.folder_for(which) is not p.design:
            raise Refused(f"{verb} takes design/NNN-<slug>: {which!r}")
        path = p.design.path_for(which)
        where = p.design.label(which)
        if path is None or not path.is_file():
            raise Refused(f"{where} does not exist — nothing to {verb}")
        doc = Document(path)
        if status == names.REJECTED:
            if doc.reopened_on or (doc.status == "draft" and doc.approved_once):
                raise Refused(f"{where} was approved before — approve it again, then deprecate it")
            if doc.status != "draft":
                raise Refused(f'{where} is {doc.status} — only a draft decision that was never approved is rejected; an approved one is deprecated: plan.py deprecate <plan-dir> {which} --reason "…"')
        elif not doc.approved:
            raise Refused(f'{where} is {doc.status} — only an approved decision is deprecated; a draft never approved is rejected: plan.py reject <plan-dir> {which} --reason "…"; a reopened one is approved again first')
        if not reason.strip():
            raise Refused("--reason is required: the user's gate needs to know what changed")
        if "{{" in reason or "}}" in reason:
            raise Refused("--reason holds `{{` or `}}`, which a document reads as an unfilled slot — reword it")
        append_revision(path, f"Status: {status}", reason)
        again = Document(path)
        again.set_field("status", status)
        again.set_field("updated", today())
        if status == names.DEPRECATED:
            # The Revision Log row is the script's own write: the hash follows it.
            again.put_field(names.APPROVED_HASH_FIELD, again.digest())
        again.save()
        write_design_log(p)
        out = [f"{where}: {status} — {reason}"]
        for task in p.tasks:
            if not task.finished and path.stem in task.design_refs:
                out.append(f"note: {task.short} names it in design: — remove it, or name the decision in force")
        after = p.reload()
        if after.design.all_approved and (uncovered := after.design_uncovered):
            out.append(f"note: {', '.join(uncovered)} from research.md named in no approved decision — the design gate holds until one names it")
        return out

    def approve(self, which: str) -> list[str]:
        if which == "research":
            return self.research()
        if which == "plan":
            return self.plan_doc()
        p = self.plan
        folder = p.folder_for(which)
        if folder is None:
            raise Refused(f"approve takes {names.APPROVABLE_TEXT}: {which!r}")
        if folder is p.spec:
            return self.folder_doc(folder, which, Checker(p).spec_doc()[0], [])
        if folder is p.design:
            return self.folder_doc(folder, which, Checker(p).design_doc(), [p.spec_gate()])
        return self.folder_doc(folder, which, Checker(p).conventions_doc()[0], [p.spec_gate(), p.design_gate()])

    def research(self) -> list[str]:
        p = self.plan
        if not p.research_path.exists() or not p.policy_path.exists():
            raise Refused("research.md or policy.md does not exist — run plan.py new first")
        if p.research_approved:
            raise Refused("research.md is already approved")
        reasons: list[str] = gate_waits(p, "research", p.research_path)
        confidence = p.research_meta.get("confidence")
        if confidence not in names.CONFIDENCE:
            reasons.append(f"confidence is {confidence!r}; expected one of {', '.join(names.CONFIDENCE)}")
        elif confidence == "Low":
            reasons.append("confidence is Low — Low means research is not finished")
        if left := placeholder_lines(p.research_body):
            reasons.append(f"research.md still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}")
        if len(p.steps) > 1 and not p.reqs and "spec" not in p.steps:
            reasons.append(f"section {names.REQ_SECTION!r} declares no **REQ-NNN**, and the route goes on to {p.steps[1:]}")
        reasons += [str(f) for f in Checker(p).policy()]
        _refuse("research.md cannot be approved", reasons)

        outcome = self._outcome(p.document("research"), "research")
        p.document("research").stamp_approved()
        # `decided` dates the route: the first approval sets it, a later one (after reopen) keeps it.
        # Every approval also stamps the route as it stands now, so `check` can tell a later edit of it.
        policy = Document(p.policy_path)
        decided = policy.meta.get("decided")
        if decided is None or str(decided) == names.PENDING:
            policy.put_field("decided", today())
            when = today()
        else:
            when = f"{decided} (kept)"
        policy.put_field(names.ROUTE_HASH_FIELD, route_digest(policy.text))
        policy.save()
        return [f"approved research.md; policy.md decided: {when} (route {p.steps}, review {p.review})"] + outcome

    def folder_doc(self, folder: DocFolder, which: str, findings: list[Finding], gates: list[str | None]) -> list[str]:
        """Approve one document of a folder step, `<folder>/<stem>`. `findings` are the check's
        findings for that step; `gates` the earlier gates, each a refusal unless it is None.
        Whether every REQ is named is the design gate's question, not one decision's, so it is
        only noted here."""
        p = self.plan
        if folder.name not in p.steps:
            raise Refused(f"the route in policy.md is {p.steps} — it does not include the `{folder.name}` step")
        if not p.research_approved:
            raise Refused("research.md is not approved — the research gate comes first")
        for gate in gates:
            if gate is not None:
                raise Refused(gate)
        path = folder.path_for(which)
        where = folder.label(which)
        doc = p.document(which)
        if not doc.exists:
            raise Refused(f"{where} does not exist — run plan.py {folder.name} <plan-dir> {folder.arg} first")
        if doc.approved:
            raise Refused(f"{where} is already approved")
        if folder is p.design and doc.status in names.OUT_OF_FORCE:
            raise Refused(f"{where} is {doc.status} — a decision out of force is not approved again; a new decision takes its place: plan.py design <plan-dir> <slug>")
        reasons: list[str] = gate_waits(p, which, path)
        if left := placeholder_lines(doc.content):
            reasons.append(f"{where} still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}")
        mine = [f for f in findings if f.where == where]
        reasons += [str(f) for f in own_gate_findings(mine, where, p)]
        replaced: list[Document] = []
        if folder is p.design:
            number = folder.stem_re.match(path.stem).group(1)
            for nnn in design_links(doc.meta, names.SUPERSEDES_FIELD):
                old = folder.by_number(nnn)
                if old is None:
                    reasons.append(f"supersedes {nnn}, which does not exist — only an approved decision can be replaced")
                elif old.status == names.SUPERSEDED and number in design_links(old.meta, names.SUPERSEDED_BY_FIELD):
                    # This decision replaced it before and was reopened since: approving it again
                    # leaves the old one as it is.
                    continue
                elif not old.approved:
                    reasons.append(f"supersedes {nnn}, which is {old.status} — only an approved decision can be replaced")
                else:
                    replaced.append(old)
        _refuse(f"{where} cannot be approved", reasons)

        outcome = self._outcome(doc, which)
        # A fresh read: the stamp covers the row `_outcome` may have written, and keeps it on save.
        p.document(which).stamp_approved()
        # The decisions this one replaces: status and link only — frontmatter, outside the approval hash.
        number = folder.stem_re.match(path.stem).group(1) if folder is p.design else ""
        lines: list[str] = []
        for old in replaced:
            again = Document(old.path)
            again.set_field("status", names.SUPERSEDED)
            again.put_field(names.SUPERSEDED_BY_FIELD, f"[{number}]")
            again.set_field("updated", today())
            again.save()
            lines.append(f"{folder.ref(again)}.md: superseded by {number}")
        if folder is p.design:
            write_design_log(p)
        after = p.reload()
        now = after.folder_for(which)
        out = [f"approved {where} ({now.approved_count} of {len(now.docs)} {folder.noun}(s) approved)"] + lines
        if folder is p.design and after.design.all_approved and (uncovered := after.design_uncovered):
            out.append(f"note: {', '.join(uncovered)} from research.md named in no approved decision — the design gate holds until one names it")
        return out + outcome

    def plan_doc(self) -> list[str]:
        p = self.plan
        if "plan" not in p.steps:
            raise Refused(f"the route in policy.md is {p.steps} — it does not include the `plan` step")
        if not p.research_approved:
            raise Refused("research.md is not approved — the research gate comes first")
        if (gate := p.spec_gate()) is not None:
            raise Refused(gate)
        if (gate := p.design_gate()) is not None:
            raise Refused(gate)
        if (gate := p.conventions_gate()) is not None:
            raise Refused(gate)
        if not p.plan_path.exists():
            raise Refused("plan.md does not exist — run plan.py plan first")
        if p.plan_approved:
            raise Refused("plan.md is already approved")
        reasons: list[str] = gate_waits(p, "plan", p.plan_path)
        if left := placeholder_lines(p.plan_body):
            reasons.append(f"plan.md still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}")
        if not p.rows:
            reasons.append(f"section {names.TASK_LIST_SECTION!r} has no task row")
        reasons += [str(f) for f in own_gate_findings(Checker(p).plan_doc(), names.PLAN_FILE, p)]
        reasons += [str(f) for f in Checker(p).coverage()]
        _refuse("plan.md cannot be approved", reasons)

        outcome = self._outcome(Document(p.plan_path), "plan")
        Document(p.plan_path).stamp_approved()
        return [f"approved plan.md ({len(p.rows)} row(s))"] + outcome

    def _outcome(self, doc: Document, which: str) -> list[str]:
        """What approving a reopened document decides about the change that reopened it, logged in
        its Revision Log before the stamp. Unchanged since the reopen: the change was not made
        (Rejected). A changed conventions file: the change was made (Accepted), and each finished task that
        follows the file gets a proposed task to bring it in line; the finished tasks stay done.
        A reopened document without the digest of its reopen cannot be told apart: neither row is
        written, and the user is asked to log it. Runs before `stamp_approved`, which clears the
        reopen date."""
        p = self.plan
        folder = p.folder_for(which)
        name = folder.label(which) if folder is not None else f"{which}.md"
        date = doc.reopened_on

        def unlogged(change: str) -> str:
            return f"note: could not write the Revision Log of {name} — add the {change} row by hand"

        if doc.unchanged_since_reopen():
            if append_revision(doc.path, "Rejected", f"the change proposed on {date} was not made"):
                return [f"note: {name} is unchanged since its reopen on {date} — logged as Rejected"]
            return [unlogged("Rejected")]
        if date and doc.reopen_digest is None:
            return [f"note: {name} was reopened on {date} without a digest of its body, so whether it changed is unknown — add the Accepted or Rejected row by hand"]
        if not (p.folder_for(which) is p.conventions and date):
            return []
        out: list[str] = []
        if not append_revision(doc.path, "Accepted", f"the change proposed on {date}"):
            out.append(unlogged("Accepted"))
        proposals: list[str] = []
        for t in p.tasks_naming(doc):
            if t.status != "done" or not t.satisfies:
                continue  # a done task without REQs exists only after a hand edit; a row needs one
            slug = f"align-{t.short.replace('_', '-')}"
            reqs = " ".join(quoted(r) for r in t.satisfies)
            if "plan" in p.steps:
                proposals.append(f"propose: plan.py add {display(p.dir)} {slug} --satisfies {reqs} --reason \"bring {t.short} in line with {name}\"")
            else:
                proposals.append(f"propose: plan.py task {display(p.dir)} {slug} --satisfies {reqs}  # bring {t.short} in line with {name}")
        if proposals:
            out += proposals
            out.append("note: the finished tasks stay done; add a row only for the proposals the user accepts")
        return out


def own_gate_findings(findings: list[Finding], doc: str, plan: Plan) -> list[Finding]:
    """The findings that should still stop approving `doc`: its own "reopened" finding is the reason
    approve is being run, so it is dropped; everything else stays."""
    mine = plan.dir.resolve()
    return [f for f in findings if not (f.kind == "reopened" and f.where == doc and f.plan is not None and f.plan.resolve() == mine)]


def not_own_review(findings: list[Finding], plan: Plan, task: Task) -> list[Finding]:
    """Drop the in-review findings of `task` itself: `start` and `done` are how it leaves that state."""
    here = plan.dir.resolve()
    return [
        f
        for f in findings
        if not (f.kind == "in-review" and f.plan is not None and f.plan.resolve() == here and f.where.endswith(f"tasks/{task.name}"))
    ]


class Transitions:
    """A task's status, moved only along names.TRANSITIONS."""

    def __init__(self, plan: Plan):
        self.plan = plan

    def _task(self, ref: str) -> Task:
        task = self.plan.task(ref)
        if task is None or not task.path.is_file():
            known = ", ".join(t.name for t in self.plan.tasks) or "(none)"
            raise Refused(f"no written task {ref}. Known: {known}")
        return task

    def _allowed(self, command: str, task: Task) -> str:
        sources, target = names.TRANSITIONS[command]
        if task.status not in sources:
            raise Refused(f"{task.short} is {task.status!r}; `{command}` moves a task from {' or '.join(sorted(sources))}")
        return target

    def _write(self, task: Task, target: str, extra: list[str] | None = None) -> list[str]:
        doc = Document(task.path)
        lines: list[str] = []
        headings = [ln for ln in doc.section(names.PROGRESS_SECTION).split("\n") if ln.startswith("#### ")]
        if not headings or headings[-1].strip() != f"#### {today()}":
            lines += ["", f"#### {today()}"]
        lines += (extra or []) + [f"- Status: {task.status} -> {target}"]
        doc.append(names.PROGRESS_SECTION, lines)
        doc.set_field("status", target)
        doc.set_field("updated", today())
        doc.save()
        return [f"{task.short}: {task.status} -> {target}"]

    def _conventions_waits(self, task: Task) -> list[str]:
        """Why the task waits on its conventions files: one reason per file it names in `conventions:` that is
        missing or not approved, and one per entry not written as `conventions/<area>.md`, which asks to
        correct the entry, since nothing can be approved there. `start`, `review` and `done`
        refuse on them alike."""
        wrong = f"({names.CONVENTIONS_NOT_A_FILE})"
        return [
            f"{w} — correct the entry in the task's `conventions:`"
            if w.endswith(wrong)
            else f"{w} — the tasks that name it in `conventions:` wait until it is approved"
            for w in self.plan.conventions_waits(task)
        ]

    def start(self, ref: str) -> list[str]:
        task = self._task(ref)
        if task.is_meta(self.plan):
            parts = ", ".join(self.plan.spell(x) for x in task.parts(self.plan))
            raise Refused(f"{task.short} is a meta task — start its parts: {parts}")
        target = self._allowed("start", task)
        reasons: list[str] = []
        if task.status in ("not-started", "blocked"):
            reasons += task_waits(self.plan, task, "tasks", "start", "menu", ("run",))
            if self.plan.setting("plan.cold-read.mode", task) == "on-request":
                reasons += task_waits(self.plan, task, "tasks", "start", "cold-read", ("read", "skip"))
        if (gate := task_gate(self.plan)) is not None:
            reasons.append(gate)
        reasons += [f"dependency {b} is not finished" for b in self.plan.blockers(task)]
        reasons += self._conventions_waits(task)
        # The same branch check as `done`: a gate opened by hand (a status edited around
        # `plan.py approve`) would otherwise let work start on an unapproved document.
        problems = branch_problems(self.plan.dir)
        reasons += [f"check: {f}" for f in not_own_review(problems, self.plan, task)]
        files_warnings: list[str] = []
        if task.status == "not-started":
            files_problems, files_warnings = FilesCheck(self.plan.root).before_start(self.plan, task)
            reasons += files_problems
        if task.status == "blocked" and (blocked := task.entries("Blocked")):
            m = names.TASK_HASH_RE.search(blocked[-1])
            if m and m.group("hash") == task.content_digest():
                reasons.append("nothing in the task changed since it was blocked — amend the task, change executor.model, or split it")
        _refuse(f"{task.short} cannot start", reasons)
        out = self._write(task, target, [f"- {names.ACCEPTANCE_HASH}: {task.acceptance_digest()}"])
        out += [f"warning: {w}" for w in files_warnings]
        out += [f"warning: {gap_warning(doc, paths)}" for doc, paths in self.plan.design_gaps(task)]
        for a, b, paths in self.plan.overlaps():
            if task.short in (a.short, b.short):
                other = b.short if a.short == task.short else a.short
                out.append(
                    f"warning: {other} also changes {', '.join(paths)} and neither depends on the other — "
                    f'add depends_on, or a Decision log line "order free with {other}"'
                )
        return out

    @staticmethod
    def _done_outcome(task: Task) -> bool:
        """Whether an Outcome of `done` or `done-with-concerns` follows the last start."""
        start = task.last_start()
        for i, text in task.entry_positions("Outcome"):
            m = names.OUTCOME_RE.match(text)
            if i > start and m and m.group("outcome") in names.DONE_OUTCOMES:
                return True
        return False

    def block(self, ref: str, reason: str) -> list[str]:
        task = self._task(ref)
        target = self._allowed("block", task)
        if not reason.strip():
            raise Refused("--reason is required: the next reader needs to know what it waits on")
        return self._write(task, target, [f"- Blocked: {reason.strip()} (task-sha256 {task.content_digest()})"])

    def done(self, ref: str) -> list[str]:
        task = self._task(ref)
        p = self.plan
        if task.is_meta(p):
            return self._meta_done(task)
        target = self._allowed("done", task)
        reasons: list[str] = self.findings_waits(task) if task.status == "in-review" else []
        if not task.has_filled_line("Verified"):
            reasons.append("the Progress Log has no filled `- Verified:` entry — paste the proof command and its literal output")
        if not self._done_outcome(task):
            reasons.append(
                "the Progress Log has no - Outcome: done or done-with-concerns since the last start — "
                "- Outcome: <outcome> — <summary>; by <executor-id | main>"
            )
        for n in task.unjudged():
            reasons.append(
                f"criterion {n} is judgement — - Verified: needs judgement {n}: <reviewer-id> — \"<verdict>\"; user <YYYY-MM-DD> — \"<the user's words>\""
            )
        if p.review_mode(task) == "required":
            reasons += self._review_gaps(task)
        reasons += [f"dependency {b} is not finished" for b in p.blockers(task)]
        reasons += self._conventions_waits(task)
        reasons += [f.message for f in FilesCheck(p.root).verify(task, "")]
        problems = branch_problems(p.dir)
        reasons += [f"check: {f}" for f in not_own_review(problems, p, task)]
        # The plans this task holds are closed by it (Q80 A): each one's own check, not only its status.
        for sub_dir in task.nested:
            sub_problems, _ = Checker(Plan(sub_dir)).run()
            reasons += [f"{sub_dir.name}: check: {f}" for f in sub_problems]
        if p.test_first(task) and (missing := task.before_missing()):
            reasons.append(
                "test-first: - Before: must come ahead of - Verified: and name criterion "
                f"{', '.join(map(str, missing))} as fails — <output tail> or guard — <why>"
            )
        if (hashes := task.entries(names.ACCEPTANCE_HASH)) and hashes[-1].strip() != task.acceptance_digest():
            reasons.append("the Acceptance section changed since the task started — plan.py block, amend it with the user, and start again")
        _refuse(f"{task.short} cannot be done", reasons)
        out = self._write(task, target)
        if (n := task.failed_since_start()) >= names.MAX_ATTEMPTS:
            out.append(f"warning: {n} failed attempts since the last start — tell the user what failed and why the last change holds")
        out += self._meta_next(task)
        return out

    def findings_waits(self, task: Task) -> list[str]:
        """Why `done` from in-review waits at an auto review step: each finding the newest Review
        line after the newest Review set counts (Critical + Important + Minor) needs `findings <n>`
        decided fix or record. [] with no such line — `done` refuses on it as before — or none to
        decide."""
        p = self.plan
        if p.step_mode("review", task) != "auto":
            return []
        since = max((i for i, _ in task.entry_positions(names.REVIEW_SET_LINE)), default=-1)
        reviews = [text for i, text in task.entry_positions("Review") if i > since and filled(text)]
        counts = names.REVIEW_COUNTS_RE.search(reviews[-1]) if reviews else None
        if counts is None:
            return []
        total = sum(int(n) for n in counts.groups())
        missing = [n for n in range(1, total + 1) if (d := task.decided(f"findings {n}")) is None or d.option not in ("fix", "record")]
        if not missing:
            return []
        return [names.DECIDED_FINDINGS.format(subject=task.short, numbers=", ".join(map(str, missing)), plan=display(p.dir), stage=f"{task.id}-findings")]

    def _meta_done(self, task: Task) -> list[str]:
        """not-started -> done for a meta task: only its parts are asked for, every one done."""
        p = self.plan
        if task.status != "not-started":
            raise Refused(f"{task.short} is {task.status!r}; a meta task goes from not-started to done when its parts are done")
        reasons = [f"part {b} is not finished" for b in p.blockers(task)]
        problems = branch_problems(p.dir)
        reasons += [f"check: {f}" for f in not_own_review(problems, p, task)]
        _refuse(f"{task.short} cannot be done", reasons)
        return self._write(task, "done") + self._meta_next(task)

    def _meta_next(self, task: Task) -> list[str]:
        """When this task closes the last open part of a meta task: say the meta task can close."""
        p = self.plan
        meta = p.task(new_id(task.key[:-1])) if len(task.key) > 1 else None
        if meta is None or meta.finished or not meta.is_meta(p):
            return []
        others = [p.task(x) for x in meta.parts(p) if x != task.id]
        if all(o is not None and o.finished for o in others):
            return [f"next: plan.py done {display(p.dir)} {meta.short} — its parts are done"]
        return []

    def review(self, ref: str) -> list[str]:
        """in-progress -> in-review: the task is verified and its reviewers are fixed for this round."""
        task = self._task(ref)
        target = self._allowed("review", task)
        p = self.plan
        mode = p.review_mode(task)
        # under on-request at an auto review step the council decides, per reviewer, whether it reviews
        decided = mode == "on-request" and p.step_mode("review", task) == "auto"
        if mode != "required" and not decided:
            raise Refused(f"{task.short}: review is not required for this task — plan.py done")
        reviewers = p.review_set(task)
        reasons: list[str] = []
        if decided:
            for r in reviewers:
                reasons += task_waits(p, task, "review", "review", f"review {r}", ("review", "skip"))
        back = task.last_line(names.BACK_FROM_REVIEW)
        if not any(i > back and filled(text) for i, text in task.entry_positions("Verified")):
            again = " since it came back from review" if back >= 0 else ""
            reasons.append(f"the Progress Log has no filled `- Verified:` entry{again} — the review comes after the proofs")
        reasons += self._conventions_waits(task)
        problems = branch_problems(p.dir)
        reasons += [f"check: {f}" for f in problems]
        _refuse(f"{task.short} cannot go to review", reasons)
        ids = reviewers
        if decided:
            ids = [r for r in reviewers if task.decided(f"review {r}").option == "review"]
            if reviewers and not ids:
                raise Refused(names.REVIEW_ALL_SKIPPED.format(subject=task.short))
        round_no = len(task.entries(names.REVIEW_SET_LINE)) + 1
        out = self._write(task, target, [f"- {names.REVIEW_SET_LINE}: {', '.join(ids) or 'none'}"])
        if ids:
            model = str(p.setting("plan.review.model", task) or names.DEFAULT_MODEL)
            on = "" if model == names.DEFAULT_MODEL else f" on model {model}"
            out.append(f"next: run {', '.join(ids)}{on} on the change (references/review.md); the `- Review:` line names each of them in `agents …`")
        else:
            why = "the Review set is empty" if agents.reviewer_ids() else "no review agent found"
            out.append(f"next: {why} — review by the concerns in references/review.md and fill the `- Review:` line")
        if round_no >= names.REVIEW_ROUNDS_NOTE:
            out.append(f"note: review round {round_no} — the loop is not converging: offer record ★, split or reopen (references/review.md)")
        return out

    def _review_gaps(self, task: Task) -> list[str]:
        """Why a task whose review is required cannot be done yet. Only a `- Review:` entry written
        after the last `- Review set:` counts: a line from an earlier round reviewed other code."""
        if task.status == "in-progress":
            return ["review is required for this task — run plan.py review first"]
        ids = task.review_set_ids()
        if ids is None:
            return ["no `- Review set:` line — run plan.py review"]
        if not ids and agents.reviewer_ids() and self.plan.review_set(task):
            return ["the Review set is none, but the task has reviewers — was the line written by hand? run plan.py start, then plan.py review"]
        since = max(i for i, _ in task.entry_positions(names.REVIEW_SET_LINE))
        reviews = [text for i, text in task.entry_positions("Review") if i > since and filled(text)]
        if not reviews:
            return ["no filled `- Review:` entry since the last `- Review set:` (review: required)"]
        last = reviews[-1]
        missing = [i for i in ids if not re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", last)]
        if missing:
            return [f"the `- Review:` line does not name {', '.join(missing)} from the Review set"]
        return []

    def drop(self, ref: str) -> list[str]:
        p = self.plan
        short = "_".join(ref.split("_")[:2])
        row, task = p.row(short), p.task(short)
        if row is None and task is None:
            raise Refused(f"no task or row {ref}")
        if task is not None and task.path.is_file():
            _refuse(f"{task.short} cannot be dropped", task_waits(p, task, "tasks", "drop", "menu", ("drop",)))
        out: list[str] = []
        if row is not None and not row.dropped and p.plan_approved and not stamp_holds(p.plan_path):
            raise Refused(names.PLAN_CHANGED_SINCE_APPROVAL)
        if task is not None:
            target = self._allowed("drop", task)
            out += self._write(task, target)
        if row is not None and not row.dropped:
            rewrite_rows(
                p.plan_path,
                lambda cells: ["| " + " | ".join([f"{names.STRIKE}{row.id}{names.STRIKE}"] + cells[1:]) + " |"]
                if not cells[0].strip().startswith(names.STRIKE) and canonical_id(cells[0].strip("~ ")) == canonical_id(short)
                else None,
            )
            append_revision(p.plan_path, f"Dropped {row.id}", "user's decision")
            if p.plan_approved:
                refresh_digest(p.plan_path)
            out.append(f"struck  {row.id} in plan.md section 3")
        out += [f"uncovered: {f.message}" for f in Checker(p.reload()).coverage()]
        return out


__all__ = ["Approvals", "Transitions", "Finding"]
