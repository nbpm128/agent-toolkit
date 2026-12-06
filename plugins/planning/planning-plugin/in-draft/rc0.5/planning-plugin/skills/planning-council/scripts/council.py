#!/usr/bin/env python3
"""Run a council of agents over one step of a planning plan.

The skill's only executable. Subcommands:

    council.py open <plan-dir> <stage> [--roles a,b,c] [--rounds N] [--findings N]   scaffold a session
    council.py round <session-dir>                                   scaffold the next round
    council.py votes <session-dir>                                   who chose what
    council.py close <session-dir>                                   closed, if it checks out
    council.py status <plan-dir>                                     every session and its state
    council.py check <plan-dir>                                      read-only; exit 1 if wrong
    council.py report <plan-dir>                                     rewrite out/autonomous-run.md

A session is a folder, `<plan-dir>/council/NN-<stage>/`: `brief.md` (the questions and their
options, written by the moderator), `round-N/<role>.md` (one position per role per round,
written by that role's agent) and `result.md` (the votes, generated, and the resolutions,
written by the moderator). planning's plan.py reads only `plan-*` and `task_*` folders,
so `council/` never disturbs its checks.

`votes` exists so agreement is counted, not judged: a question is settled by the council only
when every role chose the same option in the latest round and nobody listed a gap, or — at an
auto step without disagreed in council.stops — by the option most roles chose after the last
round, never when there is no majority. Everything else goes to the user.

Exit codes of `votes`: 0 every question agreed, 3 disagreements remain and a round is left,
4 disagreements remain and no round is left (a next line per disagreed question says whether a
majority settles it, no-majority or an escalation), 1 the session is malformed. 2 is left to
argparse, which uses it for a mistyped call.

Standard library only.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import re
import subprocess
import sys
from pathlib import Path

# --------------------------------------------------------------------------- constants

DEFAULT_ROLES = ["architect", "skeptic", "implementer"]
DEFAULT_ROUNDS = 3
# The stages, written once. A document stage — research, spec-<capability> (the planning skill's
# CAPABILITY_RE, its / written .), design-NNN (the NNN of design/NNN-<slug>.md),
# conventions-<area> (the planning skill's SLUG_RE, planlib/names.py) or plan — may carry the decision-point
# suffix -gate; a task stage task_<id>, in any spelling plan.py writes (task_3, task_003, task_1.2),
# may carry -menu, -split, -cold-read, -review or -findings; accept-<scope>-review is the final
# review's decision point. A trailing -gate is always the gate suffix.
TASK_NUM = r"\d+(?:\.\d+)*"  # the same as planlib/names.py TASK_NUM
STAGE_PATTERN = (
    r"(?:research|spec-[a-z0-9][a-z0-9-]*(?:\.[a-z0-9][a-z0-9-]*)*|design-[0-9]{3}|conventions-[a-z0-9][a-z0-9-]*|plan)(?:-gate)?"
    r"|task_" + TASK_NUM + r"(?:-(?:menu|split|cold-read|review|findings))?"
    r"|accept-(?:all|task_" + TASK_NUM + r"(?:-task_" + TASK_NUM + r")?)-review"
)
TASK_SUFFIXES = ("menu", "split", "cold-read", "review", "findings")  # the decision points of a task stage
STAGE_RE = re.compile(rf"^({STAGE_PATTERN})$")
SESSION_RE = re.compile(rf"^([0-9]{{2}})-({STAGE_PATTERN})$")
NUMBERED_RE = re.compile(r"^([0-9]{2})-")  # any NN- folder in council/, a session or not
ROUND_RE = re.compile(r"^round-([0-9]+)$")
ROLE_RE = re.compile(r"^[a-z][a-z0-9-]*$")
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}  # Windows device names

QUESTION_RE = re.compile(r"^\*\*(Q\d+)\b")
OPTION_RE = re.compile(r"^- ([A-Z])\b")
NEW_OPTION_RE = re.compile(r"^- (Q\d+) ([A-Z])\b")
CHOICE_RE = re.compile(r"^[A-Z]$")
MAJORITY_SOURCE_RE = re.compile(r"council majority round ([0-9]+)")  # a Resolutions source; check_session holds it
# A decision recorded in the plan: a task's Progress Log, a document's Revision Log row joined as
# `- <Change>; <Why>`, or an acceptance file's Final review.
DECIDED_PATTERN = (  # the same as planlib/names.py DECIDED_RE (decision 003)
    r'^- Decided: (?P<point>[a-z-]+(?: [a-z0-9_.-]+)?) — (?P<option>[a-z-]+); by '
    r'(?:user (?P<date>\d{4}-\d{2}-\d{2}) — "(?P<words>[^"]+)"'
    r'|(?P<agents>[a-z0-9-]+(?:, [a-z0-9-]+)*); (?P<session>council/\d{2}-[^ ]+)(?: \(majority, round (?P<round>\d+)\))?)$'
)
DECIDED_RE = re.compile(DECIDED_PATTERN)
REPORT = Path("out") / "autonomous-run.md"

POSITIONS = "Positions"
NEW_OPTIONS = "New options"
NEW_QUESTIONS = "New questions"
GAPS = "Gaps"
RESOLUTIONS = "Resolutions"
MODERATOR_NOTES = "Moderator notes"
MODERATOR_ACTIONS = "Moderator actions"
FORCED_LOG = "forced.txt"  # one `round N` line per round scaffolded with --force past the guard
EMPTY = {"", "none.", "none", "—", "-"}

PLACEHOLDER = "{{"
BEGIN = "<!-- BEGIN GENERATED: votes -->"
END = "<!-- END GENERATED -->"
SESSION_STATUSES = ["open", "closed"]

SKILL = Path(__file__).resolve().parent.parent
ASSETS = SKILL / "assets"
AGENTS = SKILL / "agents"
PLAN_PY = SKILL.parent / "planning" / "scripts" / "plan.py"
ROLES_DIR = SKILL.parent.parent / "agents"


def role_file(role: str) -> Path:
    """The plugin agent file that holds a council role's stance."""
    return ROLES_DIR / f"council-{role}.agent.md"


