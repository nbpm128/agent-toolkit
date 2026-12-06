"""What is on disk: a plan folder, its tasks, its task-list rows, and lookups over them.

Nothing here writes a file. State that can be computed (where work continues, what is ready)
lives in state.py; checks live in checks.py.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import spec
from .markdown import as_list, parse_frontmatter, purpose_line, read, section, table_rows, filled


class Refused(ValueError):
    """A command declined to act; the message says why. The CLI exits 2 with it."""


def display(path: Path) -> str:
    """A path for messages: as given when relative, else relative to the current folder."""
    if not path.is_absolute():
        return path.as_posix()
    try:
        return Path(os.path.relpath(path)).as_posix()
    except ValueError:  # another drive on Windows
        return path.as_posix()


# --------------------------------------------------------------------------- the tree


def find_top(plan_dir: Path) -> Path:
    """The top plan above `plan_dir` (itself when it is not nested): the highest `plan-*`
    folder on its path that holds a policy.md."""
    start = plan_dir.resolve()
    top = start
    for anc in start.parents:
        if anc.name.startswith(spec.PLAN_DIR_PREFIX) and (anc / spec.POLICY_FILE).is_file():
            top = anc
    return top


def find_root(plan_dir: Path) -> Path:
    """The folder a task's Files paths resolve from: the one above the folder that holds the
    top plan (with the default layout, the folder above `plans/`). Independent of the current
    folder and of git."""
    return find_top(plan_dir).parent.parent


def find_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """Every cycle reachable in the dependency graph, reported once each."""
    cycles: list[list[str]] = []
    seen: set[frozenset] = set()
    state: dict[str, int] = {}
    stack: list[str] = []

    def walk(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                cycle = stack[stack.index(nxt) :] + [nxt]
                if frozenset(cycle) not in seen:
                    seen.add(frozenset(cycle))
                    cycles.append(cycle)
            elif state.get(nxt, 0) == 0:
                walk(nxt)
        stack.pop()
        state[node] = 2

    for node in graph:
        if state.get(node, 0) == 0:
            walk(node)
    return cycles


# --------------------------------------------------------------------------- tasks


@dataclass(frozen=True)
class FileEntry:
    """One readable row of a task's Files table: an action and a path relative to the root."""

    action: str
    path: str

    def expected_exists(self) -> bool:
        return spec.FILE_ACTIONS[self.action]


