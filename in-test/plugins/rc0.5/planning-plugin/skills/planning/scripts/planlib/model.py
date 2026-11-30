"""What is on disk: a plan folder, its tasks, its task-list rows, and lookups over them.

Nothing here writes a file. State that can be computed (where work continues, what is ready)
lives in state.py; checks live in checks.py.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from . import agents, names, openspec
from .markdown import Decided, Document, ResearchDocument, SpecDocument, as_list, filled, flatten, get_path, parse_decided, parse_frontmatter, purpose_line, read, section, table_rows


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
        if anc.name.startswith(names.PLAN_DIR_PREFIX) and (anc / names.POLICY_FILE).is_file():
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
        return names.FILE_ACTIONS[self.action]


def task_key(ref: str) -> tuple[int, ...]:
    """The numbers of a task id or folder name: `task_001.2` and `task_1.2_x` are (1, 2); () for
    anything else. Ids are ordered by it: task_1.2 < task_1.10 < task_2."""
    m = re.match(rf"^task_({names.TASK_NUM})(?:_|$)", ref.strip())
    return tuple(int(n) for n in m.group(1).split(".")) if m else ()


def canonical_id(ref: str) -> str:
    """One spelling for one task: `task_001` and `task_1` are `task_1`. Anything else is returned
    as it is."""
    key = task_key(ref)
    return new_id(key) if key and names.TASK_ID_RE.match(ref.strip()) else ref.strip()


def new_id(key: tuple[int, ...]) -> str:
    """The id a new task gets: no leading zeros, whatever the plan's existing ids look like."""
    return "task_" + ".".join(str(n) for n in key)


