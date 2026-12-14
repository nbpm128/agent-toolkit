#!/usr/bin/env python3
"""Course state for the teacher skill.

Courses live in courses/<course-id>/ under --root (the current directory by default).

Commands:
  list                          every course: program, lessons ready, progress, reviews due today
  new <course>                  create a course folder from the templates; never touches an existing one
  approve <course>              mark the program approved (only on the learner's explicit word)
  status <course> [--topic T]   where we are, the next batch of lessons to prepare, what comes next;
                                --topic: the chosen topic
  log <course> <topic> ...      record an attempt and apply the status, review and support transitions
  set-level <course> <topic> N  change a topic's support level at the learner's request
  check <course>                validate the format of course.md and journal.md

The script reads no meaning. It does not draft the program, write lessons, grade answers or decide
whether an attempt passed: the agent does that and passes the outcome to `log`. The script only
guarantees the same answer for the same files. It does not guess at an ambiguous row; it reports it
as a format error. In lessons it checks nothing but template leftovers.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"
COURSES_DIR, COURSE_FILE, JOURNAL_FILE = "courses", "course.md", "journal.md"
LESSONS_DIR, EXERCISES_DIR, MATERIALS_DIR = "lessons", "exercises", "materials"

# The program: the `program` field in the frontmatter of course.md.
PROGRAM_KEY, DRAFT, APPROVED = "program", "draft", "approved"
PROGRAM_VALUES = (DRAFT, APPROVED)

# Lessons are prepared in batches: the `batch` field in the frontmatter of course.md.
BATCH_KEY, DEFAULT_BATCH = "batch", 5

# Topic statuses.
NEW, ACTIVE, MASTERED, KNOWN, SKIPPED = "new", "active", "mastered", "known", "skipped"
STATUSES = (NEW, ACTIVE, MASTERED, KNOWN, SKIPPED)
CLOSED = (MASTERED, KNOWN, SKIPPED)
REVIEWED = (MASTERED, KNOWN)

# Spaced review: the step is an index into INTERVALS (days until the next review).
INTERVALS = (1, 3, 7, 14, 30)
KNOWN_FIRST_STEP = 2  # a topic marked known by the diagnostic is first reviewed in 7 days

# Support level of a topic: 4 is full scaffolding, 0 is working alone.
LEVEL_MIN, LEVEL_MAX = 0, 4
LEVEL_AFTER_PARTIAL_DIAGNOSTIC = 3
LEVEL_AFTER_FAILED_KNOWN_REVIEW = 3
FADE_STREAK = 3  # this many passed practice attempts in a row at the current level lower it by 1...
FADE_MAX_HINT = 1  # ...if none of them needed a hint above this rung
RESTORE_STREAK = 2  # this many failed practice attempts in a row at the current level raise it by 1
READY_MAX_LEVEL = 2  # offer the unassisted checkpoint once the level is at most this
WEEK_DAYS = 7
REVIEW_SHOW_MAX = 5  # status shows at most this many due reviews; the rest wait

NONE = "—"
KINDS = ("diagnostic", "lesson", "practice", "checkpoint", "review", "skip", "level", "weekly", "summary")
LOG_KINDS = tuple(k for k in KINDS if k != "level")
NO_TOPIC_KINDS = ("weekly", "summary")
NEEDS_RESULT = ("diagnostic", "practice", "checkpoint", "review")
NEEDS_HELP = ("practice", "checkpoint", "review")
RESULTS = ("pass", "partial", "fail")
SELF, SOLUTION, HINT_PREFIX, HINT_MAX = "self", "solution", "hint:", 5
HELP_VALUES = (SELF, SOLUTION) + tuple(f"{HINT_PREFIX}{n}" for n in range(HINT_MAX + 1))

COURSE_HEADER = ("id", "stage", "topic", "requires", "status", "support", "review", "step")
JOURNAL_HEADER = (
    "date", "topic", "kind", "result", "help", "level",
    "confidence before", "confidence after", "note",
)
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SEP_CELL = re.compile(r"^:?-{3,}:?$")


class CourseError(Exception):
    pass


# ---------- text and tables ----------

def split_row(line: str) -> list[str] | None:
    s = line.strip()
    if len(s) < 2 or not (s.startswith("|") and s.endswith("|")):
        return None
    return [c.strip() for c in s[1:-1].split("|")]


def find_table(lines: list[str], header: tuple[str, ...], path: Path) -> tuple[int, int]:
    """(first data line, line after the table). No table is a loud error."""
    for i, line in enumerate(lines):
        cells = split_row(line)
        if cells is not None and tuple(cells) == header:
            sep = split_row(lines[i + 1]) if i + 1 < len(lines) else None
            if not sep or len(sep) != len(header) or not all(SEP_CELL.match(c) for c in sep):
                raise CourseError(f"{path}: the table header is not followed by a |---| separator row")
            end = i + 2
            while end < len(lines) and split_row(lines[end]) is not None:
                end += 1
            return i + 2, end
    raise CourseError(f"{path}: no table with the header | {' | '.join(header)} |")


def format_row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def clean_cell(text: str) -> str:
    text = " ".join(text.split()).replace("|", "/")
    return text or NONE


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def write_lines(path: Path, lines: list[str]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def frontmatter_bounds(lines: list[str]) -> tuple[int, int] | None:
    if not lines or lines[0].strip() != "---":
        return None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return 1, i
    return None


def frontmatter(lines: list[str]) -> dict[str, str]:
    meta: dict[str, str] = {}
    bounds = frontmatter_bounds(lines)
    if bounds:
        for line in lines[bounds[0]:bounds[1]]:
            key, sep, value = line.partition(":")
            if sep:
                meta[key.strip()] = value.split(" #")[0].strip()
    return meta


def template_leftovers(lines: list[str]) -> list[tuple[int, str]]:
    """Template leftovers: {{…}} and paragraphs wholly inside square brackets (not links)."""
    found = []
    in_code = False
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if "{{" in s:
            found.append((n, "template not filled in: " + s[:60]))
        elif s.startswith("[") and s.endswith("]") and "](" not in s:
            found.append((n, "a template instruction in square brackets is left"))
    return found


def valid_date(text: str) -> bool:
    if not DATE_RE.match(text):
        return False
    try:
        dt.date.fromisoformat(text)
        return True
    except ValueError:
        return False


# ---------- course model ----------

class Course:
    def __init__(self, root: Path, cid: str):
        if not ID_RE.match(cid):
            raise CourseError(f"course id {cid!r}: use lowercase kebab-case")
        self.id = cid
        self.dir = root / COURSES_DIR / cid
        self.course_path = self.dir / COURSE_FILE
        self.journal_path = self.dir / JOURNAL_FILE
        if not self.course_path.is_file():
            raise CourseError(f"no course {cid!r}: {self.course_path} not found (course.py list shows the courses)")
        if not self.journal_path.is_file():
            raise CourseError(f"no journal: {self.journal_path} not found")
        self.course_lines = read_lines(self.course_path)
        self.journal_lines = read_lines(self.journal_path)
        self.t_start, self.t_end = find_table(self.course_lines, COURSE_HEADER, self.course_path)
        self.j_start, self.j_end = find_table(self.journal_lines, JOURNAL_HEADER, self.journal_path)
        self.topics = [split_row(l) for l in self.course_lines[self.t_start:self.t_end]]
        self.entries = [split_row(l) for l in self.journal_lines[self.j_start:self.j_end]]
        self.meta = frontmatter(self.course_lines)

    @property
    def program(self) -> str:
        return self.meta.get(PROGRAM_KEY, "")

    @property
    def batch(self) -> int:
        raw = self.meta.get(BATCH_KEY, str(DEFAULT_BATCH))
        return int(raw) if raw.isdigit() and int(raw) >= 1 else DEFAULT_BATCH

    @property
    def title(self) -> str:
        return self.meta.get("course", self.id)

    def t(self, row: list[str], col: str) -> str:
        return row[COURSE_HEADER.index(col)]

    def tset(self, row: list[str], col: str, value: str) -> None:
        row[COURSE_HEADER.index(col)] = value

    def e(self, row: list[str], col: str) -> str:
        return row[JOURNAL_HEADER.index(col)]

    def topic(self, tid: str) -> list[str]:
        for row in self.topics:
            if self.t(row, "id") == tid:
                return row
        raise CourseError(f"no topic {tid!r} in {self.course_path}")

    def prereqs(self, row: list[str]) -> list[str]:
        raw = self.t(row, "requires")
        return [] if raw == NONE else [p.strip() for p in raw.split(",")]

    def lesson_path(self, tid: str) -> Path:
        return self.dir / LESSONS_DIR / f"{tid}.md"

    def lesson_ready(self, tid: str) -> bool:
        path = self.lesson_path(tid)
        return path.is_file() and not template_leftovers(read_lines(path))

    def lessons_ready(self) -> int:
        return sum(self.lesson_ready(self.t(r, "id")) for r in self.topics)

    def set_program(self, value: str) -> None:
        bounds = frontmatter_bounds(self.course_lines)
        if not bounds:
            raise CourseError(f"{self.course_path}: no frontmatter")
        for i in range(*bounds):
            if self.course_lines[i].partition(":")[0].strip() == PROGRAM_KEY:
                self.course_lines[i] = f"{PROGRAM_KEY}: {value}"
                break
        else:
            self.course_lines.insert(bounds[1], f"{PROGRAM_KEY}: {value}")
            self.t_start += 1
            self.t_end += 1
        self.meta[PROGRAM_KEY] = value

    def save(self) -> None:
        self.course_lines[self.t_start:self.t_end] = [format_row(r) for r in self.topics]
        self.journal_lines[self.j_start:self.j_end] = [format_row(r) for r in self.entries]
        write_lines(self.course_path, self.course_lines)
        write_lines(self.journal_path, self.journal_lines)

    # ---------- format check ----------

    def validate(self, strict: bool | None = None) -> list[str]:
        """strict: also require a filled-in program. Defaults to strict for an approved program."""
        if strict is None:
            strict = self.program == APPROVED
        f: list[str] = []
        cp, jp = self.course_path, self.journal_path
        if self.program not in PROGRAM_VALUES:
            f.append(f"{cp}: the frontmatter field {PROGRAM_KEY!r} must be {DRAFT} or {APPROVED}")
        batch = self.meta.get(BATCH_KEY)
        if batch is not None and not (batch.isdigit() and int(batch) >= 1):
            f.append(f"{cp}: the frontmatter field {BATCH_KEY!r} must be a whole number of at least 1")
        if strict:
            f.extend(f"{cp}:{n}: {msg}" for n, msg in template_leftovers(self.course_lines))
            if not self.topics:
                f.append(f"{cp}: the topic table has no rows")
        ids: list[str] = []
        for k, row in enumerate(self.topics):
            where = f"{cp}:{self.t_start + k + 1}"
            if len(row) != len(COURSE_HEADER):
                f.append(f"{where}: {len(row)} cells, {len(COURSE_HEADER)} expected")
                continue
            tid = self.t(row, "id")
            if not ID_RE.match(tid):
                f.append(f"{where}: id {tid!r}: use lowercase kebab-case")
            if tid in ids:
                f.append(f"{where}: id {tid!r} is repeated")
            ids.append(tid)
            for col in ("stage", "topic"):
                if self.t(row, col) in ("", NONE):
                    f.append(f"{where}: the {col!r} column is empty")
            status = self.t(row, "status")
            if status not in STATUSES:
                f.append(f"{where}: status {status!r} is not one of {', '.join(STATUSES)}")
            level = self.t(row, "support")
            if not (level.isdigit() and LEVEL_MIN <= int(level) <= LEVEL_MAX):
                f.append(f"{where}: support {level!r}: a number {LEVEL_MIN}-{LEVEL_MAX} expected")
            review, step = self.t(row, "review"), self.t(row, "step")
            if status in REVIEWED:
                if not valid_date(review):
                    f.append(f"{where}: a {status} topic needs a review date YYYY-MM-DD")
                if not (step.isdigit() and int(step) < len(INTERVALS)):
                    f.append(f"{where}: a {status} topic needs a step 0-{len(INTERVALS) - 1}")
            elif status in STATUSES and (review != NONE or step != NONE):
                f.append(f"{where}: a {status} topic has review and step {NONE!r}")
        id_set = set(ids)
        for k, row in enumerate(self.topics):
            if len(row) != len(COURSE_HEADER):
                continue
            where = f"{cp}:{self.t_start + k + 1}"
            for p in self.prereqs(row):
                if p == self.t(row, "id"):
                    f.append(f"{where}: the topic requires itself")
                elif p not in id_set:
                    f.append(f"{where}: prerequisite {p!r} is not a topic id")
        f.extend(self.cycles())
        for k, row in enumerate(self.entries):
            where = f"{jp}:{self.j_start + k + 1}"
            if len(row) != len(JOURNAL_HEADER):
                f.append(f"{where}: {len(row)} cells, {len(JOURNAL_HEADER)} expected")
                continue
            if not valid_date(self.e(row, "date")):
                f.append(f"{where}: the date is not YYYY-MM-DD")
            topic = self.e(row, "topic")
            if topic != NONE and topic not in id_set:
                f.append(f"{where}: topic {topic!r} is not in the course")
            if self.e(row, "kind") not in KINDS:
                f.append(f"{where}: kind {self.e(row, 'kind')!r} is not one of {', '.join(KINDS)}")
            if self.e(row, "result") not in (*RESULTS, NONE):
                f.append(f"{where}: result {self.e(row, 'result')!r} is not one of {', '.join(RESULTS)}")
            if self.e(row, "help") not in (*HELP_VALUES, NONE):
                f.append(f"{where}: help {self.e(row, 'help')!r} is not self, hint:0-hint:{HINT_MAX} or solution")
            lv = self.e(row, "level")
            if lv != NONE and not (lv.isdigit() and LEVEL_MIN <= int(lv) <= LEVEL_MAX):
                f.append(f"{where}: level {lv!r}: a number {LEVEL_MIN}-{LEVEL_MAX} or {NONE!r} expected")
            for col in ("confidence before", "confidence after"):
                v = self.e(row, col)
                if v != NONE and not (v.isdigit() and 0 <= int(v) <= 100):
                    f.append(f"{where}: {col} {v!r}: a number 0-100 or {NONE!r} expected")
        return f

    def cycles(self) -> list[str]:
        graph = {self.t(r, "id"): self.prereqs(r) for r in self.topics if len(r) == len(COURSE_HEADER)}
        state: dict[str, int] = {}
        found: list[str] = []

        def visit(node: str, path: list[str]) -> None:
            state[node] = 1
            for nxt in graph.get(node, []):
                if nxt not in graph:
                    continue
                if state.get(nxt) == 1:
                    cycle = path[path.index(nxt):] + [nxt] if nxt in path else [node, nxt]
                    found.append(f"{self.course_path}: prerequisite cycle: {' -> '.join(cycle)}")
                elif state.get(nxt) is None:
                    visit(nxt, path + [nxt])
            state[node] = 2

        for node in graph:
            if state.get(node) is None:
                visit(node, [node])
        return found

    def require_valid(self) -> None:
        findings = self.validate()
        if findings:
            raise CourseError("the course files have errors; fix them and run check:\n  - " + "\n  - ".join(findings))


# ---------- derived state ----------

def topic_entries(course: Course, tid: str, kinds: tuple[str, ...]) -> list[list[str]]:
    return [r for r in course.entries if course.e(r, "topic") == tid and course.e(r, "kind") in kinds]


def help_ok_for_fading(value: str) -> bool:
    if value == SELF:
        return True
    if value.startswith(HINT_PREFIX):
        return int(value[len(HINT_PREFIX):]) <= FADE_MAX_HINT
    return False


def open_prereqs(course: Course, row: list[str]) -> list[str]:
    return [p for p in course.prereqs(row) if course.t(course.topic(p), "status") not in CLOSED]


def recommended_topic(course: Course) -> list[str] | None:
    for row in course.topics:
        if course.t(row, "status") == ACTIVE:
            return row
    for row in course.topics:
        if course.t(row, "status") == NEW and not open_prereqs(course, row):
            return row
    return None


def due_reviews(course: Course, today: dt.date) -> list[list[str]]:
    return sorted(
        (r for r in course.topics if course.t(r, "status") in REVIEWED
         and dt.date.fromisoformat(course.t(r, "review")) <= today),
        key=lambda r: course.t(r, "review"),
    )


def checkpoint_ready(course: Course, row: list[str]) -> bool:
    if int(course.t(row, "support")) > READY_MAX_LEVEL:
        return False
    recent = topic_entries(course, course.t(row, "id"), ("practice", "checkpoint"))
    if not recent:
        return False
    last = recent[-1]
    return (
        course.e(last, "kind") == "practice"
        and course.e(last, "result") == "pass"
        and help_ok_for_fading(course.e(last, "help"))
    )


def weekly_due(course: Course, today: dt.date) -> bool:
    if not course.entries:
        return False
    first = min(dt.date.fromisoformat(course.e(r, "date")) for r in course.entries)
    if (today - first).days < WEEK_DAYS:
        return False
    weekly = [dt.date.fromisoformat(course.e(r, "date")) for r in course.entries if course.e(r, "kind") == "weekly"]
    return not weekly or (today - max(weekly)).days >= WEEK_DAYS


def next_batch(course: Course, start: list[str] | None = None) -> list[str]:
    """Ids of the next lessons to prepare: open topics with no ready lesson, in table order,
    at most `batch` of them. A chosen topic with no lesson goes first."""
    todo = [r for r in course.topics
            if course.t(r, "status") not in CLOSED and not course.lesson_ready(course.t(r, "id"))]
    if start is not None and start in todo:
        i = todo.index(start)
        todo = todo[i:] + todo[:i]
    return [course.t(r, "id") for r in todo[:course.batch]]


def last_prepared(course: Course, row: list[str] | None) -> bool:
    """The topic's lesson is ready and no other open topic has one: after it, preparation is due."""
    if row is None or course.t(row, "status") in CLOSED or not course.lesson_ready(course.t(row, "id")):
        return False
    others = [r for r in course.topics if r is not row and course.t(r, "status") not in CLOSED]
    return bool(others) and not any(course.lesson_ready(course.t(r, "id")) for r in others)


