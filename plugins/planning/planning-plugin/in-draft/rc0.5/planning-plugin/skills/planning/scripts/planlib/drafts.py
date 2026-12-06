"""Every plan file is created here, from a hidden template, as a stamped draft the agent fills.

Each method returns the lines to report and raises Refused when it will not act. Nothing here
changes a status; that is transitions.py.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import names
from .markdown import append_revision, as_list, get_path, parse_frontmatter, put_field, read, refresh_digest, section, set_field, stamp_holds, today, write
from .model import Plan, Refused, canonical_id, design_links, display, new_id, task_key


class Templates:
    """The templates in scripts/.templates/. A missing one fails loudly with its path,
    because an installer that drops dot-folders would otherwise break every command quietly."""

    def __init__(self, folder: Path = names.TEMPLATES_DIR):
        self.folder = folder

    def fill(self, name: str, stamp: bool = True, **values: str) -> str:
        """The template `name` with today's date and the named slots filled, stamped as a draft;
        `stamp=False` for a template with no frontmatter (spec.md), whose record carries the stamp."""
        path = self.folder / name
        if not path.is_file():
            raise Refused(f"template missing: {path.as_posix()} — the skill's scripts/.templates/ folder was not installed")
        text = read(path).replace("{{YYYY-MM-DD}}", today())
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", value)
        return self.stamp(text) if stamp else text

    @staticmethod
    def stamp(text: str) -> str:
        """Set the draft stamp. Every template carries the field; one without it is a broken
        template, and saying so beats writing an unstamped file."""
        return set_field(text, names.DRAFT_FIELD, today())


def write_design_log(plan: Plan) -> None:
    """Rewrite design/log.md from the decision files as they are on disk now. Nothing on a route
    without design or before design/ exists."""
    fresh = plan.reload()
    if "design" in fresh.steps and fresh.design.dir.is_dir():
        write(fresh.design.log_path, fresh.design.log_text(fresh.name))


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
            inside = bool(re.match(r"^##\s+" + re.escape(names.TASK_LIST_SECTION) + r"\s*$", line))
        if inside and line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 4 and names.TASK_ID_RE.match(cells[0].strip("~ ")):
                replacement = edit(cells)
                if replacement is not None:
                    out.extend(replacement)
                    continue
        out.append(line)
    write(plan_path, "\n".join(out))


def append_row(plan_path: Path, line: str) -> None:
    """Insert `line` after the last table line of plan.md section 3."""
    lines = read(plan_path).split("\n")
    inside = False
    last = None
    for i, ln in enumerate(lines):
        if ln.startswith("## "):
            inside = bool(re.match(r"^##\s+" + re.escape(names.TASK_LIST_SECTION) + r"\s*$", ln))
        if inside and ln.strip().startswith("|"):
            last = i
    if last is None:
        raise Refused(f"plan.md has no table in section {names.TASK_LIST_SECTION!r} to add a row to")
    lines.insert(last + 1, line)
    write(plan_path, "\n".join(lines))


def task_gate(plan: Plan) -> str | None:
    """Why no task may be written or moved yet, or None."""
    if "tasks" not in plan.steps:
        return f"the route in policy.md is {plan.steps} — it does not include the `tasks` step"
    if not plan.research_approved:
        return "research.md is not approved — the research gate comes before any task"
    if (gate := plan.spec_gate()) is not None:
        return gate
    if (gate := plan.design_gate()) is not None:
        return gate
    if (gate := plan.conventions_gate()) is not None:
        return gate
    if "plan" in plan.steps and not plan.plan_approved:
        return "plan.md is missing or still draft — the task list is approved before any task folder"
    return None


class Drafts:
    def __init__(self, templates: Templates | None = None):
        self.templates = templates or Templates()

    # --- plans

    def new_plan(self, name: str, root: str = names.DEFAULT_PLANS_DIR, in_task: str | None = None, title: str | None = None) -> tuple[Path, list[str]]:
        if not names.SLUG_RE.match(name):
            raise Refused(f"plan name must be kebab-case: {name!r}")
        brief = "none"
        task_dir = None
        if in_task:
            task_dir = Path(in_task)
            m = names.TASK_DIR_RE.match(task_dir.name)
            if not m or not (task_dir / names.TASK_FILE).is_file():
                raise Refused(f"--in needs a task folder task_NNN_<slug>/ holding {names.TASK_FILE}: {task_dir}")
            if any(d.is_dir() and d.name.startswith(names.PLAN_DIR_PREFIX) for d in task_dir.iterdir()):
                raise Refused(f"{task_dir} already holds a plan")
            # NNN is the first number of the task id, three digits: task_1 and task_001 both hold
            # plan-001-<name>, the name `NESTED_RE` and the check expect.
            plan_dir = task_dir / f"plan-{task_key(task_dir.name)[0]:03d}-{name}"
            brief = f"../{names.TASK_FILE}"
        else:
            plan_dir = Path(root) / f"plan-{name}"
        for existing in (names.POLICY_FILE, names.RESEARCH_FILE, names.PLAN_FILE):
            if (plan_dir / existing).exists():
                raise Refused(f"refusing to overwrite: {display(plan_dir / existing)} already exists")
        policy = self.templates.fill("policy.template.md", **{"plan-name": plan_dir.name})
        research = self.templates.fill(
            "research.template.md", **{"plan-name": plan_dir.name, "Title": title or titlecase(name), "brief": brief}
        )
        # A plans folder made here is announced, so a plan never lands unnoticed in a new folder.
        plans_root = None if task_dir is not None else Path(root)
        new_root = plans_root is not None and not plans_root.exists()
        plan_dir.mkdir(parents=True, exist_ok=True)
        write(plan_dir / names.POLICY_FILE, policy)
        write(plan_dir / names.RESEARCH_FILE, research)
        route, _ = parse_frontmatter(policy)  # what the file holds, so the line cannot drift from it
        out = [f"created {plans_root.resolve()} (it did not exist)"] if new_root else []
        out += [
            f"plan folder: {plan_dir.resolve()}",
            f"created {display(plan_dir)}/{names.POLICY_FILE}   (steps [{', '.join(as_list(get_path(route, 'plan.steps')))}], "
            f"review {get_path(route, 'plan.review.mode')}, reviewers [{', '.join(as_list(get_path(route, 'plan.review.reviewers')))}], "
            f"cold-read {get_path(route, 'plan.cold-read.mode')}, executor {get_path(route, 'plan.executor.agent')}; decided: {route.get('decided')})",
            f"created {display(plan_dir)}/{names.RESEARCH_FILE} (status: draft, brief: {brief})",
        ]
        if task_dir is not None:
            task_md = task_dir / names.TASK_FILE
            meta, _ = parse_frontmatter(read(task_md))
            deps = as_list(meta.get("depends_on")) + [plan_dir.name]
            write(task_md, set_field(read(task_md), "depends_on", f"[{', '.join(deps)}]"))
            out.append(f"updated {display(task_md)}: depends_on {deps}")
        return plan_dir, out

    def spec_doc(self, plan: Plan, capability: str, title: str | None = None) -> list[str]:
        """Create spec/<capability>/spec.md, what one capability of the output does, in the OpenSpec
        grammar, and record.md beside it, which holds its status, approval hash and Revision Log. A
        capability may be added at any time after the research gate; the spec gate then holds every
        later step until it is approved."""
        if not names.CAPABILITY_RE.match(capability):
            raise Refused(f"capability must be a kebab-case path, e.g. identity/user-auth: {capability!r}")
        last = capability.rsplit("/", 1)[-1]
        if last.endswith("-gate"):
            raise Refused("capability names may not end in -gate: the council reads it as the gate")
        if last == "gate":
            raise Refused("the capability name gate is taken: the council reads spec-gate as a gate")
        if "spec" not in plan.steps:
            raise Refused(f"the route in policy.md is {plan.steps} — it does not include the `spec` step")
        if not plan.research_approved:
            raise Refused("research.md is not approved — the research gate comes before any spec file")
        folder = plan.spec.dir / capability
        spec, record = folder / names.SPEC_FILE, folder / names.SPEC_RECORD
        for path in (spec, record):
            if path.exists():
                raise Refused(f"refusing to overwrite: {display(path)} already exists")
        folder.mkdir(parents=True, exist_ok=True)
        write(spec, self.templates.fill("spec.template.md", stamp=False, Title=title or titlecase(last)))
        write(record, self.templates.fill("spec-record.template.md", **{"plan-name": plan.name, "capability": capability}))
        return [f"created {display(spec)} and {display(record)} (status: draft)"]

    def design_doc(self, plan: Plan, slug: str, title: str | None = None, supersedes: str | None = None, light: bool = False) -> list[str]:
        """Create the next design decision, design/NNN-<slug>.md, full or `light`. A decision may be
        added at any time, also after plan.md or task folders exist; the design gate then holds
        until it is approved."""
        if not names.SLUG_RE.match(slug):
            raise Refused(f"slug must be kebab-case: {slug!r}")
        if "design" not in plan.steps:
            raise Refused(f"the route in policy.md is {plan.steps} — it does not include the `design` step")
        if not plan.research_approved:
            raise Refused("research.md is not approved — the research gate comes before any design decision")
        if (gate := plan.spec_gate()) is not None:
            raise Refused(gate)
        design = plan.design
        for doc in design.docs:
            if design.stem_re.match(doc.path.stem).group(2) == slug:
                raise Refused(f"{design.ref(doc)}.md already holds the decision {slug!r}")
        old = None
        if supersedes is not None:
            # A replacement names one approved decision; the old one is marked when this one is approved.
            nnn = (design_links({"n": supersedes}, "n") or [""])[0]
            old = design.by_number(nnn)
            if old is None:
                raise Refused(f"--supersedes {supersedes}: no decision {nnn or supersedes!r} in design/")
            if not old.approved:
                raise Refused(f"--supersedes {nnn}: {design.ref(old)}.md is {old.status} — only an approved decision can be replaced")
        number = design.next_number()
        path = design.dir / f"{number}-{slug}.md"
        design.dir.mkdir(parents=True, exist_ok=True)
        template = "design-decision-light.template.md" if light else "design-decision.template.md"
        text = self.templates.fill(template, **{"plan-name": plan.name, "NNN": number, "Title": title or titlecase(slug)})
        if old is not None:
            text = put_field(text, names.SUPERSEDES_FIELD, f"[{nnn}]")
        write(path, text)
        write_design_log(plan)
        out = [f"created {display(path)} (status: draft{', light' if light else ''})"]
        if old is not None:
            out.append(f"supersedes {design.ref(old)}.md — it is marked superseded when this decision is approved")
        return out

    def conventions_doc(self, plan: Plan, area: str, title: str | None = None) -> list[str]:
        """Create conventions/<area>.md, the rules of one area of the work's output. A file may be added
        at any time after the design gate, also after plan.md exists; it then holds only the tasks
        that name it."""
        if not names.SLUG_RE.match(area):
            raise Refused(f"area must be kebab-case: {area!r}")
        if area.endswith("-gate"):
            raise Refused("area names may not end in -gate: the council reads it as the gate")
        if area == "gate":
            raise Refused("the area name gate is taken: the council reads conventions-gate as a gate")
        if "conventions" not in plan.steps:
            raise Refused(f"the route in policy.md is {plan.steps} — it does not include the `conventions` step")
        if not plan.research_approved:
            raise Refused("research.md is not approved — the research gate comes before any conventions file")
        if (gate := plan.spec_gate()) is not None:
            raise Refused(gate)
        if (gate := plan.design_gate()) is not None:
            raise Refused(gate)
        path = plan.conventions.dir / f"{area}.md"
        if path.exists():
            raise Refused(f"refusing to overwrite: {display(path)} already exists")
        plan.conventions.dir.mkdir(parents=True, exist_ok=True)
        text = self.templates.fill("conventions-file.template.md", **{"plan-name": plan.name, "area": area, "Title": title or titlecase(area)})
        write(path, text)
        return [f"created {display(path)} (status: draft)"]

    def plan_doc(self, plan: Plan, title: str | None = None) -> list[str]:
        if plan.plan_path.exists():
            raise Refused(f"refusing to overwrite: {display(plan.plan_path)} already exists")
        if "plan" not in plan.steps:
            raise Refused(f"the route in policy.md is {plan.steps} — it does not include the `plan` step")
        if not plan.research_approved:
            raise Refused("research.md is not approved — the research gate comes before plan.md")
        if (gate := plan.spec_gate()) is not None:
            raise Refused(gate)
        if (gate := plan.design_gate()) is not None:
            raise Refused(gate)
        if (gate := plan.conventions_gate()) is not None:
            raise Refused(gate)
        title = title or titlecase(plan.name.removeprefix(names.PLAN_DIR_PREFIX))
        write(plan.plan_path, self.templates.fill("plan.template.md", **{"plan-name": plan.name, "Title": title}))
        return [f"created {display(plan.plan_path)} (status: draft)"]

    # --- tasks

    def task_text(self, plan: Plan, task_id: str, slug: str, satisfies: list[str], depends_on: list[str]) -> str:
        text = self.templates.fill(
            "task.template.md",
            NNN=task_id.removeprefix("task_"),
            Title=titlecase(slug),
            satisfies=", ".join(satisfies),
            depends_on=", ".join(depends_on),
            earlier="; ".join(f"{d} [what this task uses from it, with file:line]" for d in depends_on if names.TASK_ID_RE.fullmatch(d))
            or "None.",
        )
        # On a route with conventions, every task says which conventions files it follows; until its author
        # names them, the field holds the pending marker and `check` fails on it.
        if "conventions" in plan.steps:
            text = put_field(text, "conventions", names.CONVENTIONS_PENDING)
        return text

    def task(self, plan: Plan, slug: str, row_ref: str | None = None, satisfies: list[str] | None = None, depends_on: list[str] | None = None) -> list[str]:
        if not names.SLUG_RE.match(slug):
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
            # The folder takes the row's spelling, so an old plan's task_001 stays task_001.
            task_id, sat, deps = row.id, row.satisfies, row.depends_on
        else:
            if not satisfies:
                raise Refused("--satisfies is required: a task traces to the requirements it delivers — REQ-NNN, or <capability>#<requirement name> on a route with spec")
            used = plan.used_numbers()
            task_id = new_id((max(used) + 1 if used else 1,))
            sat, deps = satisfies, depends_on or []
        problems = [m for r in sat if (m := plan.trace_problem(r))]
        if problems:
            raise Refused("; ".join(problems))
        if not sat:
            raise Refused("the task would satisfy no REQ")
        folder = plan.tasks_dir / f"{task_id}_{slug}"
        text = self.task_text(plan, task_id, slug, sat, deps)
        folder.mkdir(parents=True, exist_ok=True)
        write(folder / names.TASK_FILE, text)
        out = [f"created {display(folder / names.TASK_FILE)}"]
        if plan.setting("plan.test-first.mode") == "required":
            out.append("note: test-first is required — each check Proof names its test; Instructions step 1 writes them (plan.py help tasks)")
        return out

    def split(self, plan: Plan, task_ref: str, part_specs: list[str]) -> list[str]:
        if (reason := task_gate(plan)) is not None:
            raise Refused(reason)
        parts: list[tuple[str, list[str]]] = []
        for part in part_specs:
            slug, sep, reqs = part.partition("=")
            ids = [r.strip() for r in reqs.split(",") if r.strip()]
            if not sep or not names.SLUG_RE.match(slug) or not ids or not all(names.REQ_ID_RE.match(r) or names.SPEC_REQ_RE.match(r) for r in ids):
                raise Refused(f"each part is <kebab-slug>=<requirement>[,<requirement>], a requirement REQ-NNN or <capability>#<requirement name>: {part!r}")
            if problems := [m for r in ids if (m := plan.trace_problem(r))]:
                raise Refused("; ".join(problems))
            parts.append((slug, ids))
        if len(parts) < 2:
            raise Refused("a split has at least two parts")

        short = "_".join(task_ref.split("_")[:2])
        row, task = plan.row(short), plan.task(short)
        if row is None and task is None:
            raise Refused(f"no task or row {task_ref}")
        if task is not None and task.path.is_file():
            # at an auto tasks step a written task is split on its menu decision and its split decision
            from .transitions import _refuse, task_waits

            waits = task_waits(plan, task, "tasks", "split", "menu", ("split",)) + task_waits(plan, task, "tasks", "split", "split", ("tasks",))
            _refuse(f"{task.short} cannot be split", waits)
        if task is not None and task.finished:
            raise Refused(f"{task.name} is {task.status} — a finished task is not split")
        if task is not None and task.nested:
            raise Refused(f"{task.name} holds its own plan — split inside that plan instead")
        if task is None and row.dropped:
            raise Refused(f"{row.id} is struck as dropped in plan.md — a dropped row is not split")
        base = task.short if task is not None else row.id
        if (task is not None and task.is_meta(plan)) or plan.parts_of(task_key(base)):
            parts_now = task.parts(plan) if task is not None else plan.parts_of(task_key(base))
            raise Refused(f"{base} is a meta task already — split one of its parts: {', '.join(parts_now)}")
        original = set(row.satisfies if row else task.satisfies)
        for slug, ids in parts:
            if not set(ids) <= original:
                raise Refused(f"part {slug} claims {sorted(set(ids) - original)}, which {short} does not carry")
        covered = {r for _, ids in parts for r in ids}
        if covered != original:
            raise Refused(f"the parts leave {sorted(original - covered)} uncovered; together they must carry {sorted(original)}")

        # The task stays as a meta task over its parts <id>.1, <id>.2…; a task that names it waits
        # for every part, so no other depends_on changes.
        depends = row.depends_on if row else task.task_deps
        new_ids = [new_id(task_key(base) + (k,)) for k in range(1, len(parts) + 1)]
        out: list[str] = []

        if row is not None and plan.plan_approved and not stamp_holds(plan.plan_path):
            raise Refused(names.PLAN_CHANGED_SINCE_APPROVAL)
        if row is not None:
            def edit(cells: list[str]) -> list[str] | None:
                rid = cells[0].strip("~ ")
                if canonical_id(rid) != canonical_id(short):
                    return None
                return [row_line(rid, cells[1].strip(), row.satisfies, new_ids)] + [
                    row_line(i, titlecase(s), ids, depends) for i, (s, ids) in zip(new_ids, parts)
                ]

            rewrite_rows(plan.plan_path, edit)
            if not append_revision(plan.plan_path, f"Split {short} into {', '.join(new_ids)}", "user's choice of split; the task stays as their meta task"):
                out.append("note: could not write the Revision Log of plan.md — log the split by hand")
            if plan.plan_approved:
                refresh_digest(plan.plan_path)

        # The meta task always has a folder — a row split before its task was written gets one
        # now — so the row is never offered to be written as an ordinary task.
        if task is not None:
            title_m = re.search(r"^# Task [^:]*:\s*(.+)$", task.body, re.M)
            title = title_m.group(1).strip() if title_m else titlecase(task.name.split("_", 2)[-1])
            progress = section(task.body, names.PROGRESS_SECTION).strip()
            meta_path = task.path
        else:
            title = row.title or titlecase(base)
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            slug = slug if names.SLUG_RE.match(slug) else "meta"
            progress = ""
            meta_path = plan.tasks_dir / f"{base}_{slug}" / names.TASK_FILE
            meta_path.parent.mkdir(parents=True, exist_ok=True)
        text = self.templates.fill(
            "meta-task.template.md",
            N=base.removeprefix("task_"),
            Title=title,
            satisfies=", ".join(sorted(original)),
            parts=", ".join(new_ids),
            progress=(progress + "\n" if progress else "") + f"- Split: into {', '.join(new_ids)} — the task is their meta task",
        )
        write(meta_path, text)
        out.append(f"meta    {display(meta_path)} (done when {', '.join(new_ids)} are)")
        line = f"split {short} -> meta task over {', '.join(new_ids)}; elaborate {new_ids[0]} first"
        if task is not None:
            # Only the first part is written now. The others stay rows until their turn: a part
            # written now would sit unfilled, and the whole-tree check at `start` would refuse the
            # first part over it.
            (slug, ids), first = parts[0], new_ids[0]
            folder = plan.tasks_dir / f"{first}_{slug}"
            folder.mkdir(parents=True, exist_ok=True)
            write(folder / names.TASK_FILE, self.task_text(plan, first, slug, ids, depends))
            out.append(f"created {display(folder / names.TASK_FILE)}")
            later = ", ".join(f"{s} --row {i}" for (s, _), i in zip(parts[1:], new_ids[1:]))
            line += f"; write the others with plan.py task {display(plan.dir)} <slug> --row <id> when their turn comes: {later}"
        out.append(line)
        return out

    def add(self, plan: Plan, slug: str, satisfies: list[str], depends_on: list[str], reason: str) -> list[str]:
        """Append a row to the approved plan.md's Task List, log why, and re-stamp it, as `split`
        does. For a row the user accepted; a draft plan.md is edited directly instead."""
        if not names.SLUG_RE.match(slug):
            raise Refused(f"slug must be kebab-case: {slug!r}")
        if "plan" not in plan.steps:
            raise Refused(f"the route in policy.md is {plan.steps} — it has no plan.md; write the task with plan.py task --satisfies")
        if not plan.plan_approved:
            raise Refused("plan.md is not approved — edit its Task List directly while it is draft")
        if not stamp_holds(plan.plan_path):
            raise Refused(names.PLAN_CHANGED_SINCE_APPROVAL)
        if not reason.strip():
            raise Refused("--reason is required: the Revision Log says why the row was added")
        if "{{" in reason or "}}" in reason:
            raise Refused("--reason holds `{{` or `}}`, which a document reads as an unfilled slot — reword it")
        problems = [m for r in satisfies if (m := plan.trace_problem(r))]
        if problems:
            raise Refused("; ".join(problems))
        if not satisfies:
            raise Refused("the row would satisfy no requirement")
        for d in depends_on:
            if not names.TASK_ID_RE.match(d):
                raise Refused(f"depends_on {d}; a row depends on task_NNN ids")
            row = plan.row(d)
            if plan.task(d) is None and (row is None or row.dropped):
                raise Refused(f"depends_on {d}, which is neither a task nor a row")
        used = plan.used_numbers()
        task_id = new_id((max(used) + 1 if used else 1,))
        title = titlecase(slug)
        append_row(plan.plan_path, row_line(task_id, title, satisfies, depends_on))
        out = [f"added {task_id} to plan.md: {title}", f"write it: plan.py task {display(plan.dir)} {slug} --row {task_id}"]
        if not append_revision(plan.plan_path, f"Added {task_id}", " ".join(reason.replace("|", "/").split())):
            out.append("note: could not write the Revision Log of plan.md — log the added row by hand")
        refresh_digest(plan.plan_path)
        return out

    # --- verdicts

    def acceptance(self, plan: Plan, scope: str) -> list[str]:
        if not names.ACCEPT_SCOPE_RE.match(scope):
            raise Refused(f"scope must be `all`, `task_001` or `task_001-task_003`: {scope!r}")
        path = plan.dir / f"acceptance-{scope}.md"
        if path.exists():
            raise Refused(
                f"refusing to overwrite: {display(path)} already exists — a repeated accept updates that "
                "file: rerun every proof in its table now and rewrite the evidence and the verdict there"
            )
        label = "whole plan" if scope == "all" else scope
        text = self.templates.fill("acceptance.template.md", **{"plan-name": plan.name, "scope": label})
        # Section 6: a row per decision whose Confirmation is rerun here; section 7: the Deviation and
        # Debt lines of the tasks in scope (REQ-016, REQ-019).
        decisions = plan.rerun_decisions()
        header = "| Decision | Confirmation run here | Kind | Verdict |\n|---|---|---|---|\n"
        rows = "".join(f"| design/{doc.path.stem} | {{{{command or judgement}}}} | {{{{check/judgement}}}} | {{{{PASS/FAIL}}}} |\n" for doc in decisions)
        text = text.replace(header, header + rows, 1)
        debt = plan.debt_lines(plan.scope_tasks(scope))
        text = text.rstrip("\n") + "\n\n" + ("\n".join(debt) if debt else "None.") + "\n"
        write(path, text)
        when = "required here" if plan.setting("plan.review.mode") == "required" else "it runs on the user's word"
        out = [
            f"created {display(path)} (verdict: NOT ACCEPTED)",
            f"final review: plan.py final-review {display(plan.dir)} {scope} — offer it in one line; {when}",
        ]
        if ids := plan.deferrable():
            out.append(f"P3 carried by no finished task: {', '.join(ids)} — a DEFERRED row each, with its reason and the user's words, or a task")
        if decisions:
            out.append(f"decisions to confirm: {', '.join(f'design/{doc.path.stem}' for doc in decisions)} — rerun each Confirmation here, section 6")
        out += [f"design/{doc.path.stem}: confirmation: manual — not rerun" for doc in plan.manual_decisions()]
        if debt:
            out.append(f"deviations and debt: {len(debt)} line(s) in section 7")
        return out