class Task:
    """One task folder: `tasks/task_NNN_<slug>/task.md`, and any plan nested beside it."""

    def __init__(self, folder: Path):
        self.dir = folder
        self.path = folder / names.TASK_FILE
        self.name = folder.name
        m = names.TASK_DIR_RE.match(self.name)
        # key: the numbers of the id; number: the first of them; short: the id as the folder spells it;
        # id: the one spelling that compares (task_001 and task_1 are one task).
        self.key = tuple(int(n) for n in m.group(1).split(".")) if m else ()
        self.number = self.key[0] if m else None
        self.short = f"task_{m.group(1)}" if m else self.name
        self.id = canonical_id(self.short)
        text = read(self.path) if self.path.is_file() else ""
        self.meta, self.body = parse_frontmatter(text)
        self.status = self.meta.get("status")
        self.satisfies = as_list(self.meta.get("satisfies"))
        self.depends_on = as_list(self.meta.get("depends_on"))
        self.task_deps = [d for d in self.depends_on if not d.startswith(names.PLAN_DIR_PREFIX)]
        self.dep_ids = [canonical_id(d) for d in self.task_deps]
        self.plan_deps = [d for d in self.depends_on if d.startswith(names.PLAN_DIR_PREFIX)]
        # The conventions files the task follows, as `conventions/<area>.md`; it waits while one is not approved.
        # `conventions: pending` means the author has not named them yet; it names no file.
        self.conventions_pending = str(self.meta.get("conventions")) == names.CONVENTIONS_PENDING
        self.conventions_refs = [] if self.conventions_pending else as_list(self.meta.get("conventions"))
        # The design decisions the task rests on, as `NNN-<slug>` (the file name in design/ without .md).
        self.design_refs = as_list(self.meta.get("design"))
        # A test task of a pair names the implementation task it writes the tests for.
        self.tests_for = str(self.meta["tests-for"]).strip() if self.meta.get("tests-for") else None
        # A task's own blocks (`review`, `cold-read`, `executor`, `test-first`, `council`) replace the
        # policy's fields at the same path for this task; None = not set. Plan.setting reads them.
        self.review_field = get_path(self.meta, "review.mode")
        reviewers = get_path(self.meta, "review.reviewers")
        self.reviewers_field = as_list(reviewers) if isinstance(self.meta.get("review"), dict) and "reviewers" in self.meta["review"] else None
        self.cold_read_field = get_path(self.meta, "cold-read.mode")
        self.executor_field = get_path(self.meta, "executor.agent")
        self.deliverable = purpose_line(self.body)
        self.acceptance = section(self.body, names.ACCEPTANCE_SECTION)
        self.progress = section(self.body, names.PROGRESS_SECTION)
        self.nested = sorted(d for d in folder.iterdir() if d.is_dir() and d.name.startswith(names.PLAN_DIR_PREFIX))

    @property
    def finished(self) -> bool:
        return self.status in names.FINISHED

    def parts(self, plan: "Plan") -> list[str]:
        """The ids of this task's parts after a split — the tasks and rows whose key is this key
        plus one number — in order."""
        return plan.parts_of(self.key)

    def is_meta(self, plan: "Plan") -> bool:
        """A meta task: a split task, kept as its title and its parts in depends_on — known by a
        part that exists, or by a part its depends_on names even when that part has no folder or row."""
        if not self.key:
            return False
        return bool(self.parts(plan)) or any(task_key(d)[:-1] == self.key for d in self.task_deps)

    def files(self) -> list[FileEntry]:
        """Every readable row of the Files table.

        A cell that is not plainly a path is skipped rather than guessed at: a placeholder, a
        prose phrase, an absolute path or a URL. An action outside FILE_ACTIONS is skipped too.
        """
        out: list[FileEntry] = []
        for row in table_rows(section(self.body, names.FILES_SECTION)):
            if len(row) < 2:
                continue
            action = row[0].strip("* ").lower()
            if action not in names.FILE_ACTIONS:
                continue
            cell = row[1].strip().strip("`").split("#", 1)[0].strip()
            cell = cell.split(":", 1)[0].strip()  # drop `:38-52` and `:build_parser()`
            if not cell or names.PLACEHOLDER in cell or " " in cell or cell.startswith(("/", "~", "http")):
                continue
            if "/" not in cell and "." not in cell:
                continue
            out.append(FileEntry(action, cell))
        return out

    def file_set(self) -> set[str]:
        return {Path(f.path).as_posix().lower() for f in self.files()}

    def order_free(self) -> set[str]:
        """The tasks this one may run before or after, as its Decision log says: `order free with task_NNN`."""
        log = section(self.body, "Decision log")
        return {canonical_id(m) for m in re.findall(rf"order free with (task_{names.TASK_NUM})", log)}

    def _acceptance_rows(self) -> tuple[list[str] | None, list[list[str]]]:
        """The header row of the Acceptance table (the first row whose first cell is `#`) and
        the rows after it; (None, []) when there is no such row."""
        rows = table_rows(self.acceptance)
        start = next((i for i, row in enumerate(rows) if row and row[0] == "#"), None)
        return (None, []) if start is None else (rows[start], rows[start + 1 :])

    def criteria(self) -> list[tuple[int, str | None]]:
        """(number, kind) of every numbered row of the Acceptance table after its header.

        The kind is the cell under the `Kind` header cell, or None when the header has no such
        cell or the row is too short to reach it. Separator and other rows are skipped.
        """
        header, rows = self._acceptance_rows()
        if header is None:
            return []
        col = header.index(names.KIND_COLUMN) if names.KIND_COLUMN in header else None
        out: list[tuple[int, str | None]] = []
        for row in rows:
            if not row or not row[0].isdigit():
                continue
            kind = row[col].strip() if col is not None and col < len(row) else None
            out.append((int(row[0]), kind))
        return out

    def earlier(self) -> str | None:
        """The `From earlier tasks` paragraph above the Progress Log: its first line and the lines
        after it up to a blank one, joined by a space; None when the task has none."""
        lines = self.body.split(f"\n## {names.PROGRESS_SECTION}", 1)[0].split("\n")
        for i, line in enumerate(lines):
            if line.strip().startswith(names.EARLIER_LABEL):
                para = []
                for nxt in lines[i:]:
                    if not nxt.strip():
                        break
                    para.append(nxt.strip())
                return " ".join(para)
        return None

    def failure_rows(self) -> list[tuple[int, str]]:
        """(number, criterion) of every numbered Acceptance row whose Criterion cell starts with `IF `."""
        header, rows = self._acceptance_rows()
        if header is None:
            return []
        col = header.index("Criterion") if "Criterion" in header else 1
        return [
            (int(row[0]), row[col].strip())
            for row in rows
            if row and row[0].isdigit() and col < len(row) and row[col].strip().startswith("IF ")
        ]

    def failure_none(self) -> str | None:
        """The reason of a `Failure modes: None — <why>` line in the Acceptance section, or None."""
        m = names.FAILURE_NONE_RE.search(self.acceptance)
        return m.group("why").strip() if m else None

    @property
    def has_kind_column(self) -> bool:
        header, _ = self._acceptance_rows()
        return header is not None and names.KIND_COLUMN in header

    def judged(self) -> set[int]:
        """The criterion numbers that a well-formed judgement line under `- Verified:` names, in
        this round only: a task back from review starts its evidence over, judgements included."""
        back = self.last_line(names.BACK_FROM_REVIEW)
        return {
            int(m.group(1))
            for i, text in self.entry_positions("Verified")
            if i > back
            for m in names.JUDGEMENT_RE.finditer(text)
        }

    def unjudged(self) -> list[int]:
        """The judgement criteria that no judgement line of this round names; `done` refuses them."""
        judged = self.judged()
        return [n for n, kind in self.criteria() if kind == "judgement" and n not in judged]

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

    def entries(self, prefix: str) -> list[str]:
        """The text of every `- <prefix>:` entry of the Progress Log, in order, with the lines
        indented under it joined by a space."""
        return [text for _, text in self.entry_positions(prefix)]

    def last_start(self) -> int:
        """The index of the last Progress Log line a start wrote (`- Status: <old> -> in-progress`), or -1."""
        lines = [ln.strip() for ln in self.progress.split("\n")]
        return max((i for i, ln in enumerate(lines) if names.START_RE.match(ln)), default=-1)

    def before_missing(self) -> list[int]:
        """The `check` criteria that no `- Before:` entry ahead of the last `- Verified:` names as
        `fails` or `guard`: all of them when there is no Verified entry yet."""
        verified = [i for i, _ in self.entry_positions("Verified")]
        last = verified[-1] if verified else -1
        named = {
            int(m.group("n"))
            for i, text in self.entry_positions("Before")
            if i < last
            for m in names.BEFORE_RE.finditer(text)
        }
        return [n for n, kind in self.criteria() if kind == "check" and n not in named]

    def acceptance_digest(self) -> str:
        """The first 12 hex digits of SHA256 of the Acceptance section, read from the disk now."""
        _, body = parse_frontmatter(read(self.path))
        return hashlib.sha256(section(body, names.ACCEPTANCE_SECTION).strip().encode("utf-8")).hexdigest()[:12]

    def failed_since_start(self) -> int:
        """The `- Failed:` entries after the last start: the failed attempts of this run."""
        start = self.last_start()
        return sum(1 for i, _ in self.entry_positions("Failed") if i > start)

    def content_digest(self) -> str:
        """The task as its author wrote it, read from the disk now: the frontmatter fields without
        `status` and `updated` (the script moves them), then the text above the Progress Log. The
        first 12 hex digits of its SHA256; `block` records it and `start` wants it changed."""
        meta, body = parse_frontmatter(read(self.path))
        fields = {k: v for k, v in flatten(meta).items() if k not in ("status", "updated")}
        above = body.split(f"\n## {names.PROGRESS_SECTION}", 1)[0]
        text = json.dumps(fields, sort_keys=True, ensure_ascii=False, default=str) + "\n" + above
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]

    def last_line(self, text: str) -> int:
        """The index of the last Progress Log line that reads `text`, or -1."""
        lines = [ln.strip() for ln in self.progress.split("\n")]
        return max((i for i, ln in enumerate(lines) if ln == text), default=-1)

    def entry_positions(self, prefix: str) -> list[tuple[int, str]]:
        """(line index, text) of every `- <prefix>:` entry, as `entries` reads them."""
        needle = f"- {prefix}:"
        lines = self.progress.split("\n")
        out: list[tuple[int, str]] = []
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped.startswith(needle):
                continue
            parts = [stripped[len(needle) :].strip()]
            indent = len(line) - len(line.lstrip())
            for nxt in lines[i + 1 :]:
                if not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= indent:
                    break
                parts.append(nxt.strip())
            out.append((i, " ".join(p for p in parts if p)))
        return out

    def decided_lines(self) -> list[tuple[int, str]]:
        """(line index, text) of every Progress Log line that starts `- Decided:`, matching or not."""
        needle = f"- {names.DECIDED_LINE}:"
        return [(i, ln.strip()) for i, ln in enumerate(self.progress.split("\n")) if ln.strip().startswith(needle)]

    def decided(self, point: str) -> Decided | None:
        """The newest decision of `point` inside its window, or None. The window opens after the
        newest `- Status:` line (a return from review is one); for `review <reviewer>` after the
        newest `- Verified:` entry inside it, for `findings <n>` after the newest `- Review set:`
        entry inside it. A line before the window does not count, whatever its option."""
        lines = [ln.strip() for ln in self.progress.split("\n")]
        start = max((i for i, ln in enumerate(lines) if ln.startswith("- Status:")), default=-1)
        inner = {"review ": "Verified", "findings ": names.REVIEW_SET_LINE}
        for prefix, entry in inner.items():
            if point.startswith(prefix):
                start = max((i for i, _ in self.entry_positions(entry) if i > start), default=start)
        found = [d for i, line in self.decided_lines() if i > start and (d := parse_decided(line)) and d.point == point]
        return found[-1] if found else None

    def review_set_ids(self) -> list[str] | None:
        """The IDs of the last `- Review set:` line; [] for `none`; None when there is no such line."""
        sets = self.entries(names.REVIEW_SET_LINE)
        if not sets:
            return None
        last = sets[-1].strip()
        return [] if last in ("", "none") else [s.strip() for s in last.split(",") if s.strip()]

    def leans_on_the_conversation(self) -> list[str]:
        """A smoke test: phrases pointing at a conversation the reader never had."""
        lowered = self.body.lower()
        return [p for p in names.COLD_READ_SMELLS if p in lowered]