class Task:
    """One task folder: `tasks/task_NNN_<slug>/task.md`, and any plan nested beside it."""

    def __init__(self, folder: Path):
        self.dir = folder
        self.path = folder / spec.TASK_FILE
        self.name = folder.name
        m = spec.TASK_DIR_RE.match(self.name)
        self.number = int(m.group(1)) if m else None
        self.short = f"task_{m.group(1)}" if m else self.name
        text = read(self.path) if self.path.is_file() else ""
        self.meta, self.body = parse_frontmatter(text)
        self.status = self.meta.get("status")
        self.satisfies = as_list(self.meta.get("satisfies"))
        self.depends_on = as_list(self.meta.get("depends_on"))
        self.task_deps = [d for d in self.depends_on if not d.startswith(spec.PLAN_DIR_PREFIX)]
        self.plan_deps = [d for d in self.depends_on if d.startswith(spec.PLAN_DIR_PREFIX)]
        self.deliverable = purpose_line(self.body)
        self.acceptance = section(self.body, spec.ACCEPTANCE_SECTION)
        self.progress = section(self.body, spec.PROGRESS_SECTION)
        self.nested = sorted(d for d in folder.iterdir() if d.is_dir() and d.name.startswith(spec.PLAN_DIR_PREFIX))

    @property
    def finished(self) -> bool:
        return self.status in spec.FINISHED

    def files(self) -> list[FileEntry]:
        """Every readable row of the Files table.

        A cell that is not plainly a path is skipped rather than guessed at: a placeholder, a
        prose phrase, an absolute path or a URL. An action outside FILE_ACTIONS is skipped too.
        """
        out: list[FileEntry] = []
        for row in table_rows(section(self.body, spec.FILES_SECTION)):
            if len(row) < 2:
                continue
            action = row[0].strip("* ").lower()
            if action not in spec.FILE_ACTIONS:
                continue
            cell = row[1].strip().strip("`").split("#", 1)[0].strip()
            cell = cell.split(":", 1)[0].strip()  # drop `:38-52` and `:build_parser()`
            if not cell or spec.PLACEHOLDER in cell or " " in cell or cell.startswith(("/", "~", "http")):
                continue
            if "/" not in cell and "." not in cell:
                continue
            out.append(FileEntry(action, cell))
        return out

    def file_set(self) -> set[str]:
        return {Path(f.path).as_posix().lower() for f in self.files()}

    def has_filled_line(self, prefix: str) -> bool:
        """WHEN the Progress Log carries a `- <prefix>:` entry that actually says something.

        Text must follow on the same line or on a line indented under it; the bare label does
        not open the gate.
        """
        needle = f"- {prefix}:"
        lines = self.progress.split("\n")
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped.startswith(needle):
                continue
            if filled(stripped[len(needle) :]):
                return True
            indent = len(line) - len(line.lstrip())
            for nxt in lines[i + 1 :]:
                if not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= indent:
                    break
                if filled(nxt.strip().lstrip("-").strip()):
                    return True
        return False

    def leans_on_the_conversation(self) -> list[str]:
        """A smoke test: phrases pointing at a conversation the reader never had."""
        lowered = self.body.lower()
        return [p for p in spec.COLD_READ_SMELLS if p in lowered]


class Row:
    """One row of plan.md section 3. The task folder may not exist yet."""

    def __init__(self, cells: list[str]):
        raw = cells[0].strip()
        self.dropped = raw.startswith(spec.STRIKE)
        self.id = raw.strip("~ ").strip()
        self.title = cells[1].strip()
        self.satisfies = [c.strip() for c in cells[2].split(",") if spec.REQ_ID_RE.match(c.strip())]
        self.depends_on = [c.strip() for c in cells[3].split(",") if spec.TASK_ID_RE.match(c.strip())]


def load_tasks(tasks_dir: Path) -> list[Task]:
    if not tasks_dir.is_dir():
        return []
    return [Task(p) for p in sorted(tasks_dir.iterdir()) if p.is_dir() and p.name.startswith("task_")]


def parse_rows(plan_body: str) -> list[Row]:
    out: list[Row] = []
    for cells in table_rows(section(plan_body, spec.TASK_LIST_SECTION)):
        if len(cells) < 4 or any(spec.PLACEHOLDER in c for c in cells):
            continue
        row = Row(cells)
        if spec.TASK_ID_RE.match(row.id):
            out.append(row)
    return out


# --------------------------------------------------------------------------- the plan


