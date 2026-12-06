"""Every plan file is created here, from a hidden template, as a stamped draft the agent fills.

Each method returns the lines to report and raises Refused when it will not act. Nothing here
changes a status; that is transitions.py.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import spec
from .markdown import append_revision, as_list, parse_frontmatter, read, set_field, today, write
from .model import Plan, Refused, display
from .state import Index


class Templates:
    """The templates in scripts/.templates/. A missing one fails loudly with its path,
    because an installer that drops dot-folders would otherwise break every command quietly."""

    def __init__(self, folder: Path = spec.TEMPLATES_DIR):
        self.folder = folder

    def fill(self, name: str, **values: str) -> str:
        path = self.folder / name
        if not path.is_file():
            raise Refused(f"template missing: {path.as_posix()} — the skill's scripts/.templates/ folder was not installed")
        text = read(path).replace("{{YYYY-MM-DD}}", today())
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", value)
        return self.stamp(text)

    @staticmethod
    def stamp(text: str) -> str:
        """Set the draft stamp. Every template carries the field; one without it is a broken
        template, and saying so beats writing an unstamped file."""
        return set_field(text, spec.DRAFT_FIELD, today())


def titlecase(slug: str) -> str:
    return slug.replace("-", " ").capitalize()


def row_line(task_id: str, title: str, satisfies: list[str], depends_on: list[str]) -> str:
    return f"| {task_id} | {title} | {', '.join(satisfies) or '—'} | {', '.join(depends_on) or '—'} |"


def rewrite_rows(plan_path: Path, edit) -> None:
    """Apply `edit(cells) -> list[str] | None` to every task row of plan.md section 3.

    `edit` returns replacement lines, or None to keep the line as it is.
    """
    lines = read(plan_path).split("\n")
    out: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            inside = bool(re.match(r"^##\s+" + re.escape(spec.TASK_LIST_SECTION) + r"\s*$", line))
        if inside and line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 4 and spec.TASK_ID_RE.match(cells[0].strip("~ ")):
                replacement = edit(cells)
                if replacement is not None:
                    out.extend(replacement)
                    continue
        out.append(line)
    write(plan_path, "\n".join(out))


def task_gate(plan: Plan) -> str | None:
    """Why no task may be written or moved yet, or None."""
    if "tasks" not in plan.steps:
        return f"the route in policy.md is {plan.steps} — it does not include the `tasks` step"
    if not plan.research_approved:
        return "research.md is not approved — the research gate comes before any task"
    if (gate := plan.design_gate()) is not None:
        return gate
    if "plan" in plan.steps and not plan.plan_approved:
        return "plan.md is missing or still draft — the task list is approved before any task folder"
    return None


class Drafts:
    def __init__(self, templates: Templates | None = None):
        self.templates = templates or Templates()

    # --- plans

    def new_plan(self, name: str, root: str = spec.DEFAULT_PLANS_DIR, in_task: str | None = None, title: str | None = None) -> tuple[Path, list[str]]:
        if not spec.SLUG_RE.match(name):
            raise Refused(f"plan name must be kebab-case: {name!r}")
        brief = "none"
        task_dir = None
        if in_task:
            task_dir = Path(in_task)
            m = spec.TASK_DIR_RE.match(task_dir.name)
            if not m or not (task_dir / spec.TASK_FILE).is_file():
                raise Refused(f"--in needs a task folder task_NNN_<slug>/ holding {spec.TASK_FILE}: {task_dir}")
            if any(d.is_dir() and d.name.startswith(spec.PLAN_DIR_PREFIX) for d in task_dir.iterdir()):
                raise Refused(f"{task_dir} already holds a plan")
            plan_dir = task_dir / f"plan-{m.group(1)}-{name}"
            brief = f"../{spec.TASK_FILE}"
        else:
            plan_dir = Path(root) / f"plan-{name}"
        for existing in (spec.POLICY_FILE, spec.RESEARCH_FILE, spec.PLAN_FILE):
            if (plan_dir / existing).exists():
                raise Refused(f"refusing to overwrite: {display(plan_dir / existing)} already exists")
        policy = self.templates.fill("policy.template.md", **{"plan-name": plan_dir.name})
        research = self.templates.fill(
            "research.template.md", **{"plan-name": plan_dir.name, "Title": title or titlecase(name), "brief": brief}
        )
        plan_dir.mkdir(parents=True, exist_ok=True)
        write(plan_dir / spec.POLICY_FILE, policy)
        write(plan_dir / spec.RESEARCH_FILE, research)
        out = [
            f"created {display(plan_dir)}/{spec.POLICY_FILE}   (route proposed: [research, plan, tasks], review required; decided: pending)",
            f"created {display(plan_dir)}/{spec.RESEARCH_FILE} (status: draft, brief: {brief})",
        ]
        if task_dir is not None:
            task_md = task_dir / spec.TASK_FILE
            meta, _ = parse_frontmatter(read(task_md))
            deps = as_list(meta.get("depends_on")) + [plan_dir.name]
            write(task_md, set_field(read(task_md), "depends_on", f"[{', '.join(deps)}]"))
            out.append(f"updated {display(task_md)}: depends_on {deps}")
            parent = task_dir.parent.parent
            if (parent / spec.POLICY_FILE).exists():
                Index.sync(Plan(parent))
        return plan_dir, out

    def design_doc(self, plan: Plan, title: str | None = None) -> list[str]:
        if plan.design_path.exists():
            raise Refused(f"refusing to overwrite: {display(plan.design_path)} already exists")
        if "design" not in plan.steps:
            raise Refused(f"the route in policy.md is {plan.steps} — it does not include the `design` step")
        if not plan.research_approved:
            raise Refused("research.md is not approved — the research gate comes before design.md")
        title = title or titlecase(plan.name.removeprefix(spec.PLAN_DIR_PREFIX))
        write(plan.design_path, self.templates.fill("design.template.md", **{"plan-name": plan.name, "Title": title}))
        return [f"created {display(plan.design_path)} (status: draft)"]

    def plan_doc(self, plan: Plan, title: str | None = None) -> list[str]:
        if plan.plan_path.exists():
            raise Refused(f"refusing to overwrite: {display(plan.plan_path)} already exists")
        if "plan" not in plan.steps:
            raise Refused(f"the route in policy.md is {plan.steps} — it does not include the `plan` step")
        if not plan.research_approved:
            raise Refused("research.md is not approved — the research gate comes before plan.md")
        if (gate := plan.design_gate()) is not None:
            raise Refused(gate)
        title = title or titlecase(plan.name.removeprefix(spec.PLAN_DIR_PREFIX))
        write(plan.plan_path, self.templates.fill("plan.template.md", **{"plan-name": plan.name, "Title": title}))
        return [f"created {display(plan.plan_path)} (status: draft)"]

    # --- tasks

    def task_text(self, number: int, slug: str, satisfies: list[str], depends_on: list[str]) -> str:
        return self.templates.fill(
            "task.template.md",
            NNN=f"{number:03d}",
            Title=titlecase(slug),
            satisfies=", ".join(satisfies),
            depends_on=", ".join(depends_on),
        )

    def task(self, plan: Plan, slug: str, row_ref: str | None = None, satisfies: list[str] | None = None, depends_on: list[str] | None = None) -> list[str]:
        if not spec.SLUG_RE.match(slug):
            raise Refused(f"slug must be kebab-case: {slug!r}")
        if (reason := task_gate(plan)) is not None:
            raise Refused(reason)
        if "plan" in plan.steps:
            # The approved task list is the source: number, REQs and dependencies come from its
            # row, so the folder cannot drift from what the user approved.
            if not row_ref:
                raise Refused("--row task_NNN is required: the task comes from a row of plan.md section 3")
            row = plan.row(row_ref)
            if row is None:
                raise Refused(f"plan.md section 3 has no row {row_ref}")
            if row.dropped:
                raise Refused(f"{row.id} is struck as dropped in plan.md")
            if plan.task(row.id) is not None:
                raise Refused(f"{row.id} is already written: {plan.task(row.id).name}")
            if satisfies and set(satisfies) != set(row.satisfies):
                raise Refused(f"--satisfies {satisfies} differs from the row's {row.satisfies}")
            number, sat, deps = int(row.id[5:]), row.satisfies, row.depends_on
        else:
            if not satisfies:
                raise Refused("--satisfies REQ-NNN is required: a task traces to the requirements it delivers")
            used = plan.used_numbers()
            number = max(used) + 1 if used else 1
            sat, deps = satisfies, depends_on or []
        unknown = [r for r in sat if plan.reqs and r not in plan.reqs]
        if unknown:
            raise Refused(f"research.md does not define {', '.join(unknown)}")
        if not sat:
            raise Refused("the task would satisfy no REQ")
        folder = plan.tasks_dir / f"task_{number:03d}_{slug}"
        text = self.task_text(number, slug, sat, deps)
        folder.mkdir(parents=True, exist_ok=True)
        write(folder / spec.TASK_FILE, text)
        out = [f"created {display(folder / spec.TASK_FILE)}"]
        out += [f"sync: {n}" for n in Index.sync(plan.reload())]
        return out

    def split(self, plan: Plan, task_ref: str, part_specs: list[str]) -> list[str]:
        if (reason := task_gate(plan)) is not None:
            raise Refused(reason)
        parts: list[tuple[str, list[str]]] = []
        for part in part_specs:
            slug, sep, reqs = part.partition("=")
            ids = [r.strip() for r in reqs.split(",") if r.strip()]
            if not sep or not spec.SLUG_RE.match(slug) or not ids or not all(spec.REQ_ID_RE.match(r) for r in ids):
                raise Refused(f"each part is <kebab-slug>=REQ-NNN[,REQ-NNN]: {part!r}")
            parts.append((slug, ids))
        if len(parts) < 2:
            raise Refused("a split has at least two parts")

        short = "_".join(task_ref.split("_")[:2])
        row, task = plan.row(short), plan.task(short)
        if row is None and task is None:
            raise Refused(f"no task or row {task_ref}")
        if task is not None and task.finished:
            raise Refused(f"{task.name} is {task.status} — a finished task is not split")
        if task is not None and task.nested:
            raise Refused(f"{task.name} holds its own plan — split inside that plan instead")
        original = set(row.satisfies if row else task.satisfies)
        for slug, ids in parts:
            if not set(ids) <= original:
                raise Refused(f"part {slug} claims {sorted(set(ids) - original)}, which {short} does not carry")
        covered = {r for _, ids in parts for r in ids}
        if covered != original:
            raise Refused(f"the parts leave {sorted(original - covered)} uncovered; together they must carry {sorted(original)}")

        depends = row.depends_on if row else task.task_deps
        used = plan.used_numbers()
        numbers = [int(short[5:])]
        nxt = max(used) + 1
        for _ in parts[1:]:
            numbers.append(nxt)
            nxt += 1
        new_ids = [f"task_{n:03d}" for n in numbers]
        out: list[str] = []

        if row is not None:
            def edit(cells: list[str]) -> list[str] | None:
                rid = cells[0].strip("~ ")
                if rid == short:
                    return [row_line(i, titlecase(s), ids, depends) for i, (s, ids) in zip(new_ids, parts)]
                deps = [d.strip() for d in cells[3].split(",") if spec.TASK_ID_RE.match(d.strip())]
                if short in deps:
                    deps = [x for d in deps for x in (new_ids if d == short else [d])]
                    return ["| " + " | ".join(cells[:3] + [", ".join(deps)] + cells[4:]) + " |"]
                return None

            rewrite_rows(plan.plan_path, edit)
            if not append_revision(plan.plan_path, f"Split {short} into {', '.join(new_ids)}", "user's choice of split"):
                out.append(f"note: plan.md has no {spec.REVISION_SECTION!r} table — log the split by hand")

        if task is not None:
            first = plan.tasks_dir / f"{new_ids[0]}_{parts[0][0]}"
            if first != task.dir:
                task.dir.rename(first)
            text = read(first / spec.TASK_FILE)
            text = set_field(text, "satisfies", f"[{', '.join(parts[0][1])}]")
            text = set_field(text, "status", "not-started")
            write(first / spec.TASK_FILE, text)
            out.append(f"kept    {display(first / spec.TASK_FILE)} (status: not-started — re-elaborate it for its part)")
            for (slug, ids), number in zip(parts[1:], numbers[1:]):
                folder = plan.tasks_dir / f"task_{number:03d}_{slug}"
                folder.mkdir(parents=True, exist_ok=True)
                write(folder / spec.TASK_FILE, self.task_text(number, slug, ids, depends))
                out.append(f"created {display(folder / spec.TASK_FILE)}")
        for other in plan.tasks:
            if other.short != short and short in other.task_deps:
                deps = [x for d in other.depends_on for x in (new_ids if d == short else [d])]
                write(other.path, set_field(read(other.path), "depends_on", f"[{', '.join(deps)}]"))
                out.append(f"rewired {other.name}: depends_on {deps}")
        out.append(f"split {short} -> {', '.join(new_ids)}")
        out += [f"sync: {n}" for n in Index.sync(plan.reload())]
        return out

    # --- verdicts

    def acceptance(self, plan: Plan, scope: str) -> list[str]:
        if not spec.ACCEPT_SCOPE_RE.match(scope):
            raise Refused(f"scope must be `all`, `task_001` or `task_001-task_003`: {scope!r}")
        path = plan.dir / f"acceptance-{scope}.md"
        if path.exists():
            raise Refused(
                f"refusing to overwrite: {display(path)} already exists — a repeated accept updates that "
                "file: rerun every proof in its table now and rewrite the evidence and the verdict there"
            )
        label = "whole plan" if scope == "all" else scope
        write(path, self.templates.fill("acceptance.template.md", **{"plan-name": plan.name, "scope": label}))
        return [f"created {display(path)} (verdict: NOT ACCEPTED)"]