class Row:
    """One row of plan.md section 3. The task folder may not exist yet."""

    def __init__(self, cells: list[str]):
        raw = cells[0].strip()
        self.dropped = raw.startswith(names.STRIKE)
        self.id = raw.strip("~ ").strip()
        self.title = cells[1].strip()
        self.satisfies = [c.strip() for c in cells[2].split(",") if names.REQ_ID_RE.match(c.strip()) or names.SPEC_REQ_RE.match(c.strip())]
        self.depends_on = [c.strip() for c in cells[3].split(",") if names.TASK_ID_RE.match(c.strip())]


def load_tasks(tasks_dir: Path) -> list[Task]:
    if not tasks_dir.is_dir():
        return []
    folders = [p for p in tasks_dir.iterdir() if p.is_dir() and p.name.startswith("task_")]
    return [Task(p) for p in sorted(folders, key=lambda p: (task_key(p.name), p.name))]


def parse_rows(plan_body: str) -> list[Row]:
    out: list[Row] = []
    for cells in table_rows(section(plan_body, names.TASK_LIST_SECTION)):
        if len(cells) < 4 or any(names.PLACEHOLDER in c for c in cells):
            continue
        row = Row(cells)
        if names.TASK_ID_RE.match(row.id):
            out.append(row)
    return out


# --------------------------------------------------------------------------- the plan


def design_links(meta: dict, field: str) -> list[str]:
    """The decision numbers a link field of a design decision names, three digits each.

    A missing field, `none`, an empty value or `[]` names none. The frontmatter reader turns a bare
    `004` into the integer 4, so numbers are padded back; an item that is no number is kept as written,
    for the check to name."""
    value = meta.get(field)
    items = value if isinstance(value, list) else [value]
    out: list[str] = []
    for item in items:
        if item is None or (isinstance(item, str) and item.strip().lower() in ("", "none")):
            continue
        if isinstance(item, bool):
            out.append(str(item))
        elif isinstance(item, int):
            out.append(f"{item:03d}")
        elif isinstance(item, str) and item.strip().isdigit():
            out.append(f"{int(item.strip()):03d}")
        else:
            out.append(str(item))
    return out


def design_req_section(doc: Document) -> str:
    """The section of a design decision that names what it serves: by its `variant` field, the full
    variant's when the field is missing or unknown."""
    variant = str(doc.meta.get(names.VARIANT_FIELD) or "full")
    return names.DESIGN_REQ_SECTIONS.get(variant, names.DESIGN_REQ_SECTIONS["full"])


def requirement_refs(text: str) -> list[str]:
    """What a decision's Requirements section names: every REQ id anywhere in `text`, then every spec
    requirement id that stands as an item of its own (one per line or comma-separated, bullets and
    backticks stripped), since a requirement name holds spaces; without repeats."""
    refs = re.findall(r"\bREQ-\d+\b", text)
    for item in re.split(r"[,\n]", text):
        item = item.strip().lstrip("-*").strip().strip("`").strip()
        if names.SPEC_REQ_RE.match(item):
            refs.append(item)
    return list(dict.fromkeys(refs))


def governs_problem(entry) -> str | None:
    """None for an entry of a decision's `governs` that is a path or glob relative to the
    repository; else what is wrong with it."""
    ok = (
        isinstance(entry, str)
        and entry.strip() != ""
        and not entry.startswith(("/", "~"))
        and not re.match(r"^[A-Za-z]:", entry)
        and "\\" not in entry
        and ".." not in entry.split("/")
    )
    if ok:
        return None
    return f"governs names {entry!r}: an entry is a path or glob relative to the repository — no leading / or ~, no drive, no .., no backslash"


def governs_covers(entry: str, path: str) -> bool:
    """Whether a `governs` entry covers a path of a task's Files: the path itself, everything below
    it, and what it matches as a glob (`*` crosses `/`). Case is ignored, as `Task.file_set` does."""
    entry = entry.lower()
    path = Path(path).as_posix().lower()
    base = entry.rstrip("/")
    return path == base or path.startswith(base + "/") or fnmatch.fnmatchcase(path, entry)