def describe_topic(course: Course, row: list[str]) -> str:
    tid = course.t(row, "id")
    opened = open_prereqs(course, row)
    skipped = [p for p in course.prereqs(row) if course.t(course.topic(p), "status") == SKIPPED]
    parts = [
        f"status {course.t(row, 'status')}",
        f"support {course.t(row, 'support')}",
        f"lesson {'ready' if course.lesson_ready(tid) else 'not ready'}",
    ]
    if opened:
        parts.append(f"prerequisites not closed: {', '.join(opened)}")
    if skipped:
        parts.append(f"prerequisites skipped: {', '.join(skipped)}")
    return f"{tid} — {course.t(row, 'topic')} ({'; '.join(parts)})"


# ---------- commands ----------

def cmd_list(root: Path, today: dt.date) -> int:
    base = root / COURSES_DIR
    dirs = sorted(d for d in base.iterdir() if (d / COURSE_FILE).is_file()) if base.is_dir() else []
    if not dirs:
        print(f"no courses ({base} is empty or missing)")
        print("next: offer to make a course — references/program.md")
        return 0
    for d in dirs:
        try:
            c = Course(root, d.name)
        except CourseError as err:
            print(f"- {d.name}: format error — {err}")
            continue
        if c.validate():
            print(f"- {d.name}: files have errors — course.py check {d.name}")
            continue
        total = len(c.topics)
        if c.program != APPROVED:
            print(f"- {d.name} \"{c.title}\": program draft, {total} topics in the draft")
            continue
        closed = sum(c.t(r, "status") in CLOSED for r in c.topics)
        last = max((c.e(r, "date") for r in c.entries), default="none")
        print(
            f"- {d.name} \"{c.title}\": program approved; lessons ready {c.lessons_ready()}/{total} (batch {c.batch}); "
            f"topics closed {closed}/{total}; reviews due today {len(due_reviews(c, today))}; "
            f"last entry {last}"
        )
    return 0