class Plan:
    """One plan folder: its route, its documents, its tasks, and the plans nested in them."""

    def __init__(self, plan_dir: Path):
        self.dir = plan_dir
        self.name = plan_dir.resolve().name
        # Depth is read from the path, so a plan checked on its own still knows how deep it is.
        self.depth = sum(1 for part in plan_dir.resolve().parts if spec.NESTED_RE.match(part))

        self.policy_path = plan_dir / spec.POLICY_FILE
        self.policy_meta, self.policy_body = self._read(self.policy_path)
        self.steps = as_list(self.policy_meta.get("steps")) or list(spec.DEFAULT_STEPS)
        self.review = self.policy_meta.get("review") or "required"

        self.research_path = plan_dir / spec.RESEARCH_FILE
        self.research_meta, self.research_body = self._read(self.research_path)
        self.req_section = section(self.research_body, spec.REQ_SECTION)
        # A line still holding a `{{slot}}` is the template's example, not a requirement.
        self.reqs = [
            req for ln in self.req_section.split("\n") if spec.PLACEHOLDER not in ln for req in spec.REQ_RE.findall(ln)
        ]

        self.design_path = plan_dir / spec.DESIGN_FILE
        self.design_meta, self.design_body = self._read(self.design_path)

        self.plan_path = plan_dir / spec.PLAN_FILE
        self.plan_meta, self.plan_body = self._read(self.plan_path)
        self.rows = parse_rows(self.plan_body) if self.plan_path.exists() else []

        self.tasks_dir = plan_dir / spec.TASKS_DIR
        self.tasks = load_tasks(self.tasks_dir)
        self.by_short = {t.short: t for t in self.tasks}

    @staticmethod
    def _read(path: Path) -> tuple[dict, str]:
        if not path.exists():
            return {}, ""
        return parse_frontmatter(read(path))

    def reload(self) -> "Plan":
        return Plan(self.dir)

    @property
    def root(self) -> Path:
        return find_root(self.dir)

    @property
    def research_approved(self) -> bool:
        return self.research_meta.get("status") == "approved"

    @property
    def design_approved(self) -> bool:
        return self.design_meta.get("status") == "approved"

    def design_gate(self) -> str | None:
        """Why work after design may not begin yet, or None (also None when the route has no design)."""
        if "design" in self.steps and not self.design_approved:
            return "design.md is missing or still draft — the design gate comes first"
        return None

    @property
    def plan_approved(self) -> bool:
        return self.plan_meta.get("status") == "approved"

    def task(self, ref: str) -> Task | None:
        short = "_".join(ref.split("_")[:2])
        return self.by_short.get(short) or next((t for t in self.tasks if t.name == ref), None)

    def row(self, ref: str) -> Row | None:
        short = "_".join(ref.split("_")[:2])
        return next((r for r in self.rows if r.id == short), None)

    def unwritten(self) -> list[Row]:
        return [r for r in self.rows if not r.dropped and r.id not in self.by_short]

    def ordered(self, tasks: list[Task]) -> list[Task]:
        """Tasks in the order of plan.md section 3, then any task with no row."""
        rank = {r.id: i for i, r in enumerate(self.rows)}
        return sorted(tasks, key=lambda t: (rank.get(t.short, len(rank)), t.name))

    def used_numbers(self) -> set[int]:
        nums = {t.number for t in self.tasks if t.number is not None}
        return nums | {int(r.id[5:]) for r in self.rows}

    def listed_satisfies(self) -> set[str]:
        return {req for r in self.rows if not r.dropped for req in r.satisfies}

    def nested_plan(self, task: Task, ref: str) -> "Plan | None":
        path = task.dir / ref
        return Plan(path) if path.is_dir() else None

    def dep_state(self, task: Task, dep: str) -> str | None:
        """None when the dependency is finished, otherwise what it is waiting on."""
        if dep.startswith(spec.PLAN_DIR_PREFIX):
            from .state import Locator  # state reads the model; the model asks it one question

            sub = self.nested_plan(task, dep)
            if sub is None:
                return f"{dep} (missing)"
            where = Locator.where(sub)
            return None if where.finished else f"{dep} ({where.step})"
        other = self.task(dep)
        if other is None:
            row = self.row(dep)
            return None if row and row.dropped else f"{dep} (not written)"
        return None if other.finished else f"{dep} ({other.status})"

    def blockers(self, task: Task) -> list[str]:
        return [s for d in task.depends_on if (s := self.dep_state(task, d))]

    def documents(self) -> list[Path]:
        """Every plan file drafts.py creates and stamps: policy, research, design, plan, tasks, verdicts."""
        out = [p for p in (self.policy_path, self.research_path, self.design_path, self.plan_path) if p.is_file()]
        out += [t.path for t in self.tasks if t.path.is_file()]
        out += sorted(self.dir.glob(spec.ACCEPT_GLOB))
        return out

    def acceptances(self) -> list[Path]:
        return sorted(self.dir.glob(spec.ACCEPT_GLOB))
