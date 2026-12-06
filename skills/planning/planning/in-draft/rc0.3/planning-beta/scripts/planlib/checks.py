"""The read-only check across a plan tree. Every finding is reported in one run.

What it leaves alone, so it does not cry wolf: free prose (beyond a short English phrase list),
Files cells that are not plainly a path, the Files of any task that is not `done`, and whether a
status was set by hand.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import spec
from .markdown import as_list, extract_block, parse_frontmatter, placeholder_lines, read, section, table_rows
from .model import Plan, Task, display, find_cycles
from .state import Index


@dataclass(frozen=True)
class Finding:
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.where}: {self.message}" if self.where else self.message


class FilesCheck:
    """A done task's Files against the disk, each task on its own: create, modify and touch
    expect the path to exist, delete expects it gone. Paths resolve from the plan root."""

    def __init__(self, root: Path):
        self.root = root

    def verify(self, task: Task, where: str) -> list[Finding]:
        out: list[Finding] = []
        for entry in task.files():
            exists = (self.root / entry.path).exists()
            if entry.expected_exists() and not exists:
                out.append(Finding(where, f"Files says {entry.action} {entry.path}, which does not exist under {display(self.root)}"))
            elif not entry.expected_exists() and exists:
                out.append(Finding(where, f"Files says delete {entry.path}, which still exists under {display(self.root)}"))
        return out


class Checker:
    def __init__(self, plan: Plan):
        self.plan = plan
        self.files = FilesCheck(plan.root)

    def run(self) -> tuple[list[Finding], list[str]]:
        """(problems, warnings) for this plan and every plan nested in its tasks."""
        p = self.plan
        problems: list[Finding] = []
        warnings: list[str] = []
        problems += self.policy()
        problems += self.research()
        problems += self.route_drift()
        problems += self.design_doc()
        problems += self.plan_doc()
        if p.tasks or p.tasks_dir.is_dir():
            problems += self.tasks()
        if p.tasks:
            problems += self.generated()
        problems += self.coverage()
        problems += self.acceptance()
        problems += self.stamps()
        if p.depth == spec.DEPTH_WARN + 1:
            warnings.append(f"{display(p.dir)}: plans are nested {p.depth} deep — past {spec.DEPTH_WARN}")
        for t in p.tasks:
            for sub_dir in t.nested:
                sub_problems, sub_warnings = Checker(Plan(sub_dir)).run()
                rel = f"tasks/{t.name}/{sub_dir.name}"
                problems += [Finding(f"{rel}/{f.where}" if f.where else rel, f.message) for f in sub_problems]
                warnings += sub_warnings
        return problems, warnings

    # --- documents

    def policy(self) -> list[Finding]:
        p, w = self.plan, spec.POLICY_FILE
        if not p.policy_path.exists():
            return [Finding(w, "missing — the route was never settled with the user")]
        if not p.policy_meta:
            return [Finding(w, "no frontmatter (expected type/plan/decided/steps/review/drafted)")]
        out: list[Finding] = []
        steps = as_list(p.policy_meta.get("steps"))
        if not steps:
            out.append(Finding(w, "steps is empty — a route has at least [research]"))
        else:
            unknown = [s for s in steps if s not in spec.STEPS]
            if unknown:
                out.append(Finding(w, f"steps has unknown value(s) {', '.join(unknown)}; allowed: {', '.join(spec.STEPS)}"))
            elif steps[0] != "research":
                out.append(Finding(w, f"steps starts with {steps[0]!r} — every route starts with research"))
            elif steps != [s for s in spec.STEPS if s in steps]:
                # A subsequence, not a prefix: `design`, `plan` and `tasks` are each optional; only
                # the order is fixed, because a task list cannot precede the plan that holds it.
                out.append(Finding(w, f"steps is {steps}; the order is fixed as {spec.STEPS}, though later steps may be left out"))
        if p.policy_meta.get("review") not in spec.REVIEWS:
            out.append(Finding(w, f"review is {p.policy_meta.get('review')!r}; expected one of {', '.join(spec.REVIEWS)}"))
        decided = p.policy_meta.get("decided")
        if p.research_approved and (decided is None or str(decided) == spec.PENDING):
            out.append(Finding(w, "research.md is approved but `decided:` is still pending — `plan.py approve research` records the route by date"))
        default = p.steps == spec.DEFAULT_STEPS and p.review == "required"
        if not default and not self.route_reason():
            out.append(Finding(w, f"the route differs from the default ({spec.DEFAULT_STEPS}, review required) but `**Why this route:**` is empty"))
        return out

    def route_reason(self) -> str:
        body = self.plan.policy_body
        at = body.find(spec.ROUTE_REASON)
        if at == -1:
            return ""
        line = body[at + len(spec.ROUTE_REASON) :].split("\n", 1)[0].strip()
        return "" if line.startswith("[") else line

    def research(self) -> list[Finding]:
        p, w = self.plan, spec.RESEARCH_FILE
        if not p.research_path.exists():
            return [Finding(w, "missing — every route starts with research")]
        if not p.research_meta:
            return [Finding(w, "no frontmatter (expected type/plan/status/confidence/brief/updated/drafted)")]
        out: list[Finding] = []
        meta = p.research_meta
        if meta.get("status") not in spec.DOC_STATUSES:
            out.append(Finding(w, f"status is {meta.get('status')!r}; expected draft or approved"))
        if meta.get("confidence") not in spec.CONFIDENCE:
            out.append(Finding(w, f"confidence is {meta.get('confidence')!r}; expected one of {', '.join(spec.CONFIDENCE)}"))
        if p.research_approved and meta.get("confidence") == "Low":
            out.append(Finding(w, "approved with confidence Low — Low means research is not finished"))
        if p.research_approved and (left := placeholder_lines(p.research_body)):
            out.append(Finding(w, f"approved but still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}"))
        brief = meta.get("brief")
        if brief not in (None, "none") and not (p.dir / str(brief)).is_file():
            out.append(Finding(w, f"brief is {brief!r}, which does not exist"))
        if spec.NESTED_RE.match(p.name) and brief in (None, "none"):
            out.append(Finding(w, "this plan lives in a task folder but has no `brief: ../task.md`"))
        if not p.research_approved and (p.design_path.exists() or p.plan_path.exists() or p.tasks):
            out.append(Finding(w, "still draft, but design.md, plan.md or task folders already exist — the research gate was skipped"))
        if (p.plan_path.exists() or p.tasks) and not p.req_section.strip():
            out.append(Finding(w, f"no section {spec.REQ_SECTION!r} — the heading was renamed, so coverage is silently empty"))
        elif (p.plan_path.exists() or p.tasks) and not p.reqs:
            out.append(Finding(w, f"section {spec.REQ_SECTION!r} declares no **REQ-NNN** id, so nothing can be traced"))
        return out

    def route_drift(self) -> list[Finding]:
        p = self.plan
        out: list[Finding] = []
        if not p.policy_path.exists():
            return out
        if p.design_path.exists() and "design" not in p.steps:
            out.append(Finding(spec.DESIGN_FILE, "exists but the route does not include the `design` step — the route was widened silently"))
        if p.plan_path.exists() and "plan" not in p.steps:
            out.append(Finding(spec.PLAN_FILE, "exists but the route does not include the `plan` step — the route was widened silently"))
        if p.tasks and "tasks" not in p.steps:
            out.append(Finding("tasks", "task folders exist but the route does not include the `tasks` step — the route was widened silently"))
        return out

    def design_doc(self) -> list[Finding]:
        p, w = self.plan, spec.DESIGN_FILE
        out: list[Finding] = []
        if "design" not in p.steps:
            return out
        if (p.plan_path.exists() or p.tasks) and not p.design_approved:
            out.append(Finding(w, "plan.md or task folders exist but design.md is missing or still draft — the design gate was skipped"))
        if not p.design_path.exists():
            return out
        if not p.design_meta:
            out.append(Finding(w, "no frontmatter (expected type/plan/status/updated/drafted)"))
        elif p.design_meta.get("status") not in spec.DOC_STATUSES:
            out.append(Finding(w, f"status is {p.design_meta.get('status')!r}; expected draft or approved"))
        if p.design_approved and (left := placeholder_lines(p.design_body)):
            out.append(Finding(w, f"approved but still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}"))
        return out

    def plan_doc(self) -> list[Finding]:
        p, w = self.plan, spec.PLAN_FILE
        out: list[Finding] = []
        if "plan" in p.steps and p.tasks and not p.plan_approved:
            out.append(Finding(w, "task folders exist but plan.md is missing or still draft — no task was authorised"))
        if "plan" not in p.steps or not p.plan_path.exists():
            return out
        if p.plan_approved and (left := placeholder_lines(p.plan_body)):
            out.append(Finding(w, f"approved but still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}"))
        if not p.plan_meta:
            out.append(Finding(w, "no frontmatter (expected type/plan/status/updated/drafted)"))
        elif p.plan_meta.get("status") not in spec.DOC_STATUSES:
            out.append(Finding(w, f"status is {p.plan_meta.get('status')!r}; expected draft or approved"))
        if spec.BEGIN not in p.plan_body:
            out.append(Finding(w, "section 4 has no BEGIN/END GENERATED markers — counts cannot be synced"))
        if not section(p.plan_body, spec.TASK_LIST_SECTION).strip():
            out.append(Finding(w, f"no section {spec.TASK_LIST_SECTION!r} — the heading was renamed, so the task list cannot be read"))
        ids = [r.id for r in p.rows]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            out.append(Finding(w, f"{dup} is listed more than once"))
        for r in p.rows:
            for req in r.satisfies:
                if p.reqs and req not in p.reqs:
                    out.append(Finding(w, f"{r.id} satisfies {req}, which research.md does not define"))
        return out

    # --- tasks

    def tasks(self) -> list[Finding]:
        p = self.plan
        out: list[Finding] = []
        for stray in sorted(p.tasks_dir.glob("task_*.md")):
            out.append(Finding(f"tasks/{stray.name}", "a task is a folder `task_NNN_<slug>/task.md`, not a file"))
        for t in p.tasks:
            out += self.task(t)
        graph = {t.short: list(t.task_deps) for t in p.tasks}
        for r in p.rows:
            graph.setdefault(r.id, list(r.depends_on))
        for cycle in find_cycles(graph):
            out.append(Finding("", "dependency cycle: " + " -> ".join(cycle)))
        return out

    def task(self, t: Task) -> list[Finding]:
        p = self.plan
        where = f"tasks/{t.name}"
        out: list[Finding] = []
        add = lambda message: out.append(Finding(where, message))  # noqa: E731
        if not spec.TASK_DIR_RE.match(t.name):
            add("folder name must be task_NNN_<kebab-slug>")
        if not t.path.is_file():
            add(f"no {spec.TASK_FILE} — the folder holds no task")
            return out
        if not t.meta:
            add(f"{spec.TASK_FILE} has no frontmatter — status cannot be read")
            return out
        if t.status not in spec.STATUSES:
            add(f"status {t.status!r} is not one of {'/'.join(spec.STATUSES)}")
        if not t.deliverable:
            add("no `> deliverable` line under the H1 — the index has nothing to show")
        if not t.satisfies and t.status != "dropped":
            add("satisfies is empty — a task tracing to no REQ is scope creep")
        for req in t.satisfies:
            if p.reqs and req not in p.reqs:
                add(f"satisfies {req}, which research.md section 5 does not define")
        for dep in t.task_deps:
            if p.task(dep) is None and p.row(dep) is None:
                add(f"depends_on {dep}, which is neither a task nor a row")
        for dep in t.plan_deps:
            if not (t.dir / dep).is_dir():
                add(f"depends_on {dep}, which is not a folder inside this task")
        for sub in t.nested:
            m = spec.NESTED_RE.match(sub.name)
            if not m or int(m.group(1)) != t.number:
                add(f"{sub.name}: a plan inside task_{t.number:03d} is named plan-{t.number:03d}-<slug>")
            if sub.name not in t.plan_deps:
                add(f"holds {sub.name} but does not depend on it")
        if not t.acceptance.strip() and t.status != "dropped":
            add("Acceptance / Verification is empty — nothing states what would prove this task")

        row = p.row(t.short)
        if row is None and "plan" in p.steps and p.plan_path.exists():
            add("has no row in plan.md section 3 — the task list is the approved artifact")
        if row is not None:
            if set(row.satisfies) != set(t.satisfies):
                add(f"satisfies {t.satisfies} but its row in plan.md says {row.satisfies}")
            if set(row.depends_on) != set(t.task_deps):
                add(f"depends_on {t.task_deps} but its row in plan.md says {row.depends_on}")
            if row.dropped and t.status != "dropped":
                add(f"its row is struck as dropped but status is {t.status!r}")

        if t.status != "dropped":
            if not t.files():
                add("the Files table names no readable path — a cold reader cannot tell what to open")
            for phrase in t.leans_on_the_conversation():
                add(f'the body says "{phrase}" — it points at a conversation the executing agent has not had')

        if t.status == "done":
            if not t.has_filled_line("Verified"):
                add("status is done but the Progress Log has no filled `- Verified:` entry")
            if p.review == "required" and not t.has_filled_line("Review"):
                add("status is done but the Progress Log has no filled `- Review:` entry (review: required)")
            for state in p.blockers(t):
                add(f"is done, but its dependency {state} is not finished")
            out += self.files.verify(t, where)
        return out

    def coverage(self) -> list[Finding]:
        """WHEN a requirement exists that no task and no listed row carries."""
        p = self.plan
        if "tasks" not in p.steps or not p.reqs:
            return []
        if not p.tasks and not p.plan_path.exists():
            return []
        covered = {req for t in p.tasks if t.status != "dropped" for req in t.satisfies}
        covered |= p.listed_satisfies()
        return [Finding(spec.RESEARCH_FILE, f"{req} is defined but no task carries it") for req in p.reqs if req not in covered]

    def acceptance(self) -> list[Finding]:
        """WHEN a verdict claims more than its own table shows. NOT ACCEPTED claims nothing."""
        out: list[Finding] = []
        for path in self.plan.acceptances():
            meta, body = parse_frontmatter(read(path))
            verdict = meta.get("verdict")
            w = path.name
            if verdict not in spec.VERDICTS:
                out.append(Finding(w, f"verdict is {verdict!r}; expected one of {', '.join(spec.VERDICTS)}"))
                continue
            if verdict == "NOT ACCEPTED":
                continue
            if left := placeholder_lines(body):
                out.append(Finding(w, f"verdict is {verdict} but `{{{{...}}}}` remain on body line(s) {', '.join(map(str, left[:8]))}"))
            scope = section(body, spec.ACCEPT_SECTION)
            if not scope.strip():
                out.append(Finding(w, f"no section {spec.ACCEPT_SECTION!r} — the heading was renamed, so no row can be read"))
                continue
            rows = [r for r in table_rows(scope) if r[0] not in ("REQ", "") and not r[0].startswith("---")]
            if not rows:
                out.append(Finding(w, f"verdict is {verdict} but the scope table has no requirement rows"))
            elif verdict == "ACCEPTED":
                failing = [r[0] for r in rows if r[-1].strip("* ").upper() != "PASS"]
                if failing:
                    out.append(Finding(w, f"verdict is ACCEPTED but {', '.join(failing)} is not PASS"))
        return out

    def generated(self) -> list[Finding]:
        p = self.plan
        out: list[Finding] = []
        index_path = p.tasks_dir / spec.INDEX_FILE
        fresh = Index.comparable(Index.render(p.tasks))
        w = f"tasks/{spec.INDEX_FILE}"
        if not index_path.exists():
            out.append(Finding(w, "missing — run `plan.py sync`"))
        else:
            current = extract_block(read(index_path))
            if current is None:
                out.append(Finding(w, "no BEGIN/END GENERATED markers — cannot verify sync"))
            elif Index.comparable(current) != fresh:
                out.append(Finding(w, "out of sync with task frontmatter — run `plan.py sync`"))
        if p.plan_path.exists():
            current = extract_block(read(p.plan_path))
            if current is not None and current.strip("\n") != Index.counts(p.tasks):
                out.append(Finding(spec.PLAN_FILE, "section 4 counts are out of sync with task frontmatter — run `plan.py sync`"))
        return out

    def stamps(self) -> list[Finding]:
        """WHEN a plan file lacks the stamp drafts.py writes: it was written around the script.

        A presence check, deliberately: it catches a file written by hand from memory, not one
        whose author copied the stamp line on purpose.
        """
        out: list[Finding] = []
        for path in self.plan.documents():
            meta, _ = parse_frontmatter(read(path))
            stamp = meta.get(spec.DRAFT_FIELD)
            if not (isinstance(stamp, str) and spec.DATE_RE.match(stamp)):
                rel = path.relative_to(self.plan.dir).as_posix()
                out.append(Finding(rel, f"no `{spec.DRAFT_FIELD}:` stamp — the file was not created by plan.py; recreate it with the plan.py command for it and move its content in"))
        return out
