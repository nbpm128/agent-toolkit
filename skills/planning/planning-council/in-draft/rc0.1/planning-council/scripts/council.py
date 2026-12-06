#!/usr/bin/env python3
"""Run a council of agents over one step of a planning-alpha plan.

The skill's only executable. Subcommands:

    council.py open <plan-dir> <stage> [--roles a,b,c] [--rounds N]   scaffold a session
    council.py round <session-dir>                                   scaffold the next round
    council.py tally <session-dir>                                   who agrees on what
    council.py close <session-dir>                                   closed, if it checks out
    council.py status <plan-dir>                                     every session and its state
    council.py check <plan-dir>                                      read-only; exit 1 if wrong

A session is a folder, `<plan-dir>/council/NN-<stage>/`: `brief.md` (the questions and their
options, written by the moderator), `round-N/<role>.md` (one position per role per round,
written by that role's agent) and `synthesis.md` (the tally, generated, and the resolutions,
written by the moderator). planning-alpha's plan.py reads only `plan-*` and `task_*` folders,
so `council/` never disturbs its checks.

`tally` exists so agreement is counted, not judged: a question is settled by the council only
when every role chose the same option in the latest round and nobody listed something they
would have to invent. Everything else goes to the user.

Exit codes of `tally`: 0 every question agreed, 3 splits remain and a round is left,
4 splits remain and no round is left (escalate), 1 the session is malformed. 2 is left to
argparse, which uses it for a mistyped call.

Standard library only.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import re
import sys
from pathlib import Path

# --------------------------------------------------------------------------- constants

DEFAULT_ROLES = ["architect", "skeptic", "implementer"]
DEFAULT_ROUNDS = 3
STAGE_RE = re.compile(r"^(research|plan|task_\d{3})$")
SESSION_RE = re.compile(r"^(\d{2})-(research|plan|task_\d{3})$")
ROUND_RE = re.compile(r"^round-(\d+)$")
ROLE_RE = re.compile(r"^[a-z][a-z0-9-]*$")

QUESTION_RE = re.compile(r"^\*\*(Q\d+)\b")
OPTION_RE = re.compile(r"^- ([A-Z])\b")
NEW_OPTION_RE = re.compile(r"^- (Q\d+) ([A-Z])\b")
CHOICE_RE = re.compile(r"^[A-Z]$")

POSITIONS = "Positions"
NEW_OPTIONS = "New options"
NEW_QUESTIONS = "New questions"
WOULD_INVENT = "Would invent"
RESOLUTIONS = "Resolutions"
MODERATOR_NOTES = "Moderator notes"
MODERATOR_ACTIONS = "Moderator actions"
FORCED_LOG = "forced.txt"  # one `round N` line per round scaffolded with --force past the guard
EMPTY = {"", "none.", "none", "—", "-"}

PLACEHOLDER = "{{"
BEGIN = "<!-- BEGIN GENERATED: tally -->"
END = "<!-- END GENERATED -->"
SESSION_STATUSES = ["open", "closed"]

SKILL = Path(__file__).resolve().parent.parent
ASSETS = SKILL / "assets"
AGENTS = SKILL / "agents"
ALPHA_PLAN_PY = SKILL.parent / "planning-alpha" / "scripts" / "plan.py"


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


def _fail(msg: str) -> int:
    print(f"error: {msg}", file=sys.stderr)
    return 1


# --------------------------------------------------------------------------- model


class Brief:
    def __init__(self, path: Path):
        self.path = path
        self.meta, self.body = parse_frontmatter(path.read_text(encoding="utf-8")) if path.exists() else ({}, "")
        self.questions: dict[str, set[str]] = {}
        current = None
        for ln in section(self.body, "Questions").splitlines():
            ln = ln.strip()
            q = QUESTION_RE.match(ln)
            if q:
                current = q.group(1)
                self.questions[current] = set()
                continue
            o = OPTION_RE.match(ln)
            if o and current:
                self.questions[current].add(o.group(1))

    @property
    def roles(self) -> list[str]:
        return self.meta.get("roles") or DEFAULT_ROLES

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
        self.would_invent = lines_of(section(self.body, WOULD_INVENT))


class Session:
    def __init__(self, folder: Path):
        self.dir = folder
        m = SESSION_RE.match(folder.name)
        self.stage = m.group(2) if m else folder.name
        self.brief = Brief(folder / "brief.md")
        self.synthesis_path = folder / "synthesis.md"
        self.round_dirs = sorted(
            (d for d in folder.iterdir() if d.is_dir() and ROUND_RE.match(d.name)),
            key=lambda d: int(ROUND_RE.match(d.name).group(1)),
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
    def synthesis_meta(self) -> dict:
        if not self.synthesis_path.exists():
            return {}
        return parse_frontmatter(self.synthesis_path.read_text(encoding="utf-8"))[0]

    def state(self) -> str:
        if self.synthesis_meta.get("status") == "closed":
            return "closed"
        if not self.round_dirs:
            return "brief" if unfilled(self.brief.path.read_text(encoding="utf-8")) else "ready for round 1"
        last = self.round_dirs[-1]
        missing = self.missing(last)
        if missing:
            return f"round {self.round_no}/{self.brief.rounds} — waiting on {', '.join(missing)}"
        return f"round {self.round_no}/{self.brief.rounds} complete — tally"

    def tally(self) -> tuple[list[tuple[str, str, dict]], list[str]]:
        """Per question: (id, outcome, {role: (choice, confidence, argument)}); plus invent items."""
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
                outcome = "split"
            rows.append((q, outcome, by_role))
        invent = [f"{p.role}: {item}" for p in positions for item in p.would_invent]
        return rows, invent


def sessions(plan_dir: Path) -> list[Session]:
    root = plan_dir / "council"
    if not root.is_dir():
        return []
    return [Session(d) for d in sorted(root.iterdir()) if d.is_dir() and SESSION_RE.match(d.name)]


# --------------------------------------------------------------------------- commands


def cmd_open(args) -> int:
    plan_dir = Path(args.plan_dir)
    if not (plan_dir / "policy.md").exists():
        return _fail(f"{plan_dir.as_posix()} is not a plan folder (no policy.md); run planning-alpha's plan.py new first")
    stage = args.stage
    if not STAGE_RE.match(stage):
        return _fail(f"stage must be research, plan or task_NNN, got {stage!r}")
    if stage == "plan" and not (plan_dir / "plan.md").exists():
        return _fail("no plan.md yet; run plan.py plan first")
    if stage.startswith("task_"):
        tasks = [d for d in (plan_dir / "tasks").glob(f"{stage}_*") if (d / "task.md").is_file()]
        if not tasks:
            return _fail(f"{stage} is not written; the council reviews a draft on disk (plan.py task ... --row {stage})")
    roles = [r.strip() for r in args.roles.split(",") if r.strip()] if args.roles else DEFAULT_ROLES
    bad = [r for r in roles if not ROLE_RE.match(r)]
    if bad or len(roles) < 2:
        return _fail(f"need two or more kebab-case roles, got {roles}")
    unknown = [r for r in roles if not (AGENTS / f"{r}.md").exists()]
    if unknown:
        print(f"warning: no agents/<role>.md for {', '.join(unknown)}; write its stance into the brief's Roles section")
    for s in sessions(plan_dir):
        if s.stage == stage and s.synthesis_meta.get("status") != "closed":
            return _fail(f"{s.dir.as_posix()} is still open for {stage}; close it before opening another")
    nn = len(sessions(plan_dir)) + 1
    folder = plan_dir / "council" / f"{nn:02d}-{stage}"
    folder.mkdir(parents=True)
    (folder / "brief.md").write_text(
        fill("brief.template.md", stage=stage, roles=", ".join(roles), rounds=str(args.rounds), date=today()),
        encoding="utf-8",
    )
    print(f"open: {folder.as_posix()}/brief.md — fill it, then: council.py round {folder.as_posix()}")
    return 0


def cmd_round(args) -> int:
    s = Session(Path(args.session_dir))
    if not s.brief.path.exists():
        return _fail(f"no brief.md in {s.dir.as_posix()}")
    if s.synthesis_meta.get("status") == "closed":
        return _fail("session is closed")
    if unfilled(s.brief.path.read_text(encoding="utf-8")):
        return _fail("brief.md still has {{placeholders}}")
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
        return _fail(f"all {s.brief.rounds} rounds used; tally and escalate the splits to the user")
    rd = s.dir / f"round-{n}"
    rd.mkdir()
    for role in s.brief.roles:
        (rd / f"{role}.md").write_text(fill("position.template.md", role=role, round=str(n)), encoding="utf-8")
    task_stage = s.stage.startswith("task_")
    plan_dir = s.dir.parent.parent
    print(f"round {n}/{s.brief.rounds}: {rd.as_posix()}")
    print("Spawn one agent per role, all in one message. Each gets this prompt:\n")
    for role in s.brief.roles:
        stance = AGENTS / f"{role}.md"
        print(f"--- {role} ---")
        print(f"You are the {role} on a planning council. Read {(AGENTS / '_common.md').as_posix()} and "
              + (f"{stance.as_posix()}" if stance.exists() else "the Roles section of the brief")
              + " and follow them.")
        if task_stage and role == "implementer":
            print(f"First, before reading anything else, run: python {ALPHA_PLAN_PY.as_posix()} handoff "
                  f"{plan_dir.as_posix()} {s.stage} — and fill ## Would invent from that output alone.")
        print(f"Brief: {s.brief.path.as_posix()}")
        if n > 1:
            print(f"Previous rounds: {', '.join(d.as_posix() for d in s.round_dirs)}")
        print(f"Write only: {(rd / (role + '.md')).as_posix()}\n")
    return 0


def render_tally(s: Session) -> str:
    rows, invent = s.tally()
    roles = s.brief.roles
    out = [BEGIN, f"Round {s.round_no}/{s.brief.rounds}, {today()}.", ""]
    out.append("| Q | Outcome | " + " | ".join(roles) + " |")
    out.append("|---|---|" + "---|" * len(roles))
    for q, outcome, by_role in rows:
        cells = [f"{by_role.get(r, ('—', '—', ''))[0]} ({by_role.get(r, ('—', '—', ''))[1]})" for r in roles]
        out.append(f"| {q} | {outcome} | " + " | ".join(cells) + " |")
    out.append("")
    out.append("Would invent: " + ("none." if not invent else ""))
    out.extend(f"- {i}" for i in invent)
    out.append(END)
    return "\n".join(out)


def cmd_tally(args) -> int:
    s = Session(Path(args.session_dir))
    if not s.round_dirs:
        return _fail("no round yet")
    missing = s.missing(s.round_dirs[-1])
    if missing:
        return _fail(f"{s.round_dirs[-1].name} is not complete: {', '.join(missing)}")
    # A choice outside the brief would count as agreement here while check refuses it; the
    # tally must never settle what check would reject.
    bad = [p for p in check_session(s) if f"/{s.round_dirs[-1].name}/" in p]
    if bad:
        return _fail("the latest round has positions the tally cannot count:\n  - " + "\n  - ".join(bad))
    rows, invent = s.tally()
    block = render_tally(s)
    if s.synthesis_path.exists():
        text = s.synthesis_path.read_text(encoding="utf-8")
        text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda _: block, text, flags=re.S)
    else:
        text = fill("synthesis.template.md", stage=s.stage, date=today()).replace("{{tally}}", block)
    s.synthesis_path.write_text(text, encoding="utf-8")
    print(block.replace(BEGIN, "").replace(END, "").strip())
    splits = [q for q, o, _ in rows if o == "split"]
    print()
    if not splits and not invent:
        print("next: every question agreed — write the resolutions (source: council) into synthesis.md and the plan's artifacts")
        return 0
    if s.round_no < s.brief.rounds:
        print(f"next: council.py round {s.dir.as_posix()} — open: {', '.join(splits) or 'would-invent items'}")
        return 3
    print(f"next: escalate to the user — {', '.join(splits) or 'the would-invent items'}")
    return 4


def cmd_status(args) -> int:
    ss = sessions(Path(args.plan_dir))
    if not ss:
        print("council: no sessions")
        return 0
    for s in ss:
        print(f"{s.dir.name:<16} {s.state()}")
    return 0


def check_session(s: Session) -> list[str]:
    out = []
    name = s.dir.name
    if not s.brief.path.exists():
        return [f"{name}: no brief.md"]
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
    meta = s.synthesis_meta
    if meta and meta.get("status") not in SESSION_STATUSES:
        out.append(f"{name}/synthesis.md: status {meta.get('status')!r}; allowed: {', '.join(SESSION_STATUSES)}")
    if meta.get("status") == "closed":
        text = s.synthesis_path.read_text(encoding="utf-8")
        if unfilled(text):
            out.append(f"{name}/synthesis.md: closed with {{{{placeholders}}}} left")
        if s.round_dirs and s.missing(s.round_dirs[-1]):
            out.append(f"{name}: closed while {s.round_dirs[-1].name} is incomplete")
        resolved = {cells[0] for cells in table_rows(section(parse_frontmatter(text)[1], RESOLUTIONS)) if cells}
        for q in s.brief.questions:
            if q not in resolved:
                out.append(f"{name}/synthesis.md: closed without a Resolutions row for {q}")
        for cells in table_rows(section(parse_frontmatter(text)[1], RESOLUTIONS)):
            if len(cells) >= 3 and not (cells[2].startswith("council") or cells[2].startswith("user")):
                out.append(f"{name}/synthesis.md: {cells[0]} source {cells[2]!r} must start with council or user")
        body = parse_frontmatter(text)[1]
        if not re.search(rf"^## {MODERATOR_ACTIONS}\s*$", body, flags=re.M):
            out.append(f"{name}/synthesis.md: closed without a ## {MODERATOR_ACTIONS} section")
        actions = strip_comments(section(body, MODERATOR_ACTIONS))
        forced = s.dir / FORCED_LOG
        for line in forced.read_text(encoding="utf-8").splitlines() if forced.exists() else []:
            if line.strip() and not re.search(rf"\b{re.escape(line.strip())} forced\b", actions):
                out.append(f"{name}/synthesis.md: {MODERATOR_ACTIONS} does not name '{line.strip()} forced'")
        rows, invent = s.tally() if s.round_dirs else ([], [])
        split = {q for q, o, _ in rows if o == "split"}
        for cells in table_rows(section(parse_frontmatter(text)[1], RESOLUTIONS)):
            if len(cells) >= 3 and cells[0] in split and cells[2].startswith("council"):
                out.append(f"{name}/synthesis.md: {cells[0]} was split in the last round, so only the user can settle it")
    return out


def cmd_check(args) -> int:
    problems = [p for s in sessions(Path(args.plan_dir)) for p in check_session(s)]
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"OK: {len(sessions(Path(args.plan_dir)))} council session(s) consistent")
    return 0


def cmd_close(args) -> int:
    s = Session(Path(args.session_dir))
    if not s.synthesis_path.exists():
        return _fail("no synthesis.md; run tally first")
    text = s.synthesis_path.read_text(encoding="utf-8")
    s.synthesis_path.write_text(set_field(text, "status", "closed"), encoding="utf-8")
    problems = check_session(Session(s.dir))
    if problems:
        s.synthesis_path.write_text(text, encoding="utf-8")
        print("not closed:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"closed: {s.dir.as_posix()}")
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
    p.add_argument("stage", help="research | plan | task_NNN")
    p.add_argument("--roles", help=f"comma-separated, default {','.join(DEFAULT_ROLES)}")
    p.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS)
    p.set_defaults(func=cmd_open)

    p = sub.add_parser("round", help="scaffold round-N/<role>.md and print the prompt per role")
    p.add_argument("session_dir")
    p.add_argument("--force", action="store_true", help="skip the new-options / new-questions guard")
    p.set_defaults(func=cmd_round)

    p = sub.add_parser("tally", help="count agreement in the latest round; write it into synthesis.md")
    p.add_argument("session_dir")
    p.set_defaults(func=cmd_tally)

    p = sub.add_parser("close", help="set synthesis.md status: closed, if the session checks out")
    p.add_argument("session_dir")
    p.set_defaults(func=cmd_close)

    p = sub.add_parser("status", help="every council session of a plan and its state")
    p.add_argument("plan_dir")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("check", help="read-only; exit 1 if any session is inconsistent")
    p.add_argument("plan_dir")
    p.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