def canonical_task(stage: str) -> str:
    """A task stage with each number of its task ids written without leading zeros, its suffix
    kept: task_003-menu → task_3-menu, task_1.02 → task_1.2. The ids inside an accept-…-review
    stage too. Any other stage is returned as it is."""
    if not (stage.startswith("task_") or stage.startswith("accept-")):
        return stage
    return re.sub(
        r"task_(" + TASK_NUM + r")",
        lambda m: "task_" + ".".join(str(int(n)) for n in m.group(1).split(".")),
        stage,
    )


def point_kind(stage: str) -> str | None:
    """The decision point a stage names — gate, menu, split, cold-read, review, findings or
    accept-review — or None for a stage without a suffix, whose questions the moderator writes."""
    if stage.startswith("accept-"):
        return "accept-review"
    if stage.startswith("task_"):
        return next((s for s in TASK_SUFFIXES if stage.endswith("-" + s)), None)
    return "gate" if stage.endswith("-gate") else None


def stage_base(stage: str) -> str:
    """The stage without its decision-point suffix: task_3-menu → task_3, plan-gate → plan. An
    accept-…-review stage is its own base."""
    kind = point_kind(stage)
    if kind is None or kind == "accept-review":
        return stage
    return stage[: -len(kind) - 1]


def stage_step(stage: str) -> str:
    """The planning step whose council argues a stage: research, spec, design, conventions or plan for a
    document stage and its gate; tasks for a task stage and its menu, split and cold read; review
    for its review and findings; accept for the final review."""
    kind = point_kind(stage)
    if kind == "accept-review":
        return "accept"
    base = stage_base(stage)
    if base.startswith("task_"):
        return "review" if kind in ("review", "findings") else "tasks"
    for prefix, step in (("spec-", "spec"), ("design-", "design"), ("conventions-", "conventions")):
        if base.startswith(prefix):
            return step
    return base