def cmd_new(root: Path, cid: str) -> int:
    if not ID_RE.match(cid):
        raise CourseError(f"course id {cid!r}: use lowercase kebab-case")
    cdir = root / COURSES_DIR / cid
    if (cdir / COURSE_FILE).exists() or (cdir / JOURNAL_FILE).exists():
        raise CourseError(f"course {cid!r} already exists in {cdir}: new does not overwrite it")
    for sub in (LESSONS_DIR, EXERCISES_DIR, MATERIALS_DIR):
        (cdir / sub).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ASSETS / COURSE_FILE, cdir / COURSE_FILE)
    shutil.copyfile(ASSETS / JOURNAL_FILE, cdir / JOURNAL_FILE)
    print(f"created: {cdir} (course.md with a draft program, journal.md, {LESSONS_DIR}/, {EXERCISES_DIR}/, {MATERIALS_DIR}/)")
    return 0


def cmd_approve(root: Path, cid: str) -> int:
    course = Course(root, cid)
    findings = course.validate(strict=True)
    if findings:
        raise CourseError("the program cannot be approved while it has errors or template leftovers:\n  - " + "\n  - ".join(findings))
    if course.program == APPROVED:
        print(f"the program of {cid} is already approved")
        return 0
    course.set_program(APPROVED)
    course.save()
    print(f"the program of {cid} is approved: {len(course.topics)} topics, lessons ready {course.lessons_ready()}")
    return 0