class DocFolder:
    """One step of a plan kept as a folder of documents, one per file, each approved and reopened
    on its own: design/NNN-<slug>.md, conventions/<area>.md. Files in sub-folders and files that are not
    `.md` are the step's artifacts, not documents."""

    def __init__(self, plan_dir: Path, name: str, stem_re: re.Pattern, noun: str, name_rule: str, arg: str):
        self.name = name  # the folder and the step: "design", "conventions"
        self.dir = plan_dir / name
        self.stem_re = stem_re  # what a document's file name is, without .md
        self.noun = noun  # one document, in messages: "decision", "conventions file"
        self.name_rule = name_rule  # the file name, in messages: "NNN-<slug>.md"
        self.arg = arg  # what `plan.py <name>` takes: "<slug>", "<area>"
        entries = sorted(self.dir.glob("*.md")) if self.dir.is_dir() else []
        # A folder whose name matches (`001-x.md/`) is neither a document nor a stray.
        self.docs: list[Document] = [self.document(f) for f in entries if f.is_file() and stem_re.match(f.stem)]
        # design/log.md is the list of the decisions plan.py writes: neither a document nor a stray.
        own = {names.DESIGN_LOG} if name == names.DESIGN_DIR else set()
        self.strays: list[str] = [f.name for f in entries if not stem_re.match(f.stem) and f.name not in own]
        self.log_path = self.dir / names.DESIGN_LOG

    def ref(self, doc: Document) -> str:
        """How a document is named in messages and commands: `design/001-api-layer`, `conventions/naming`."""
        return f"{self.name}/{doc.path.stem}"

    def document(self, path: Path) -> Document:
        """The document at `path`, as this folder reads it."""
        return Document(path)

    def label(self, which: str) -> str:
        """The file `which` names, as messages name it: `design/001-api-layer.md`."""
        return f"{which}.md"

    def path_for(self, which: str) -> Path | None:
        """The file `which` names when it is `<folder>/<stem>` with a valid stem, else None."""
        folder, sep, stem = which.partition("/")
        if not sep or folder != self.name or not self.stem_re.match(stem):
            return None
        return self.dir / f"{stem}.md"

    @property
    def approved_count(self) -> int:
        return sum(1 for d in self.docs if d.approved)

    @property
    def all_approved(self) -> bool:
        """At least one document, and every one approved or superseded (a replaced decision is
        settled: the one that replaced it is in force)."""
        return bool(self.docs) and all(d.approved or d.status in names.OUT_OF_FORCE for d in self.docs)

    def by_number(self, nnn: str) -> Document | None:
        """For a numbered folder: the document whose number is `nnn` (three digits), else None."""
        for d in self.docs:
            m = self.stem_re.match(d.path.stem)
            if m and self.stem_re.groups and m.group(1) == nnn:
                return d
        return None

    def state(self) -> tuple[str, Document | None]:
        """The step's state, shared by its gate and by `status`: ("missing", None) with no document;
        ("reopened" or "draft", the first document by name that is not approved); else ("approved", None)."""
        if not self.docs:
            return "missing", None
        d = next((d for d in self.docs if not d.approved and d.status not in names.OUT_OF_FORCE), None)
        if d is None:
            return "approved", None
        return ("reopened" if d.reopened_on else "draft"), d

    def added_later(self, doc: Document) -> bool:
        """A draft that never passed its gate, beside a document that did (still approved or
        reopened since): added after later work rested on the folder, not a gate skipped. A decision
        out of force (rejected, say) is settled, never added later."""
        if doc.status in names.OUT_OF_FORCE:
            return False
        return not doc.approved and not doc.approved_once and any(o.approved_once for o in self.docs if o is not doc)

    def next_number(self) -> str:
        """For a numbered folder: one past the highest number on disk, three digits. Documents are
        numbered in the order they were made."""
        if not self.stem_re.groups:
            raise ValueError("next_number needs a numbered folder (a stem_re with a number group)")
        numbers = [int(self.stem_re.match(d.path.stem).group(1)) for d in self.docs]
        return f"{max(numbers, default=0) + 1:03d}"

    LOG_HEADER = "| NNN | Decision | Status | Supersedes / superseded by | Related | REQ | Date |"

    def log_row(self, doc: Document) -> str:
        """One decision's row of design/log.md."""
        m = self.stem_re.match(doc.path.stem)
        title = next((ln.split(": ", 1)[1].strip() for ln in doc.body.split("\n")
                      if ln.startswith("# Decision ") and ": " in ln), m.group(2))

        def links(field: str) -> str:
            return ", ".join(design_links(doc.meta, field)) or "—"

        reqs = requirement_refs(section(doc.body, design_req_section(doc)))
        cells = [
            m.group(1),
            title.replace("|", "\\|"),
            str(doc.status or "—"),
            f"{links(names.SUPERSEDES_FIELD)} / {links(names.SUPERSEDED_BY_FIELD)}",
            links(names.RELATED_FIELD),
            ", ".join(reqs) or "—",
            str(doc.meta.get("updated") or "—"),
        ]
        return "| " + " | ".join(cells) + " |"

    def log_head(self, plan_name: str) -> list[str]:
        """The lines of design/log.md before its first row."""
        return [
            f"# Design log — {plan_name}",
            "",
            "> Written by plan.py on design, approve and reopen; never edited by hand.",
            "",
            self.LOG_HEADER,
            "|---|---|---|---|---|---|---|",
        ]

    def log_text(self, plan_name: str) -> str:
        """The whole of design/log.md: one row per decision, in file order."""
        return "\n".join(self.log_head(plan_name) + [self.log_row(d) for d in self.docs]) + "\n"

    def uncovered(self, reqs: list[str], heading) -> list[str]:
        """The ids of `reqs`, in their order, that no approved document names in the section
        `heading(document)` gives; an id mentioned elsewhere in a document does not count."""
        bodies = [section(d.body, heading(d)) for d in self.docs if d.approved]
        return [req for req in reqs if not any(re.search(rf"\b{re.escape(req)}\b", body) for body in bodies)]


class SpecFolder(DocFolder):
    """The spec step: one folder per capability, spec/<capability>/spec.md in the OpenSpec grammar,
    with record.md beside it, which holds what the plan keeps of it. The capability is a kebab-case
    path, nested ones included: spec/identity/user-auth/spec.md."""

    def __init__(self, plan_dir: Path):
        self.name = names.SPEC_DIR
        self.dir = plan_dir / names.SPEC_DIR
        self.stem_re = names.CAPABILITY_RE  # what a capability is, the folder relative to spec/
        self.noun = "spec file"
        self.name_rule = "<capability>/spec.md, the capability a kebab-case path"
        self.arg = "<capability>"
        self.docs: list[Document] = []
        # POSIX paths from spec/; folder_findings prints them as spec/<stray>.
        self.strays: list[str] = []
        if not self.dir.is_dir():
            return
        self.strays += [f.name for f in sorted(self.dir.glob("*.md")) if f.is_file()]
        found: list[tuple[str, Path]] = []
        for f in sorted(self.dir.rglob(names.SPEC_FILE)):
            if not f.is_file() or f.parent == self.dir:
                continue
            capability = f.parent.relative_to(self.dir).as_posix()
            if not self.stem_re.match(capability):
                self.strays.append(f.relative_to(self.dir).as_posix())
            elif not (f.parent / names.SPEC_RECORD).is_file():
                self.strays.append(f.relative_to(self.dir).as_posix())
            else:
                found.append((capability, f))
        for f in sorted(self.dir.rglob(names.SPEC_RECORD)):
            if f.is_file() and f.parent != self.dir and not (f.parent / names.SPEC_FILE).is_file():
                self.strays.append(f.relative_to(self.dir).as_posix())
        self.docs = [self.document(f) for _, f in sorted(found)]

    def capability(self, doc: Document) -> str:
        """The capability a spec document is for: its folder relative to spec/, `identity/user-auth`."""
        return doc.spec_path.parent.relative_to(self.dir).as_posix()

    def ref(self, doc: Document) -> str:
        """How a spec file is named in messages and commands: `spec/identity/user-auth`."""
        return f"{self.name}/{self.capability(doc)}"

    def path_for(self, which: str) -> Path | None:
        """spec/<capability>/spec.md when `which` is `spec/<capability>` with a valid capability, else None."""
        folder, sep, capability = which.partition("/")
        if not sep or folder != self.name or not self.stem_re.match(capability):
            return None
        return self.dir / capability / names.SPEC_FILE

    def document(self, path: Path) -> Document:
        capability = path.parent.relative_to(self.dir).as_posix()
        return SpecDocument(path, f"{self.name}/{capability}/{names.SPEC_FILE}")

    def label(self, which: str) -> str:
        return f"{which}/{names.SPEC_FILE}"