def load_plan(plan_dir: Path):
    """planlib's Plan of the plan folder, or None when the planning skill is not beside this one."""
    scripts = str(PLAN_PY.parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    try:
        from planlib.model import Plan
    except ImportError:
        return None
    return Plan(plan_dir)


def policy_settings(plan_dir: Path, stage: str) -> tuple[object, object, object]:
    """(roles, rounds, model) of the council for a stage, as the planning skill reads them. The roles
    and rounds are the council of the stage's step (`stage_step`): a task's own `council:` group at
    a task stage, else the step's map in `council.steps`, else the group's `council.roles` and
    `council.rounds`, else the defaults; the model is `council.model`, a task's own first. They
    are unchecked: open checks them. Without the planning skill beside this one, the defaults."""
    plan = load_plan(plan_dir)
    if plan is None:
        return DEFAULT_ROLES, DEFAULT_ROUNDS, "inherit"
    base = stage_base(stage)
    task = plan.task(base) if base.startswith("task_") else None
    roles, rounds = plan.council_for(stage_step(stage), task)
    return roles, rounds, plan.setting("council.model", task)


# --------------------------------------------------------------------------- decision points

POINT_WHY = "A decision point of an auto step: the council decides it, and the moderator writes no option."
POINT_NOT_TO_DECIDE = (
    "The plan's goal (research question 1); every decision already written as a - Decided: line or "
    "an approved document; go-ahead steps (plan.py help run lists them)."
)


def stage_document(base: str) -> str:
    """The document a document stage's gate decides on, as the brief names it."""
    if base.startswith("design-"):
        return f"design/{base[len('design-'):]}-*.md"
    if base.startswith("conventions-"):
        return f"conventions/{base[len('conventions-'):]}.md"
    if base.startswith("spec-"):
        return f"spec/{base[len('spec-'):].replace('.', '/')}/spec.md"
    return f"{base}.md"


def point_blocks(stage: str, reviewers: list[str], findings: int | None, third_round: bool) -> list[tuple[str, list[str]]]:
    """Each question of a decision-point stage as (its title, its option lines `- X word — …`),
    in order; [] for a stage without a suffix."""
    kind = point_kind(stage)
    tid = stage_base(stage).removeprefix("task_")
    if kind == "gate":
        return [(f"the gate of {stage_document(stage_base(stage))}", [
            "- A approve — plan.py approve runs and the next document or step starts",
            "- B amend — the document changes as the Content of the roles that chose it says, and the gate comes again",
            "- C continue — another research and council round on the document, then the gate again",
        ])]
    if kind == "menu":
        return [(f"the written task {tid}", [
            "- A run — the task starts now",
            "- B amend — the task changes as the Content says, and the menu comes again",
            "- C drop — the plan goes on without it",
            "- D split — the task is divided, and a split session decides how",
        ])]
    if kind == "split":
        return [(f"how to split {tid}", [
            "- A tasks — the task becomes parts, each <slug>=REQ-NNN[,REQ-NNN] as the Content gives them",
            "- B plan — a plan inside the task's folder, and research starts there",
        ])]
    if kind == "cold-read":
        return [(f"the cold read of {tid}", [
            "- A read — planning-task-cold-reader reads the handoff before the task runs",
            "- B skip — the task runs without a cold read",
        ])]
    if kind == "review":
        return [(f"review by {r}", [f"- A review — {r} reviews the change", f"- B skip — {r} does not"]) for r in reviewers]
    if kind == "accept-review":
        return [(f"final review by {r}", [f"- A review — {r} takes part in the final review", "- B skip — it does not"]) for r in reviewers]
    if kind == "findings":
        blocks = []
        for n in range(1, (findings or 0) + 1):
            options = [
                f"- A fix — finding {n} is fixed as the Content says and the proofs run again",
                f"- B record — finding {n} goes into the Review line as deferred",
            ]
            if third_round:
                options += [
                    "- C split — the task is divided into smaller ones",
                    f"- D reopen — the document finding {n} argues with is reopened",
                ]
            blocks.append((f"finding {n}", options))
        return blocks
    return []


def point_questions(stage: str, reviewers: list[str], findings: int | None, third_round: bool) -> str | None:
    """The `## Questions` body `open` writes for a decision-point stage, or None for a stage
    without a suffix."""
    if point_kind(stage) is None:
        return None
    blocks = point_blocks(stage, reviewers, findings, third_round)
    return "\n\n".join(
        f"**Q{n} — {title}**\n{POINT_WHY}\n\n" + "\n".join(options) for n, (title, options) in enumerate(blocks, 1)
    )


# --------------------------------------------------------------------------- parsing


def parse_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("\n---", 1)
    if len(parts) < 2:
        return {}, text
    meta = {}
    for line in parts[0].splitlines()[1:]:
        line = line.split(" #", 1)[0].rstrip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            meta[key.strip()] = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        else:
            meta[key.strip()] = value
    return meta, parts[1].split("\n", 1)[1] if "\n" in parts[1] else ""


def set_field(text: str, key: str, value: str) -> str:
    return re.sub(rf"^({key}:[ \t]*)[^\s#]*", lambda m: m.group(1) + value, text, count=1, flags=re.M)


def section(body: str, title: str) -> str:
    """Text under `## <title>` up to the next `## `; empty when the heading is missing."""
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", body, flags=re.M | re.S)
    return m.group(1) if m else ""


def unfilled(text: str) -> bool:
    """A template slot is left, outside HTML comments, fenced blocks and `code spans` (where a
    role may quote one)."""
    text = re.sub(r"^```.*?^```", "", strip_comments(text), flags=re.M | re.S)
    return PLACEHOLDER in re.sub(r"`[^`\n]*`", "", text)


def strip_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def lines_of(text: str) -> list[str]:
    """Meaningful lines of a section: no comments, no blanks, no `None.`."""
    return [ln.strip() for ln in strip_comments(text).splitlines() if ln.strip().lower() not in EMPTY]


def table_rows(text: str) -> list[list[str]]:
    rows = []
    for ln in strip_comments(text).splitlines():
        ln = ln.strip()
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return rows[1:]  # drop the header row


def today() -> str:
    return _dt.date.today().isoformat()


def fill(template: str, **values) -> str:
    text = (ASSETS / template).read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def role_problems(roles) -> list[str]:
    """What is wrong with a list of roles: each names a file `round-N/<role>.md`, so it must be
    kebab-case (no `/`, `..` or newline) and not a Windows device name, appear once, and a council
    has two roles or more. A role without an agent file is allowed: its stance goes into the brief."""
    if not isinstance(roles, list):
        return [f"roles is {roles!r}; write it as a list, [architect, skeptic, ...]"]
    out = [f"role {r!r} is not kebab-case" for r in roles if not (isinstance(r, str) and ROLE_RE.fullmatch(r))]
    out += [f"role {r!r} is a reserved file name" for r in roles if isinstance(r, str) and r in RESERVED]
    out += [f"role {r!r} appears twice" for r in sorted({r for r in roles if isinstance(r, str) and roles.count(r) > 1})]
    if len(roles) < 2:
        out.append(f"need two or more roles, got {len(roles)}")
    return out


def _fail(msg: str) -> int:
    print(f"error: {msg}", file=sys.stderr)
    return 1


# --------------------------------------------------------------------------- model


class Brief:
    def __init__(self, path: Path):
        self.path = path
        self.meta, self.body = parse_frontmatter(path.read_text(encoding="utf-8")) if path.exists() else ({}, "")
        self.questions: dict[str, set[str]] = {}
        self.titles: dict[str, str] = {}  # question id → its title, the text after `**Qn — `
        self.option_lines: dict[str, list[str]] = {}  # question id → its `- X …` lines, in order
        current = None
        for ln in section(self.body, "Questions").splitlines():
            ln = ln.strip()
            q = QUESTION_RE.match(ln)
            if q:
                current = q.group(1)
                self.questions[current] = set()
                self.titles[current] = re.sub(rf"^\*\*{current}\s*—\s*", "", ln).removesuffix("**").strip()
                self.option_lines[current] = []
                continue
            o = OPTION_RE.match(ln)
            if o and current:
                self.questions[current].add(o.group(1))
                self.option_lines[current].append(ln)

    @property
    def raw_roles(self):
        """The roles as the brief's frontmatter holds them, unchecked."""
        return self.meta.get("roles") or DEFAULT_ROLES

    @property
    def roles(self) -> list[str]:
        """The roles, or none while they have a problem: each one becomes a file path."""
        raw = self.raw_roles
        return [] if role_problems(raw) else raw

    @property
    def rounds(self) -> int:
        try:
            return int(self.meta.get("rounds", DEFAULT_ROUNDS))
        except ValueError:
            return DEFAULT_ROUNDS


class Position:
    def __init__(self, path: Path):
        self.path = path
        self.role = path.stem
        text = path.read_text(encoding="utf-8")
        self.meta, self.body = parse_frontmatter(text)
        self.filled = not unfilled(text)
        self.choices: dict[str, tuple[str, str, str]] = {}
        for cells in table_rows(section(self.body, POSITIONS)):
            if len(cells) >= 4 and QUESTION_RE.match(f"**{cells[0]}"):
                self.choices[cells[0]] = (cells[1], cells[2], cells[3])
        self.new_options = [m.groups() for ln in lines_of(section(self.body, NEW_OPTIONS)) if (m := NEW_OPTION_RE.match(ln))]
        self.new_questions = lines_of(section(self.body, NEW_QUESTIONS))
        self.gaps = lines_of(section(self.body, GAPS))


class Session:
    def __init__(self, folder: Path):
        self.dir = folder
        m = SESSION_RE.fullmatch(folder.name)
        self.stage = m.group(2) if m else folder.name
        self.brief = Brief(folder / "brief.md")
        self.result_path = folder / "result.md"
        self.round_dirs = sorted(
            (d for d in folder.iterdir() if d.is_dir() and ROUND_RE.fullmatch(d.name)),
            key=lambda d: int(ROUND_RE.fullmatch(d.name).group(1)),
        )

    @property
    def round_no(self) -> int:
        return len(self.round_dirs)

    def positions(self, rd: Path) -> list[Position]:
        return [Position(rd / f"{role}.md") for role in self.brief.roles if (rd / f"{role}.md").exists()]

    def missing(self, rd: Path) -> list[str]:
        out = []
        for role in self.brief.roles:
            p = rd / f"{role}.md"
            if not p.exists() or unfilled(p.read_text(encoding="utf-8")):
                out.append(role)
        return out

    @property
    def result_meta(self) -> dict:
        if not self.result_path.exists():
            return {}
        return parse_frontmatter(self.result_path.read_text(encoding="utf-8"))[0]

    def state(self) -> str:
        if self.result_meta.get("status") == "closed":
            return "closed"
        if not self.round_dirs:
            return "brief" if unfilled(self.brief.path.read_text(encoding="utf-8")) else "ready for round 1"
        last = self.round_dirs[-1]
        missing = self.missing(last)
        if missing:
            return f"round {self.round_no}/{self.brief.rounds} — waiting on {', '.join(missing)}"
        return f"round {self.round_no}/{self.brief.rounds} complete — votes"

    def votes(self) -> tuple[list[tuple[str, str, dict]], list[str]]:
        """Per question: (id, outcome, {role: (choice, confidence, argument)}); plus gap items."""
        last = self.round_dirs[-1]
        positions = self.positions(last)
        rows = []
        for q in self.brief.questions:
            by_role = {p.role: p.choices.get(q, ("—", "—", "no position")) for p in positions}
            picks = {c for c, _, _ in by_role.values()}
            # Only an option of the brief can be agreed: two roles may give different new
            # options the same letter, so a new option counts once the moderator adds it.
            if len(picks) == 1 and next(iter(picks)) in self.brief.questions[q]:
                outcome = f"agreed {next(iter(picks))}"
            else:
                outcome = "disagreed"
            rows.append((q, outcome, by_role))
        gaps = [f"{p.role}: {item}" for p in positions for item in p.gaps]
        return rows, gaps


def sessions(plan_dir: Path) -> list[Session]:
    root = plan_dir / "council"
    if not root.is_dir():
        return []
    return [Session(d) for d in sorted(root.iterdir()) if d.is_dir() and SESSION_RE.fullmatch(d.name)]


def stray_folders(plan_dir: Path) -> list[Path]:
    """Folders in council/ that are not a session NN-<stage>, such as one from a stage that no longer
    exists (NN-design): sessions() skips them, so check names them."""
    root = plan_dir / "council"
    if not root.is_dir():
        return []
    return [d for d in sorted(root.iterdir()) if d.is_dir() and not SESSION_RE.fullmatch(d.name)]


# --------------------------------------------------------------------------- majority


def last_votes(s: Session, q: str) -> dict[str, list[str]]:
    """The last round's choices on a question: option letter → the roles that chose it."""
    votes: dict[str, list[str]] = {}
    for p in s.positions(s.round_dirs[-1]) if s.round_dirs else []:
        if q in p.choices:
            votes.setdefault(p.choices[q][0], []).append(p.role)
    return votes


def majority(s: Session, q: str) -> tuple[str | None, bool]:
    """The option letter more roles chose than any other in the last round, and whether two or
    more options have most votes, so there is no majority (with two roles, any disagreement is no
    majority). (None, False) when the
    option ahead is not one of the brief's, or nobody chose."""
    votes = last_votes(s, q)
    if not votes:
        return None, False
    most = max(len(roles) for roles in votes.values())
    ahead = [letter for letter, roles in votes.items() if len(roles) == most]
    if len(ahead) > 1:
        return None, True
    return (ahead[0], False) if ahead[0] in s.brief.questions.get(q, set()) else (None, False)


def auto_without_disagreed(s: Session) -> bool | None:
    """Whether the session's step is `auto` under the plan's policy, with `disagreed` not in
    `council.stops` — the only place a majority may settle a question the roles disagreed on. None
    when the planning
    skill is not beside this one to read the policy."""
    plan = load_plan(s.dir.parent.parent)
    if plan is None:
        return None
    base = stage_base(s.stage)
    task = plan.task(base) if base.startswith("task_") else None
    return plan.step_mode(stage_step(s.stage), task) == "auto" and "disagreed" not in plan.stops


def majority_problems(s: Session, q: str, n: int, decision: str, dissent: str, disagreed: bool) -> list[str]:
    """What keeps a Resolutions row with source `council majority round <n>` from standing; empty
    when it stands: the last round, an auto step without disagreed in the stops, a question the roles
    disagreed on with one option ahead, the Decision cell starting with its letter, and Dissent naming every role
    that chose another option."""
    head = f"{s.dir.name}/result.md: {q} source council majority round {n}"
    out = []
    if not (s.round_dirs and s.round_no == s.brief.rounds and n == s.round_no):
        out.append(f"{head} is not the last round")
    auto = auto_without_disagreed(s)
    if auto is None:
        out.append(f"{head} needs the planning skill beside the council to read the policy")
    elif not auto:
        out.append(f"{head} needs an auto step without disagreed in council.stops")
    if not disagreed:
        out.append(f"{head} but {q} was agreed in the last round; its source is council round {s.round_no}")
        return out
    letter, no_majority = majority(s, q)
    if no_majority:
        out.append(f"{head} but no option has most votes (no-majority); only the user can settle it")
    elif letter is None:
        out.append(f"{head} but no option of the brief has most votes; only the user can settle it")
    else:
        if not re.match(rf"{letter}\b", decision):
            out.append(f"{head} but the majority chose {letter}")
        others = [r for l, roles in last_votes(s, q).items() if l != letter for r in roles]
        # the role as a word of its own: architect, or the agent id council-architect
        unnamed = [r for r in others if not re.search(rf"(?<![a-z0-9]){re.escape(r)}(?![a-z0-9])", dissent)]
        if unnamed:
            out.append(f"{head} but ## Dissent does not name {', '.join(unnamed)}")
    return out


# --------------------------------------------------------------------------- commands


def cmd_open(args) -> int:
    plan_dir = Path(args.plan_dir)
    if not (plan_dir / "policy.md").exists():
        return _fail(f"{plan_dir.as_posix()} is not a plan folder (no policy.md); run the planning skill's plan.py new first")
    if not STAGE_RE.fullmatch(args.stage):
        return _fail(
            "stage must be research, spec-<capability>, design-NNN, conventions-<area>, plan, task_<id> (task_3, task_003, task_1.2), "
            "accept-<scope>-review, or a document or task stage with its decision-point suffix "
            f"(see council.py open --help), got {args.stage!r}"
        )
    stage = canonical_task(args.stage)
    base, kind = stage_base(stage), point_kind(stage)
    if base.startswith("design-"):
        nnn = base[len("design-"):]
        if not any(p.is_file() for p in (plan_dir / "design").glob(f"{nnn}-*.md")):
            return _fail(f"no design/{nnn}-*.md yet; run plan.py design first")
    if base == "conventions":
        return _fail("conventions-gate names no conventions area: a conventions stage is conventions-<area>, its gate conventions-<area>-gate")
    if base.startswith("conventions-"):
        area = base[len("conventions-"):]
        if not (plan_dir / "conventions" / f"{area}.md").is_file():
            return _fail(f"no conventions/{area}.md yet; run plan.py conventions first")
    if base == "spec":
        return _fail("spec-gate names no capability: a spec stage is spec-<capability>, a / of the capability written ., its gate spec-<capability>-gate")
    if base.startswith("spec-"):
        capability = base[len("spec-"):].replace(".", "/")
        if not (plan_dir / "spec" / capability / "spec.md").is_file():
            return _fail(f"no spec/{capability}/spec.md yet; run plan.py spec first")
    if base == "plan" and not (plan_dir / "plan.md").exists():
        return _fail("no plan.md yet; run plan.py plan first")
    plan = load_plan(plan_dir)
    task, task_md = None, None
    if base.startswith("task_"):
        task_md = task_file(plan_dir, base)
        if plan is not None:
            task = plan.task(base)
        if task_md is None:
            return _fail(f"{base} is not written; the council reviews a draft on disk (plan.py task ... --row {base})")
        if plan is not None and task is None and kind in ("review", "findings"):
            # Its review set and its rounds are the task's: a fallback to the plan's would decide on the wrong ones.
            return _fail(f"{base}: the planning skill finds no such task in {plan_dir.as_posix()}; its review set and rounds come from it")
    if kind == "findings":
        if args.findings is None or args.findings < 1:
            return _fail("-findings needs --findings N: how many findings the reviewers ranked")
    elif args.findings is not None:
        return _fail("--findings is only for a task_<id>-findings stage")
    reviewers: list[str] = []
    if kind in ("review", "accept-review"):
        if plan is None:
            return _fail(f"{stage} needs the planning skill beside the council: the reviewers come from its Plan")
        reviewers = list(plan.review_set(task) if kind == "review" else plan.reviewers)
        if not reviewers:
            return _fail("no reviewers in the review set; nothing to decide")
    third_round = False
    if kind == "findings":
        if plan is not None:
            from planlib import names as plan_names

            third_round = len(task.entries(plan_names.REVIEW_SET_LINE)) >= plan_names.REVIEW_ROUNDS_NOTE
        else:
            lines = task_md.read_text(encoding="utf-8").splitlines()
            third_round = sum(1 for ln in lines if ln.startswith("- Review set:")) >= 3
    policy_roles, policy_rounds, _ = policy_settings(plan_dir, stage)
    if args.roles:
        roles, where = [r.strip() for r in args.roles.split(",") if r.strip()], "roles"
    else:
        roles, where = policy_roles, "roles (policy.md council.roles)"
    if problems := role_problems(roles):
        return _fail(f"{where}: " + "; ".join(problems))
    rounds = args.rounds if args.rounds is not None else policy_rounds
    if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 1:
        return _fail(f"rounds is {rounds!r}; write a positive number (council.rounds in policy.md, or --rounds)")
    unknown = [r for r in roles if not role_file(r).exists()]
    if unknown:
        print(f"warning: no agents/council-<role>.agent.md in the plugin for {', '.join(unknown)}; write its stance into the brief's Roles section")
    for s in sessions(plan_dir):
        if canonical_task(s.stage) == stage and s.result_meta.get("status") != "closed":
            return _fail(f"{s.dir.as_posix()} is still open for {stage}; close it before opening another")
    root = plan_dir / "council"
    taken = [int(m.group(1)) for d in (root.iterdir() if root.is_dir() else []) if d.is_dir() and (m := NUMBERED_RE.match(d.name))]
    nn = max(taken, default=0) + 1
    folder = root / f"{nn:02d}-{stage}"
    folder.mkdir(parents=True)
    brief = fill("brief.template.md", stage=stage, roles=", ".join(roles), rounds=str(rounds), date=today())
    questions = point_questions(stage, reviewers, args.findings, third_round)
    if questions is not None:
        # A decision point's questions and options are the script's; the moderator fills Context.
        brief, n = re.subn(r"^\*\*Q1 —.*?^- B [^\n]*$", lambda _: questions, brief, count=1, flags=re.M | re.S)
        if n != 1:
            return _fail("assets/brief.template.md changed its Questions block; update council.py open")
        brief = brief.replace("{{not to decide}}", POINT_NOT_TO_DECIDE)
    (folder / "brief.md").write_text(brief, encoding="utf-8")
    print(f"open: {folder.as_posix()}/brief.md — fill it, then: council.py round {folder.as_posix()}")
    return 0


def task_file(plan_dir: Path, base: str) -> Path | None:
    """The task.md of a task stage's base, found by its folder `tasks/task_<id>_<slug>/` whose id
    is canonically the base's: task_001_x answers task_1. None when it is not written."""
    folder = plan_dir / "tasks"
    for d in sorted(folder.iterdir()) if folder.is_dir() else []:
        tid, sep, _ = d.name.removeprefix("task_").partition("_")
        if d.name.startswith("task_") and sep and re.fullmatch(TASK_NUM, tid) and canonical_task(f"task_{tid}") == base:
            if (d / "task.md").is_file():
                return d / "task.md"
    return None


def cmd_round(args) -> int:
    s = Session(Path(args.session_dir))
    if not s.brief.path.exists():
        return _fail(f"no brief.md in {s.dir.as_posix()}")
    if s.result_meta.get("status") == "closed":
        return _fail("session is closed")
    if unfilled(s.brief.path.read_text(encoding="utf-8")):
        return _fail("brief.md still has {{placeholders}}")
    if problems := role_problems(s.brief.raw_roles):
        return _fail("brief.md roles: " + "; ".join(problems))
    if not s.brief.questions:
        return _fail("brief.md has no **Qn — ...** question under ## Questions")
    empty = [q for q, opts in s.brief.questions.items() if len(opts) < 2]
    if empty:
        return _fail(f"every question needs two or more options: {', '.join(empty)}")
    if s.round_dirs:
        last = s.round_dirs[-1]
        missing = s.missing(last)
        if missing:
            return _fail(f"{last.name} is not complete: {', '.join(missing)}")
        unadded = []
        for p in s.positions(last):
            for q, letter in p.new_options:
                if letter not in s.brief.questions.get(q, set()):
                    unadded.append(f"{p.role} proposed {q} {letter}")
            if p.new_questions:
                unadded.append(f"{p.role} raised {len(p.new_questions)} new question(s)")
        # A free-text question cannot be matched to the brief, so the moderator acknowledges the
        # round's new options and questions with a `Round N → N+1:` block in Moderator notes.
        n_last = s.round_no
        notes = section(s.brief.body, MODERATOR_NOTES)
        acknowledged = re.search(rf"^\s*Round {n_last}\s*(→|->)\s*{n_last + 1}\s*:", notes, flags=re.M)
        if unadded and not acknowledged:
            if not args.force:
                print("Before the next round, put into brief.md or reject, and say which in a")
                print(f"'Round {n_last} → {n_last + 1}:' block under its Moderator notes:")
                for u in unadded:
                    print(f"  - {u}")
                print("then rerun; --force skips this and is recorded for Moderator actions.")
                return 1
            with (s.dir / FORCED_LOG).open("a", encoding="utf-8") as log:
                log.write(f"round {n_last + 1}\n")
    n = s.round_no + 1
    if n > s.brief.rounds:
        return _fail(f"all {s.brief.rounds} rounds used; count the votes and escalate the disagreements to the user")
    rd = s.dir / f"round-{n}"
    rd.mkdir()
    for role in s.brief.roles:
        (rd / f"{role}.md").write_text(fill("position.template.md", role=role, round=str(n)), encoding="utf-8")
    # The implementer reads the handoff at a task's own stage only; a decision point's options are fixed.
    task_base = canonical_task(s.stage)
    task_stage = task_base.startswith("task_") and point_kind(task_base) is None
    plan_dir = s.dir.parent.parent
    model = str(policy_settings(plan_dir, s.stage)[2])
    print(f"round {n}/{s.brief.rounds}: {rd.as_posix()}")
    print("Spawn one agent per role, all in one message. Each gets this prompt:\n")
    for role in s.brief.roles:
        stance = role_file(role)
        print(f"--- {role} ---")
        print(f"You are the {role} on a planning council. Read {(AGENTS / '_common.md').as_posix()} and "
              + (f"{stance.as_posix()}" if stance.exists() else "the Roles section of the brief")
              + " and follow them.")
        if task_stage and role == "implementer":
            print(f"First, before reading anything else, run: python {PLAN_PY.as_posix()} handoff "
                  f"{plan_dir.as_posix()} {task_base} — and fill ## Gaps from that output alone.")
        print(f"Brief: {s.brief.path.as_posix()}")
        if n > 1:
            print(f"Previous rounds: {', '.join(d.as_posix() for d in s.round_dirs)}")
        print(f"Write only: {(rd / (role + '.md')).as_posix()}")
        if model != "inherit":
            print(f"Run it on model: {model}.")
        print()
    return 0


def render_votes(s: Session) -> str:
    rows, gaps = s.votes()
    roles = s.brief.roles
    out = [BEGIN, f"Round {s.round_no}/{s.brief.rounds}, {today()}.", ""]
    out.append("| Q | Outcome | " + " | ".join(roles) + " |")
    out.append("|---|---|" + "---|" * len(roles))
    for q, outcome, by_role in rows:
        cells = [f"{by_role.get(r, ('—', '—', ''))[0]} ({by_role.get(r, ('—', '—', ''))[1]})" for r in roles]
        out.append(f"| {q} | {outcome} | " + " | ".join(cells) + " |")
    out.append("")
    out.append("Gaps: " + ("none." if not gaps else ""))
    out.extend(f"- {i}" for i in gaps)
    out.append(END)
    return "\n".join(out)


def cmd_votes(args) -> int:
    s = Session(Path(args.session_dir))
    if not s.round_dirs:
        return _fail("no round yet")
    if problems := role_problems(s.brief.raw_roles):
        return _fail("brief.md roles: " + "; ".join(problems))
    missing = s.missing(s.round_dirs[-1])
    if missing:
        return _fail(f"{s.round_dirs[-1].name} is not complete: {', '.join(missing)}")
    # A choice outside the brief would count as agreement here while check refuses it; the
    # votes must never settle what check would reject.
    bad = [p for p in check_session(s) if f"/{s.round_dirs[-1].name}/" in p]
    if bad:
        return _fail("the latest round has positions the votes cannot count:\n  - " + "\n  - ".join(bad))
    rows, gaps = s.votes()
    block = render_votes(s)
    if s.result_path.exists():
        text = s.result_path.read_text(encoding="utf-8")
        text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda _: block, text, flags=re.S)
    else:
        text = fill("result.template.md", stage=s.stage, date=today()).replace("{{votes}}", block)
    s.result_path.write_text(text, encoding="utf-8")
    print(block.replace(BEGIN, "").replace(END, "").strip())
    disagreed = [q for q, o, _ in rows if o == "disagreed"]
    print()
    if not disagreed and not gaps:
        print("next: every question agreed — write the resolutions (source: council) into result.md and the plan's artifacts")
        return 0
    if s.round_no < s.brief.rounds:
        print(f"next: council.py round {s.dir.as_posix()} — open: {', '.join(disagreed) or 'gap items'}")
        return 3
    auto = auto_without_disagreed(s) if disagreed else None
    for q in disagreed:
        letter, no_majority = majority(s, q)
        votes = last_votes(s, q)
        if no_majority:
            most = max(len(roles) for roles in votes.values())
            print(f"next: {q} — no-majority between {', '.join(sorted(l for l, roles in votes.items() if len(roles) == most))}: the user decides")
        elif auto and letter is not None:
            n, m = len(votes[letter]), sum(len(roles) for roles in votes.values())
            print(f"next: {q} — majority {letter} ({n} of {m}): settle it with source council majority round {s.round_no} and name the others in ## Dissent")
        else:
            print(f"next: {q} — escalate to the user")
    if gaps:
        print("next: escalate to the user — the gap items")
    return 4