def cmd_status(root: Path, cid: str, today: dt.date, topic: str | None) -> int:
    course = Course(root, cid)
    findings = course.validate()
    print(f"course: {cid} \"{course.title}\"")
    if findings:
        print("files have errors:")
        for item in findings:
            print(f"  - {item}")
        print(f"next: fix the errors, then course.py check {cid}")
        return 1
    if course.program != APPROVED:
        print(f"program: draft, {len(course.topics)} topics")
        print("next: agree the program with the learner — references/program.md")
        return 0
    total = len(course.topics)
    ready = course.lessons_ready()
    st = [course.t(r, "status") for r in course.topics]
    closed = sum(s in CLOSED for s in st)
    print("program: approved")
    print(f"lessons ready: {ready}/{total}; batch size: {course.batch}")
    print(f"today: {today.isoformat()}")
    print(
        f"progress: closed {closed}/{total} ({round(100 * closed / total)}%) — "
        + ", ".join(f"{s} {st.count(s)}" for s in STATUSES)
    )
    due = due_reviews(course, today)
    if due:
        shown = due[:REVIEW_SHOW_MAX]
        items = []
        for r in shown:
            late = (today - dt.date.fromisoformat(course.t(r, "review"))).days
            items.append(f"{course.t(r, 'id')} ({course.t(r, 'topic')}{f', {late} days overdue' if late else ''})")
        rest = f"; {len(due) - len(shown)} more wait" if len(due) > len(shown) else ""
        print(f"reviews today: {'; '.join(items)}{rest}")
    else:
        print("reviews today: none")
    rec = recommended_topic(course)
    print(f"recommended topic: {describe_topic(course, rec) if rec else 'none — every topic is closed'}")
    chosen = course.topic(topic) if topic else rec
    if topic:
        print(f"chosen topic: {describe_topic(course, chosen)}")
    summaries = [r for r in course.entries if course.e(r, "kind") == "summary"]
    if summaries:
        last = summaries[-1]
        print(f"next step from the last session ({course.e(last, 'date')}): {course.e(last, 'note')}")
    else:
        print("next step from the last session: none recorded")
    last_date = max((course.e(r, "date") for r in course.entries), default=None)
    print(f"last journal entry: {last_date or 'none'}")
    print(f"weekly review: {'due — references/modes.md' if weekly_due(course, today) else 'not due'}")
    batch = next_batch(course, chosen)
    if batch:
        print(f"next batch to prepare: {', '.join(batch)}")
    if last_prepared(course, chosen):
        print(
            f"last prepared lesson: {course.t(chosen, 'id')} is the last topic with a ready lesson; "
            "tell the learner, and prepare the next batch after it — references/preparation.md"
        )

    if due and not topic:
        step = "review the topics listed — references/review.md"
    elif chosen is not None and course.t(chosen, "status") not in CLOSED and not course.lesson_ready(course.t(chosen, "id")):
        step = f"prepare the next batch: {', '.join(batch)} — references/preparation.md"
    elif chosen is None:
        step = "the course is complete — references/modes.md"
    elif course.t(chosen, "status") in CLOSED:
        step = f"topic {course.t(chosen, 'id')} is already closed ({course.t(chosen, 'status')}): review it or choose another"
    elif checkpoint_ready(course, chosen):
        step = "offer the unassisted checkpoint — references/checkpoint.md"
    else:
        step = f"lesson on {course.t(chosen, 'id')} at support level {course.t(chosen, 'support')} — references/support-levels.md"
    print(f"next: {step}")
    return 0