def quoted(ref: str) -> str:
    """A requirement id as one argument of a printed command: quoted when it holds a space."""
    return f'"{ref}"' if " " in ref else ref


def meta_value(block: openspec.Block, field: str) -> str | None:
    """The value of the first `**field**:` line of a requirement block's body, or None."""
    pattern = re.compile(r"^\*\*" + re.escape(field) + r"\*\*:\s*(.*)$")
    return next((m.group(1).strip() for ln in openspec.body_lines(block.raw) if (m := pattern.match(ln))), None)


@dataclass(frozen=True)
class SpecRequirement:
    """One requirement of a spec file: its id `<capability>#<name>`, the capability, its ADDED block
    and the spec document that holds it."""

    id: str
    capability: str
    block: openspec.Block
    doc: Document

    @property
    def priority(self) -> str | None:
        """P1, P2 or P3 from the block's **Priority** line; None for any other value or none."""
        value = meta_value(self.block, "Priority")
        return value if value in ("P1", "P2", "P3") else None


class Plan:
    """One plan folder: its route, its documents, its tasks, and the plans nested in them."""

    def __init__(self, plan_dir: Path):
        self.dir = plan_dir
        self.name = plan_dir.resolve().name
        # Depth is read from the path, so a plan checked on its own still knows how deep it is.
        self.depth = sum(1 for part in plan_dir.resolve().parts if names.NESTED_RE.match(part))

        self.policy_path = plan_dir / names.POLICY_FILE
        self.policy_meta, self.policy_body = self._read(self.policy_path)
        # The route, read by path (names.POLICY_FIELDS). A missing required field is a finding of
        # plan.py check and reads here as the template's value, so nothing downstream guesses wider.
        self.steps = as_list(self.setting("plan.steps")) or list(names.DEFAULT_STEPS)
        self.review = str(self.setting("plan.review.mode"))
        self.reviewers = as_list(self.setting("plan.review.reviewers"))
        self.cold_read = str(self.setting("plan.cold-read.mode"))
        self.executor = str(self.setting("plan.executor.agent"))
        # The model of each kind of subagent, by role. Missing or blank means inherit.
        self.models = {role: str(self.setting(path) or names.DEFAULT_MODEL) for role, path in names.MODEL_PATHS.items()}

        self.research_path = plan_dir / names.RESEARCH_FILE
        self.research_meta, self.research_body = self._read(self.research_path)
        self.req_section = section(self.research_body, names.REQ_SECTION)
        # A line still holding a `{{slot}}` is the template's example, not a requirement.
        # On a route with spec the requirements live in the spec files, so research's are not read (Q82 A).
        self.reqs = [
            req for ln in self.req_section.split("\n") if names.PLACEHOLDER not in ln for req in names.REQ_RE.findall(ln)
        ] if "spec" not in self.steps else []

        # The spec is one folder per capability, spec/<capability>/spec.md with its record.md.
        self.spec = SpecFolder(plan_dir)
        # The design is one file per decision, design/NNN-<slug>.md, in the order they were made.
        self.design = DocFolder(plan_dir, names.DESIGN_DIR, names.DESIGN_STEM_RE, "decision", "NNN-<slug>.md", "<slug>")
        # The conventions is one file per area of the output, conventions/<area>.md, its artifacts beside it.
        self.conventions = DocFolder(plan_dir, names.CONVENTIONS_DIR, names.SLUG_RE, "conventions file", "<area>.md in kebab-case", "<area>")
        self.folders = [self.spec, self.design, self.conventions]

        self.plan_path = plan_dir / names.PLAN_FILE
        self.plan_meta, self.plan_body = self._read(self.plan_path)
        self.rows = parse_rows(self.plan_body) if self.plan_path.exists() else []

        self.tasks_dir = plan_dir / names.TASKS_DIR
        self.tasks = load_tasks(self.tasks_dir)
        self.by_short = {t.id: t for t in self.tasks}  # by canonical id

        self.out_dir = plan_dir / names.OUT_DIR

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
    def design_uncovered(self) -> list[str]:
        """The REQ ids of research.md that no approved design decision names, in research order.

        Only the decision's own Requirements section counts (9 in a full decision, 5 in a light
        one); a REQ id mentioned elsewhere in the decision (its context, say) does not, and a
        decision without that section names none."""
        return self.design.uncovered(self.reqs, design_req_section)

    def spec_gate(self) -> str | None:
        """Why work after spec may not begin yet, or None (also None when the route has no spec).

        It never settles: a draft spec file holds design, conventions, plan and every task until it
        is approved."""
        if "spec" not in self.steps:
            return None
        state, draft = self.spec.state()
        if state == "missing":
            return "spec/ holds no file yet — the spec gate comes first"
        if draft is not None:
            return f"{self.spec.label(self.spec.ref(draft))} is still draft — the spec gate comes first"
        return None

    def design_gate(self) -> str | None:
        """Why work after design may not begin yet, or None (also None when the route has no design).

        The gate holds until there is a decision, every decision is approved, and every REQ of
        research.md is named in at least one approved decision."""
        if "design" not in self.steps:
            return None
        state, draft = self.design.state()
        if state == "missing":
            return "design/ holds no decision yet — the design gate comes first"
        if draft is not None:
            return f"{self.design.ref(draft)}.md is still draft — the design gate comes first"
        if uncovered := self.design_uncovered:
            return f"{', '.join(uncovered)} from research.md named in no approved design decision — the design gate comes first"
        return None

    def design_gaps(self, task: Task) -> list[tuple[Document, list[str]]]:
        """The approved decisions whose `governs` covers a path of the task's Files while its
        `design:` does not name them and its Decision log has no `design/NNN not needed: <reason>`
        line for them, each with those paths in Files order. Empty for a finished task or a
        route without design (REQ-018)."""
        if "design" not in self.steps or task.finished:
            return []
        waived = {m.group("nnn") for m in names.NOT_NEEDED_RE.finditer(section(task.body, "Decision log"))}
        out: list[tuple[Document, list[str]]] = []
        for d in self.design.docs:
            if not d.approved or d.path.stem in task.design_refs or d.path.stem[:3] in waived:
                continue
            entries = [e for e in as_list(d.meta.get(names.GOVERNS_FIELD)) if governs_problem(e) is None]
            paths = [f.path for f in task.files() if any(governs_covers(e, f.path) for e in entries)]
            if paths:
                out.append((d, paths))
        return out

    @property
    def conventions_settled(self) -> bool:
        """The conventions step was passed once and later work rests on it: plan.md exists (a route with
        plan), else a task folder does. From then on a draft conventions file holds only its own tasks."""
        return self.plan_path.exists() if "plan" in self.steps else bool(self.tasks)

    def conventions_gate(self) -> str | None:
        """Why work after conventions may not begin yet, or None (also None when the route has no conventions,
        and once the step is settled)."""
        if "conventions" not in self.steps or self.conventions_settled:
            return None
        state, draft = self.conventions.state()
        if state == "missing":
            return "conventions/ holds no file yet — the conventions gate comes first"
        if draft is not None:
            return f"{self.conventions.ref(draft)}.md is still draft — the conventions gate comes first"
        return None

    def conventions_doc_for(self, ref: str) -> Document | None:
        """The conventions file a task names in `conventions:` as `conventions/<area>.md`; any other form or path finds
        nothing."""
        return next((d for d in self.conventions.docs if f"{self.conventions.ref(d)}.md" == ref), None)

    def tasks_naming(self, doc: Document) -> list[Task]:
        """The tasks whose `conventions:` field names this conventions file."""
        ref = f"{self.conventions.ref(doc)}.md"
        return [t for t in self.tasks if ref in t.conventions_refs]

    def conventions_waits(self, task: Task) -> list[str]:
        """The conventions files a task names in `conventions:` that are missing, not written as `conventions/<area>.md`,
        or not approved, e.g. `conventions/naming.md (draft)`. Empty when the route has no conventions."""
        if "conventions" not in self.steps:
            return []
        out: list[str] = []
        for ref in task.conventions_refs:
            doc = self.conventions_doc_for(ref)
            if doc is None:
                well_formed = bool(names.CONVENTIONS_FILE_RE.match(ref))
                out.append(f"{ref} (missing)" if well_formed else f"{ref} ({names.CONVENTIONS_NOT_A_FILE})")
            elif not doc.approved:
                out.append(f"{ref} ({doc.status or 'no status'})")
        return out

    @property
    def plan_approved(self) -> bool:
        return self.plan_meta.get("status") == "approved"

    def folder_for(self, which: str) -> DocFolder | None:
        """The folder step that holds the document `which` names, e.g. `design/001-api-layer`."""
        return next((f for f in self.folders if f.path_for(which) is not None), None)

    def doc_path(self, which: str) -> Path:
        """The path of one approvable document: research, plan, one spec file named
        `spec/<capability>`, one design decision named `design/NNN-<slug>`, or one conventions file
        named `conventions/<area>`."""
        paths = {"research": self.research_path, "plan": self.plan_path}
        if which in names.APPROVABLE:
            return paths[which]
        if (folder := self.folder_for(which)) is not None:
            return folder.path_for(which)
        raise Refused(f"a plan document is {names.APPROVABLE_TEXT}: {which!r}")

    def document(self, which: str) -> Document:
        """One approvable document as its step reads it: a spec file with its record, research.md
        with its gated sections, else one file."""
        path = self.doc_path(which)
        folder = self.folder_for(which)
        if folder is not None:
            return folder.document(path)
        return ResearchDocument(path) if which == "research" else Document(path)

    _REQUIRED_DEFAULTS = {
        "plan.steps": names.DEFAULT_STEPS,
        "plan.review.mode": names.DEFAULT_REVIEW,
        "plan.cold-read.mode": names.DEFAULT_COLD_READ,
        "plan.executor.agent": names.DEFAULT_EXECUTOR,
    }

    def setting(self, path: str, task: Task | None = None):
        """The value of a policy field by its dotted path (`plan.review.mode`, `council.rounds`): the
        task's own at the same path without `plan.` when the task holds it, else the policy's, else
        the template's default. A blank value counts as not held."""
        own_path = path.removeprefix("plan.")
        if task is not None and own_path.split(".")[0] in names.TASK_BLOCKS:
            own = get_path(task.meta, own_path)
            if own is not None and own != "":
                return own
        value = get_path(self.policy_meta, path)
        if value is not None and value != "":
            return value
        if path in names.POLICY_DEFAULTS:
            return names.POLICY_DEFAULTS[path]
        return self._REQUIRED_DEFAULTS.get(path)

    def step_mode(self, step: str, task: Task | None = None) -> str:
        """Whether a step runs without the user (`auto`) or puts its decisions to the user (`manual`),
        by the policy's `council.steps.<step>`: the short form `auto` | `manual`, or a map's `mode`.
        A task may hold `council.steps.tasks` or `.review` at `manual` and so keep its own decisions
        with the user. A step left out, or a value of any other form, is `manual`."""
        if task is not None and step in names.TASK_COUNCIL_STEPS and get_path(task.meta, f"council.steps.{step}") == "manual":
            return "manual"
        value = get_path(self.policy_meta, f"council.steps.{step}")
        if isinstance(value, dict):
            value = value.get("mode")
        return value if value in names.COUNCIL_MODES else "manual"

    def council_for(self, step: str, task: Task | None = None) -> tuple[object, object]:
        """(roles, rounds) of the council that argues a step's decisions, each read on its own: the
        task's own `council.roles` / `council.rounds`, else the step's map in `council.steps`, else
        the group's `council.roles` / `council.rounds`, else the defaults. Unchecked, as `setting`
        returns values: a task holding roles only takes the step's rounds."""
        step_map = get_path(self.policy_meta, f"council.steps.{step}")
        out = []
        for key, default in (("roles", names.DEFAULT_COUNCIL_ROLES), ("rounds", names.DEFAULT_COUNCIL_ROUNDS)):
            candidates = [get_path(task.meta, f"council.{key}") if task is not None else None]
            candidates.append(step_map.get(key) if isinstance(step_map, dict) else None)
            candidates.append(get_path(self.policy_meta, f"council.{key}"))
            out.append(next((v for v in candidates if v is not None and v != ""), default))
        return out[0], out[1]

    @property
    def stops(self) -> list[str]:
        """Where an `auto` step hands its decision back to the user: `council.stops`, the defaults
        when the policy leaves it out, none for `[]`."""
        return as_list(self.setting("council.stops"))

    def review_mode(self, task: Task) -> str:
        """When this task is reviewed: its own `review.mode`, else the policy's."""
        return str(self.setting("plan.review.mode", task))

    def review_set(self, task: Task) -> list[str]:
        """Who reviews this task: its own `review.reviewers`, else the policy's."""
        return list(task.reviewers_field) if task.reviewers_field is not None else list(self.reviewers)

    def test_first(self, task: Task) -> bool:
        """Whether the task writes its tests before the change: its own `test-first.mode`, else the
        policy's, is `required`."""
        return self.setting("plan.test-first.mode", task) == "required"

    def cold_read_mode(self, task: Task) -> str:
        """When this task is read cold: its own `cold-read.mode`, else the policy's."""
        return str(self.setting("plan.cold-read.mode", task))

    def executor_for(self, task: Task) -> str:
        """Who carries out this task: its own `executor.agent`, else the policy's."""
        return str(self.setting("plan.executor.agent", task))

    def scope_tasks(self, scope: str) -> list[Task]:
        """The tasks of this plan in an accept scope, in their order, dropped ones left out: `all`
        every task, `task_NNN` that one, `task_NNN-task_MMM` those whose number lies between, both
        ends included. An end that is neither a task nor a row is refused."""
        live = [t for t in self.ordered(self.tasks) if t.status != "dropped"]
        if scope == "all":
            return live
        ends = scope.split("-")
        for ref in ends:
            if self.task(ref) is None and self.row(ref) is None:
                raise Refused(f"no task or row {ref}")
        low, high = task_key(ends[0]), task_key(ends[-1])
        # A range takes in the parts of its ends: task_1-task_3 holds task_3.2.
        return [t for t in live if t.key and low <= t.key and (t.key <= high or t.key[: len(high)] == high)]

    def final_reviewers(self) -> list[str]:
        """Who does the final review at accept: the policy's reviewers, else every review agent."""
        return list(self.reviewers) or agents.reviewer_ids()

    def task(self, ref: str) -> Task | None:
        short = canonical_id("_".join(ref.split("_")[:2]))
        return self.by_short.get(short) or next((t for t in self.tasks if t.name == ref), None)

    def row(self, ref: str) -> Row | None:
        short = canonical_id("_".join(ref.split("_")[:2]))
        return next((r for r in self.rows if canonical_id(r.id) == short), None)

    def parts_of(self, key: tuple[int, ...]) -> list[str]:
        """The canonical ids of the parts of the task with this key: the tasks and the rows not
        struck whose key is this key plus one number, in order."""
        if not key:
            return []
        child = lambda k: len(k) == len(key) + 1 and k[:-1] == key  # noqa: E731
        ids = {t.id for t in self.tasks if child(t.key)}
        ids |= {canonical_id(r.id) for r in self.rows if not r.dropped and child(task_key(r.id))}
        return sorted(ids, key=task_key)

    def spell(self, ref: str) -> str:
        """The id as this plan spells it — its task's folder, else its row — so a message names the
        task the way the plan does; the reference itself when nothing has that id."""
        if (t := self.task(ref)) is not None:
            return t.short
        return r.id if (r := self.row(ref)) is not None else ref

    def unwritten(self) -> list[Row]:
        return [r for r in self.rows if not r.dropped and canonical_id(r.id) not in self.by_short]

    def ordered(self, tasks: list[Task]) -> list[Task]:
        """Tasks in the order of plan.md section 3, then any task with no row, by number."""
        rank = {canonical_id(r.id): i for i, r in enumerate(self.rows)}
        return sorted(tasks, key=lambda t: (rank.get(t.id, len(rank)), t.key, t.name))

    def rank(self, refs: list[str]) -> int:
        """1, 2 or 3 for the highest priority among the spec requirements `refs` names (P1, P2, P3);
        4 when none carries one: a route without spec, a reference not found, no priority line."""
        found = [int(sr.priority[1]) for r in refs if (sr := self.spec_requirements.get(r)) is not None and sr.priority]
        return min(found, default=4)

    def priority(self, refs: list[str]) -> str | None:
        """The highest priority among the requirements `refs` names, `P1`…`P3`, or None."""
        rank = self.rank(refs)
        return f"P{rank}" if rank < 4 else None

    def by_priority(self, items: list) -> list:
        """Tasks or rows by the highest priority of what they satisfy, P1 first (REQ-009, Q78 A). The
        sort is stable, so the order `items` came in holds within one priority."""
        return sorted(items, key=lambda i: self.rank(i.satisfies))

    def row_waits(self, row: Row) -> list[str]:
        """The ids in the row's depends_on that are not finished: finished is a task that is, or a
        row struck as dropped."""
        out: list[str] = []
        for d in row.depends_on:
            task = self.task(d)
            if task is not None and task.finished:
                continue
            other = self.row(d)
            if task is None and other is not None and other.dropped:
                continue
            out.append(d)
        return out

    def rerun_decisions(self) -> list[Document]:
        """The decisions whose Confirmation accept reruns: approved, in force, and not
        `confirmation: manual`, in file order; none on a route without design (REQ-016)."""
        if "design" not in self.steps:
            return []
        return [d for d in self.design.docs if d.status == "approved" and str(d.meta.get(names.CONFIRMATION_FIELD) or "rerun") != "manual"]

    def manual_decisions(self) -> list[Document]:
        """The approved decisions marked `confirmation: manual`: left out of the rerun at accept."""
        if "design" not in self.steps:
            return []
        return [d for d in self.design.docs if d.status == "approved" and str(d.meta.get(names.CONFIRMATION_FIELD) or "rerun") == "manual"]

    def debt_lines(self, tasks: list[Task]) -> list[str]:
        """The `- Deviation:` and `- Debt:` entries of `tasks` that say something, in task order, as
        `- task_NNN: <kind>: <text>` (REQ-019)."""
        return [f"- {t.short}: {kind}: {text}" for t in tasks for kind in names.DEBT_KINDS for text in t.entries(kind) if text]

    def deferrable(self) -> list[str]:
        """The P3 spec requirements that no finished task carries, in their order: what accept may
        defer with its reason and the user's words (REQ-009). Empty on a route without spec."""
        done = {req for t in self.tasks if t.finished and t.status != "dropped" for req in t.satisfies}
        return [ref for ref, sr in self.spec_requirements.items() if sr.priority == "P3" and ref not in done]

    def next_unwritten(self) -> Row | None:
        """The row to elaborate next: of the unwritten rows whose dependencies are finished, the first
        by priority (Q83 A); when none is free, the first unwritten row; None when none is left."""
        rows = self.unwritten()
        free = [r for r in rows if not self.row_waits(r)]
        if free:
            return self.by_priority(free)[0]
        return rows[0] if rows else None

    def used_numbers(self) -> set[int]:
        nums = {t.number for t in self.tasks if t.number is not None}
        return nums | {task_key(r.id)[0] for r in self.rows if task_key(r.id)}

    def uncarried_reqs(self) -> list[str]:
        """The ids no task (a dropped one aside) and no listed row carries, in their order: research's
        REQ ids, or the spec's requirements on a route with spec."""
        covered = {req for t in self.tasks if t.status != "dropped" for req in t.satisfies}
        covered |= self.listed_satisfies()
        return [req for req in self.trace_ids if req not in covered]

    @property
    def spec_requirements(self) -> dict[str, SpecRequirement]:
        """Every ADDED requirement of every spec file, by id `<capability>#<name>`, in file order;
        the first of two blocks with one name wins (OpenSpec reports the duplicate). Empty on a
        route without spec. Computed once per Plan."""
        if not hasattr(self, "_spec_requirements"):
            found: dict[str, SpecRequirement] = {}
            if "spec" in self.steps:
                for doc in self.spec.docs:
                    capability = self.spec.capability(doc)
                    for block in openspec.delta(doc.content).added:
                        ref = f"{capability}#{block.name}"
                        found.setdefault(ref, SpecRequirement(ref, capability, block, doc))
            self._spec_requirements = found
        return self._spec_requirements

    @property
    def trace_ids(self) -> list[str]:
        """What a task traces to: the spec's requirements on a route with spec, else research's REQ ids."""
        return list(self.spec_requirements) if "spec" in self.steps else self.reqs

    def trace_problem(self, ref: str) -> str | None:
        """None when `ref` names something this plan traces to; else what is wrong with it."""
        if "spec" not in self.steps:
            return None if not self.reqs or ref in self.reqs else f"{ref}, which research.md section 5 does not define"
        if names.REQ_ID_RE.match(ref):
            return f"{ref} is a research REQ, but on a route with spec a task names spec requirements: <capability>#<requirement name>"
        m = names.SPEC_REQ_RE.match(ref)
        if not m:
            return f"{ref!r} is not <capability>#<requirement name>"
        if ref in self.spec_requirements:
            return None
        capability, name = m.group(1), m.group(2)
        if not any(self.spec.capability(d) == capability for d in self.spec.docs):
            return f"{ref}: spec/{capability} does not exist"
        right = next((r for r, sr in self.spec_requirements.items() if sr.capability == capability and openspec.fold(sr.block.name) == openspec.fold(name)), None)
        if right is not None:
            return f"{ref}: spec/{capability}/spec.md spells it {right}"
        return f"{ref}: spec/{capability}/spec.md has no requirement {name!r}"

    def listed_satisfies(self) -> set[str]:
        return {req for r in self.rows if not r.dropped for req in r.satisfies}

    def nested_plan(self, task: Task, ref: str) -> "Plan | None":
        path = task.dir / ref
        return Plan(path) if path.is_dir() else None

    def dep_state(self, task: Task, dep: str) -> str | None:
        """None when the dependency is finished, otherwise what it is waiting on."""
        if dep.startswith(names.PLAN_DIR_PREFIX):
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

    def creators(self) -> dict[str, str]:
        """Each `create` path of a written task (POSIX, lower case) and the task that creates it."""
        out: dict[str, str] = {}
        for t in self.tasks:
            for f in t.files():
                if f.action == "create":
                    out.setdefault(Path(f.path).as_posix().lower(), t.short)
        return out

    def ordered_pair(self, a: Task, b: Task) -> bool:
        """Whether one of the two tasks reaches the other through `depends_on`, the tasks' and the
        plan rows', transitively."""
        graph: dict[str, set[str]] = {canonical_id(r.id): {canonical_id(d) for d in r.depends_on} for r in self.rows}
        for t in self.tasks:
            graph.setdefault(t.id, set()).update(t.dep_ids)

        def reaches(start: str, goal: str) -> bool:
            seen, todo = set(), [start]
            while todo:
                node = todo.pop()
                if node == goal:
                    return True
                if node not in seen:
                    seen.add(node)
                    todo.extend(graph.get(node, ()))
            return False

        return reaches(a.id, b.id) or reaches(b.id, a.id)

    def overlaps(self) -> list[tuple[Task, Task, list[str]]]:
        """Each pair of unfinished tasks of this plan that change a common path with no order
        between them: no `depends_on` either way, and no `order free with` in either Decision log."""
        open_tasks = [t for t in self.tasks if not t.finished]
        out: list[tuple[Task, Task, list[str]]] = []
        for i, a in enumerate(open_tasks):
            for b in open_tasks[i + 1 :]:
                shared = a.file_set() & b.file_set()
                if not shared or b.id in a.order_free() or a.id in b.order_free() or self.ordered_pair(a, b):
                    continue
                out.append((a, b, sorted(shared)))
        return out

    def waits(self, task: Task) -> list[str]:
        """Everything a task waits on before it may run: unfinished dependencies, then conventions files
        it names that are not approved."""
        return self.blockers(task) + self.conventions_waits(task)

    def documents(self) -> list[Path]:
        """Every plan file drafts.py creates and stamps: policy, research, spec records, design
        decisions, conventions files, plan, tasks, verdicts. A spec file's spec.md has no frontmatter,
        so its record.md carries the stamp."""
        out = [p for p in (self.policy_path, self.research_path) if p.is_file()]
        out += [d.path for f in self.folders for d in f.docs]
        out += [p for p in (self.plan_path,) if p.is_file()]
        out += [t.path for t in self.tasks if t.path.is_file()]
        out += sorted(self.dir.glob(names.ACCEPT_GLOB))
        return out

    def acceptances(self) -> list[Path]:
        return sorted(self.dir.glob(names.ACCEPT_GLOB))