def cmd_status(args) -> int:
    plan_dir = Path(args.plan_dir)
    ss = sessions(plan_dir)
    stray = stray_folders(plan_dir)
    width = max([len(s.dir.name) for s in ss] + [len(d.name) for d in stray], default=0)
    if not ss:
        print("council: no sessions")
    for s in ss:
        print(f"{s.dir.name:<{width}}  {s.state()}")
    for d in stray:
        print(f"{d.name:<{width}}  not a session (council.py check)")
    return 0


def point_problems(s: Session) -> list[str]:
    """A decision-point session whose brief's options are not the ones `open` writes, and every
    option a position adds to it: a decision point's options are fixed. Empty for a stage without
    a suffix. The reviewers of a review question are read from its title, the number of findings
    from the questions, and the third round from a C option."""
    stage = canonical_task(s.stage)
    kind = point_kind(stage)
    if kind is None:
        return []
    name = s.dir.name
    brief = s.brief
    if kind in ("review", "accept-review"):
        prefix = "review by " if kind == "review" else "final review by "
        reviewers = [t.removeprefix(prefix) for t in brief.titles.values()]
        expected = point_blocks(stage, reviewers, None, False)
    elif kind == "findings":
        third = any("C" in letters for letters in brief.questions.values())
        expected = point_blocks(stage, [], len(brief.questions), third)
    else:
        expected = point_blocks(stage, [], None, False)
    out = []
    wanted = {f"Q{n}": options for n, (_, options) in enumerate(expected, 1)}
    for q in sorted(set(wanted) | set(brief.questions), key=lambda q: int(q[1:])):
        if brief.option_lines.get(q) != wanted.get(q):
            out.append(f"{name}: {q}: its options differ from what council.py open writes for {stage}; a decision point's options are not edited")
    for rd in s.round_dirs:
        for p in s.positions(rd):
            for q, letter in p.new_options:
                out.append(f"{name}/{rd.name}/{p.role}.md: {p.role} added option {q}{letter} to a decision point; its options are fixed")
    return out