def parse_help(value: str | None) -> str:
    if value is None:
        return NONE
    if value in (SELF, SOLUTION):
        return value
    m = re.fullmatch(r"hint:(\d)", value)
    if m and int(m.group(1)) <= HINT_MAX:
        return value
    raise CourseError(f"--assist {value!r}: use self, hint:0-hint:{HINT_MAX} or solution")


def parse_conf(value: str | None) -> str:
    if value is None:
        return NONE
    if not (value.isdigit() and 0 <= int(value) <= 100):
        raise CourseError(f"confidence {value!r}: a number 0-100 expected")
    return value


def cmd_log(root: Path, today: dt.date, args: argparse.Namespace) -> int:
    course = Course(root, args.course)
    course.require_valid()
    if course.program != APPROVED:
        raise CourseError(f"the program of {args.course} is still a draft: lessons are logged only after it is approved")
    kind = args.kind
    if kind in NEEDS_RESULT and args.result is None:
        raise CourseError(f"kind {kind} needs --result pass|partial|fail")
    if kind in NEEDS_HELP and args.help_ is None:
        raise CourseError(f"kind {kind} needs --assist self|hint:N|solution")
    result = args.result or NONE
    help_ = parse_help(args.help_)
    changes: list[str] = []

    if kind in NO_TOPIC_KINDS:
        if args.topic != "-":
            raise CourseError(f"kind {kind} takes no topic: pass '-' instead of an id")
        row, tid, level_before = None, NONE, NONE
    else:
        row = course.topic(args.topic)
        tid = args.topic
        level_before = course.t(row, "support")
    status = course.t(row, "status") if row else None

    def set_status(new: str) -> None:
        changes.append(f"status: {course.t(row, 'status')} -> {new}")
        course.tset(row, "status", new)

    def set_level(new: int) -> None:
        old = int(course.t(row, "support"))
        if new != old:
            changes.append(f"support: {old} -> {new}")
            course.tset(row, "support", str(new))

    def schedule(step: int | None) -> None:
        if step is None:
            course.tset(row, "step", NONE)
            course.tset(row, "review", NONE)
            changes.append("review: cleared")
            return
        when = today + dt.timedelta(days=INTERVALS[step])
        course.tset(row, "step", str(step))
        course.tset(row, "review", when.isoformat())
        changes.append(f"review: {when.isoformat()} (in {INTERVALS[step]} days)")

    if kind == "diagnostic":
        if status != NEW:
            raise CourseError(f"the diagnostic is only for new topics, and {tid} is {status}")
        if args.result == "pass":
            set_status(KNOWN)
            schedule(KNOWN_FIRST_STEP)
        elif args.result == "partial":
            set_level(LEVEL_AFTER_PARTIAL_DIAGNOSTIC)
    elif kind == "lesson":
        if status == NEW:
            set_status(ACTIVE)
    elif kind == "practice":
        if status == SKIPPED:
            raise CourseError(f"{tid} is skipped; to come back to it, log a lesson")
        if status == NEW:
            set_status(ACTIVE)
    elif kind == "checkpoint":
        if status not in (NEW, ACTIVE):
            raise CourseError(f"a checkpoint is only for {NEW} and {ACTIVE} topics, and {tid} is {status}; for closed topics use review")
        if help_ != SELF:
            raise CourseError(
                "a checkpoint counts only without help (--assist self). "
                "If there was a hint or a solution, it is practice: log --kind practice"
            )
        if args.result == "pass":
            set_status(MASTERED)
            schedule(0)
        else:
            if status == NEW:
                set_status(ACTIVE)
            set_level(min(LEVEL_MAX, int(level_before) + 1))
    elif kind == "review":
        if status not in REVIEWED:
            raise CourseError(f"a review is only for {MASTERED} and {KNOWN} topics, and {tid} is {status}")
        step = int(course.t(row, "step"))
        if args.result == "fail" or help_ != SELF:
            if status == KNOWN:
                set_status(ACTIVE)
                set_level(LEVEL_AFTER_FAILED_KNOWN_REVIEW)
                schedule(None)
                changes.append("the diagnostic 'known' did not hold: the topic is active again")
            else:
                schedule(0)
        elif args.result == "pass":
            schedule(min(step + 1, len(INTERVALS) - 1))
        else:
            schedule(step)
    elif kind == "skip":
        if status not in (NEW, ACTIVE):
            raise CourseError(f"only a {NEW} or {ACTIVE} topic can be skipped, and {tid} is {status}")
        set_status(SKIPPED)

    course.entries.append([
        today.isoformat(), tid, kind, result, help_, level_before,
        parse_conf(args.conf_before), parse_conf(args.conf_after), clean_cell(args.note or ""),
    ])

    if kind == "practice" and course.t(row, "status") == ACTIVE:
        level = int(course.t(row, "support"))
        streak = []
        for r in reversed(topic_entries(course, tid, ("practice",))):
            if course.e(r, "level") != str(level):
                break
            streak.append(r)
        last_fade = streak[:FADE_STREAK]
        last_restore = streak[:RESTORE_STREAK]
        if level > LEVEL_MIN and len(last_fade) == FADE_STREAK and all(
            course.e(r, "result") == "pass" and help_ok_for_fading(course.e(r, "help")) for r in last_fade
        ):
            set_level(level - 1)
        elif level < LEVEL_MAX and len(last_restore) == RESTORE_STREAK and all(
            course.e(r, "result") == "fail" for r in last_restore
        ):
            set_level(level + 1)

    course.save()
    print(f"logged: {format_row(course.entries[-1])}")
    print("changes: " + ("; ".join(changes) if changes else "none"))
    return 0