def check_session(s: Session) -> list[str]:
    out = []
    name = s.dir.name
    if not s.brief.path.exists():
        return [f"{name}: no brief.md"]
    out += [f"{name}: brief.md roles: {p}" for p in role_problems(s.brief.raw_roles)]
    out += point_problems(s)
    for rd in s.round_dirs:
        for p in s.positions(rd):
            if not p.filled:
                continue
            # The brief grows between rounds, so only the latest round must answer all of it.
            for q in s.brief.questions if rd == s.round_dirs[-1] else ():
                if q not in p.choices:
                    out.append(f"{name}/{rd.name}/{p.role}.md: no position on {q}")
            for q, (choice, _, _) in p.choices.items():
                known = s.brief.questions.get(q, set()) | {l for qq, l in p.new_options if qq == q}
                if q in s.brief.questions and choice not in known:
                    out.append(f"{name}/{rd.name}/{p.role}.md: {q} choice {choice!r} is not an option of the brief or of its New options")
    meta = s.result_meta
    if meta and meta.get("status") not in SESSION_STATUSES:
        out.append(f"{name}/result.md: status {meta.get('status')!r}; allowed: {', '.join(SESSION_STATUSES)}")
    if meta.get("status") == "closed":
        text = s.result_path.read_text(encoding="utf-8")
        if unfilled(text):
            out.append(f"{name}/result.md: closed with {{{{placeholders}}}} left")
        if s.round_dirs and s.missing(s.round_dirs[-1]):
            out.append(f"{name}: closed while {s.round_dirs[-1].name} is incomplete")
        resolved = {cells[0] for cells in table_rows(section(parse_frontmatter(text)[1], RESOLUTIONS)) if cells}
        for q in s.brief.questions:
            if q not in resolved:
                out.append(f"{name}/result.md: closed without a Resolutions row for {q}")
        for cells in table_rows(section(parse_frontmatter(text)[1], RESOLUTIONS)):
            if len(cells) >= 3 and not (cells[2].startswith("council") or cells[2].startswith("user")):
                out.append(f"{name}/result.md: {cells[0]} source {cells[2]!r} must start with council or user")
        body = parse_frontmatter(text)[1]
        if not re.search(rf"^## {MODERATOR_ACTIONS}\s*$", body, flags=re.M):
            out.append(f"{name}/result.md: closed without a ## {MODERATOR_ACTIONS} section")
        actions = strip_comments(section(body, MODERATOR_ACTIONS))
        forced = s.dir / FORCED_LOG
        for line in forced.read_text(encoding="utf-8").splitlines() if forced.exists() else []:
            if line.strip() and not re.search(rf"\b{re.escape(line.strip())} forced\b", actions):
                out.append(f"{name}/result.md: {MODERATOR_ACTIONS} does not name '{line.strip()} forced'")
        rows, gaps = s.votes() if s.round_dirs else ([], [])
        disagreed = {q for q, o, _ in rows if o == "disagreed"}
        dissent = strip_comments(section(body, "Dissent"))
        for cells in table_rows(section(parse_frontmatter(text)[1], RESOLUTIONS)):
            if len(cells) < 3:
                continue
            if m := MAJORITY_SOURCE_RE.fullmatch(cells[2]):
                # majority_problems gives the reasons; the disagreed check below would only repeat them
                out += majority_problems(s, cells[0], int(m.group(1)), cells[1], dissent, cells[0] in disagreed)
                continue
            if cells[0] in disagreed and cells[2].startswith("council"):
                out.append(f"{name}/result.md: {cells[0]} — the roles disagreed on it in the last round, so only the user can settle it")
    return out