def cmd_set_level(root: Path, today: dt.date, args: argparse.Namespace) -> int:
    course = Course(root, args.course)
    course.require_valid()
    row = course.topic(args.topic)
    if not (LEVEL_MIN <= args.level <= LEVEL_MAX):
        raise CourseError(f"level {args.level}: {LEVEL_MIN}-{LEVEL_MAX} expected")
    old = course.t(row, "support")
    course.tset(row, "support", str(args.level))
    note = clean_cell(f"{old}->{args.level}: {args.note}" if args.note else f"{old}->{args.level}")
    course.entries.append([today.isoformat(), args.topic, "level", NONE, NONE, old, NONE, NONE, note])
    course.save()
    print(f"support of {args.topic}: {old} -> {args.level}")
    return 0


def cmd_check(root: Path, cid: str) -> int:
    course = Course(root, cid)
    findings = course.validate()
    if findings:
        for item in findings:
            print(f"  - {item}")
        print(f"FAIL: {len(findings)} errors")
        return 1
    print(f"OK: course {cid} is valid (program: {course.program})")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Course state for the teacher skill")
    ap.add_argument("--root", default=".", help="folder that holds courses/ (the current directory by default)")
    ap.add_argument("--today", help="a YYYY-MM-DD date instead of today (for tests)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for name in ("new", "approve", "check"):
        sub.add_parser(name).add_argument("course")
    st = sub.add_parser("status")
    st.add_argument("course")
    st.add_argument("--topic")
    lg = sub.add_parser("log")
    lg.add_argument("course")
    lg.add_argument("topic", help="topic id; '-' for weekly and summary")
    lg.add_argument("--kind", required=True, choices=LOG_KINDS)
    lg.add_argument("--result", choices=RESULTS)
    lg.add_argument("--assist", dest="help_", metavar="self|hint:N|solution")
    lg.add_argument("--conf-before")
    lg.add_argument("--conf-after")
    lg.add_argument("--note")
    sl = sub.add_parser("set-level")
    sl.add_argument("course")
    sl.add_argument("topic")
    sl.add_argument("level", type=int)
    sl.add_argument("--note")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    try:
        today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    except ValueError:
        print(f"ERROR: --today {args.today!r} is not a YYYY-MM-DD date", file=sys.stderr)
        return 1
    try:
        if args.cmd == "list":
            return cmd_list(root, today)
        if args.cmd == "new":
            return cmd_new(root, args.course)
        if args.cmd == "approve":
            return cmd_approve(root, args.course)
        if args.cmd == "status":
            return cmd_status(root, args.course, today, args.topic)
        if args.cmd == "check":
            return cmd_check(root, args.course)
        if args.cmd == "log":
            return cmd_log(root, today, args)
        if args.cmd == "set-level":
            return cmd_set_level(root, today, args)
    except CourseError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