def cmd_check(args) -> int:
    problems = [p for s in sessions(Path(args.plan_dir)) for p in check_session(s)]
    problems += [f"{d.as_posix()}: not a session folder NN-<stage> (an old stage name?); rename it or move it out of council/" for d in stray_folders(Path(args.plan_dir))]
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"OK: {len(sessions(Path(args.plan_dir)))} council session(s) consistent")
    return 0


def cmd_close(args) -> int:
    s = Session(Path(args.session_dir))
    if not s.result_path.exists():
        return _fail("no result.md; run votes first")
    text = s.result_path.read_text(encoding="utf-8")
    s.result_path.write_text(set_field(text, "status", "closed"), encoding="utf-8")
    problems = check_session(Session(s.dir))
    if problems:
        s.result_path.write_text(text, encoding="utf-8")
        print("not closed:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"closed: {s.dir.as_posix()}")
    return 0


def decided_lines(plan_dir: Path) -> list[tuple[re.Match, str]]:
    """Every Decided line of the plan with the file it is in, in file order: each task's Progress
    Log, each document's Revision Log rows (a spec file's in its record.md) whose Change starts `Decided: ` (joined as
    `- <Change>; <Why>`), each acceptance file."""
    files = sorted((plan_dir / "tasks").rglob("task.md")) if (plan_dir / "tasks").is_dir() else []
    documents = [plan_dir / "research.md", *sorted(plan_dir.glob("spec/**/record.md")), *sorted(plan_dir.glob("design/*.md")), *sorted(plan_dir.glob("conventions/*.md")), plan_dir / "plan.md"]
    out = []
    for path in [*files, *documents, *sorted(plan_dir.glob("acceptance-*.md"))]:
        if not path.is_file():
            continue
        rel = path.relative_to(plan_dir).as_posix()
        for ln in path.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if path in documents:
                cells = [c.strip() for c in ln.strip("|").split("|")] if ln.startswith("|") else []
                if len(cells) < 3 or not cells[1].startswith("Decided: "):
                    continue
                ln = f"- {cells[1]}; {cells[2]}"
            if m := DECIDED_RE.match(ln):
                out.append((m, rel))
    return out


def session_dissent(folder: Path) -> str:
    """A session's Dissent as the moderator wrote it — without the template's guidance — or '' for
    none."""
    path = folder / "result.md"
    if not path.is_file():
        return ""
    text = strip_comments(section(parse_frontmatter(path.read_text(encoding="utf-8"))[1], "Dissent"))
    text = re.sub(r"^\s*\[[^\]]*\]\s*", "", text).strip()  # the template's [guidance] paragraph
    return "" if text.lower() in EMPTY else text


def cmd_report(args) -> int:
    plan_dir = Path(args.plan_dir)
    if not plan_dir.is_dir():
        return _fail(f"no plan folder {plan_dir.as_posix()}")
    # Order by session number; a user's line takes the number of the council line before it in
    # its file (or 0), and the sort is stable, so equals keep file order.
    keyed, last = [], {}
    for m, rel in decided_lines(plan_dir):
        if m["session"]:
            last[rel] = int(m["session"].split("/")[1][:2])
        keyed.append((last.get(rel, 0), m))
    keyed.sort(key=lambda pair: pair[0])
    rows, missing, shown = [], [], []
    for _, m in keyed:
        if m["session"] and not (plan_dir / m["session"]).is_dir():
            missing.append(m.group(0))
            continue
        if m["session"]:
            if m["round"]:
                source = f"council majority round {m['round']}"
            else:
                source = f"council round {Session(plan_dir / m['session']).round_no}"
            if m["session"] not in shown:
                shown.append(m["session"])
        else:
            source = f"user {m['date']}"
        rows.append(f"| {len(rows) + 1} | {m['session'] or '—'} | {m['point']} | {m['option']} | {m['agents'] or 'user'} | {source} |")
    dissent = [(name, text) for name in shown if (text := session_dissent(plan_dir / name))]
    open_sessions = [s for s in sessions(plan_dir) if s.state() != "closed"]
    if PLAN_PY.is_file():
        status = subprocess.run(
            [sys.executable, "-B", str(PLAN_PY), "status", str(plan_dir)], capture_output=True, text=True, encoding="utf-8"
        )
        status_lines = (status.stdout.strip() or status.stderr.strip()).splitlines()[:2]
    else:
        status_lines = ["planning is not beside the council"]
    out = [
        f"# Automatic run — {plan_dir.resolve().name}",
        "",
        f"> Written by council.py report on {today()} from the plan's Decided lines and council sessions; never edited by hand.",
        "",
        "## Decisions",
        "",
        "| # | Session | Point | Option | By | Source |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
        "## Dissent",
        "",
    ]
    for name, text in dissent:
        out += [f"### {name}", "", text, ""]
    if not dissent:
        out += ["None.", ""]
    out += ["## Stopped at", ""]
    out += [f"- council/{s.dir.name} — {s.state()}" for s in open_sessions] or ["None — no session is open."]
    out += ["", "```text", *status_lines, "```", ""]
    if missing:
        out += ["## Decided lines without a session", "", *missing, ""]
    path = plan_dir / REPORT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    print(f"report: {path.as_posix()} — {len(rows)} decision(s), {len(open_sessions)} open session(s)")
    return 0


# --------------------------------------------------------------------------- cli


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("open", help="scaffold council/NN-<stage>/brief.md")
    p.add_argument("plan_dir")
    p.add_argument(
        "stage",
        help="research | spec-<capability> | design-NNN | conventions-<area> | plan | task_<id>, each with a decision-point suffix "
        "(-gate; -menu, -split, -cold-read, -review, -findings) | accept-<scope>-review",
    )
    p.add_argument("--roles", help=f"comma-separated; default: the policy's council.roles, else {','.join(DEFAULT_ROLES)}")
    p.add_argument("--rounds", type=int, default=None, help=f"default: the policy's council.rounds, else {DEFAULT_ROUNDS}")
    p.add_argument("--findings", type=int, default=None, help="for a task_<id>-findings stage: how many findings the reviewers ranked")
    p.set_defaults(func=cmd_open)

    p = sub.add_parser("round", help="scaffold round-N/<role>.md and print the prompt per role")
    p.add_argument("session_dir")
    p.add_argument("--force", action="store_true", help="skip the new-options / new-questions guard")
    p.set_defaults(func=cmd_round)

    p = sub.add_parser("votes", help="count the latest round's choices; write them into result.md")
    p.add_argument("session_dir")
    p.set_defaults(func=cmd_votes)

    p = sub.add_parser("close", help="set result.md status: closed, if the session checks out")
    p.add_argument("session_dir")
    p.set_defaults(func=cmd_close)

    p = sub.add_parser("status", help="every council session of a plan and its state")
    p.add_argument("plan_dir")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("check", help="read-only; exit 1 if any session is inconsistent")
    p.add_argument("plan_dir")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("report", help="rewrite out/autonomous-run.md from the plan's Decided lines and sessions")
    p.add_argument("plan_dir")
    p.set_defaults(func=cmd_report)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
