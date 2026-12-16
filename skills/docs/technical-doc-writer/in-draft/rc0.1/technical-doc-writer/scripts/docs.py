#!/usr/bin/env python3
"""Workspace, state and checks for the technical-doc-writer skill.

    docs.py init   <project-dir>          create the project workspace (refuses inside git)
    docs.py status <project-dir>          print the stage and the next step
    docs.py check  <project-dir>          check artifacts/; exit 1 on any finding
    docs.py review <project-dir> <file>   create the review file for artifacts/<file>

The script decides only what gives the same verdict without reading meaning. Whether a sentence
is clear, a claim is true or a section mixes kinds is left to the agent and the cold reader.
All text is read and written as UTF-8.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILL_TEMPLATES = SKILL_DIR / "templates"
BUILTIN_DOCS = SKILL_TEMPLATES / "docs"

# Workspace layout: every path the script and the templates share is named once here.
INTAKE = Path("work/intake.md")
STATE = Path("work/state.md")
PLAN = Path("work/plan.md")
GAPS = Path("work/gaps.md")
TERMS = Path("work/terms.md")
TRUSTED = Path("work/trusted-sources.md")  # created by the agent only when the user picks links
REVIEWS = Path("work/reviews")
SOURCES = Path("sources/sources.md")
SOURCE_FILES = Path("sources/files")
PROJECT_TEMPLATES = Path("templates")
ARTIFACTS = Path("artifacts")
TRACEABILITY = ARTIFACTS / "traceability.md"

COPIES = {  # skill template -> workspace path
    "intake.md": INTAKE,
    "state.md": STATE,
    "plan.md": PLAN,
    "gaps.md": GAPS,
    "terms.md": TERMS,
    "sources.md": SOURCES,
    "traceability.md": TRACEABILITY,
}
DIRS = [REVIEWS, SOURCE_FILES, PROJECT_TEMPLATES, ARTIFACTS]

PLAN_DOCS_HEADING = "## Documents"
PLAN_OUTLINE_HEADING = "## Outline"
GAP_DECISIONS = {"open", "answered", "marker", "out-of-scope"}
CODE_KIND = "code"
TRUSTED_HEADING = "## trusted_source_links"
TERM_SEPARATOR = ";"
COLD_REVIEW_ASK, COLD_REVIEW_ALL, COLD_REVIEW_NONE = "ask", "all", "none"
EMPTY_CELL = ("—", "-", "")

PLACEHOLDER = re.compile(r"\{\{[^{}]*\}\}")
TEMPLATE_COMMENT = "<!-- template:"
FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`]*`")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LINK = re.compile(r"\[[^\]]*\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
# A bare outside address in prose: any scheme with //, or mailto:/tel:, or www. (autolinks and
# reference-style link definitions are caught by the same pattern).
BARE_URL = re.compile(r"(?<![\w/])(?:[a-z][a-z0-9+.-]*://|mailto:|tel:|www\.)[^\s<>()\[\]\"'`]+", re.I)
URL_TRAIL = ".,;:!?"

# Internal references that must never reach artifacts/. Only formats this skill owns, plus
# source-file:line. Not examined, on purpose: bare file names, module names, "sources" or "plan"
# as words, URLs with ports — a product's documentation can legitimately contain them.
INTERNAL_REFS = [
    (re.compile(r"\b(?:SRC|GAP)-\d+\b"), "source or gap id"),
    (re.compile(r"\bwork/(?:intake|state|plan|gaps)\.md\b|\bwork/reviews\b"), "working file"),
    (re.compile(r"\bsources/(?:files\b|sources\.md\b)"), "source register or file"),
    (re.compile(r"[\w./\\-]+\.(?:py|pyi|ts|tsx|js|jsx|mjs|java|kt|kts|go|rs|rb|php|cs|fs|cpp|cc|c|h|hpp|"
                r"swift|scala|sql|sh|ps1|vue|svelte|dart|ex|exs|clj|lua|r|m)(?::|#L)\d+\b"),
     "code line"),
]


class Fail(Exception):
    pass


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def frontmatter(text: str) -> dict[str, str]:
    """Flat `key: value` pairs of a leading --- block; a trailing ` # comment` is dropped."""
    out: dict[str, str] = {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return out
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*?)\s*$", line)
        if m:
            value = re.sub(r"\s+#.*$", "", m.group(2)).strip()
            out[m.group(1)] = value.strip('"').strip("'")
    return out


def template_sections(text: str) -> dict[str, str]:
    """`sections:` block of a document template: id -> required | optional."""
    out: dict[str, str] = {}
    inside = False
    for line in text.splitlines()[1:]:
        if line.strip() == "---":
            break
        if re.match(r"^sections:\s*$", line):
            inside = True
            continue
        if inside:
            m = re.match(r"^\s+([a-z0-9-]+):\s*(required|optional)\b", line)
            if m:
                out[m.group(1)] = m.group(2)
            elif line.strip() and not line.startswith((" ", "\t")):
                inside = False
    return out


def prose_lines(text: str) -> list[tuple[int, str]]:
    """Lines outside fenced code, with their 1-based numbers."""
    out, in_fence = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append((n, line))
    return out


def table_rows(text: str, after: str | None = None) -> list[list[str]]:
    """Body rows of the first Markdown table (after a heading, if given)."""
    lines = text.splitlines()
    start = 0
    if after is not None:
        idx = [i for i, l in enumerate(lines) if l.strip() == after]
        if not idx:
            raise Fail(f"heading '{after}' not found")
        start = idx[0] + 1
    rows: list[list[str]] = []
    seen_table = False
    for line in lines[start:]:
        s = line.strip()
        if s.startswith("|"):
            seen_table = True
            rows.append([c.strip() for c in s.strip("|").split("|")])
        elif seen_table:
            break
    if len(rows) < 2:
        return []
    return [r for r in rows[2:] if any(r)]  # skip header and separator


def is_filled(cell: str) -> bool:
    return bool(cell) and not PLACEHOLDER.search(cell)


def headings(text: str) -> set[str]:
    return {m.group(2).strip() for _, l in prose_lines(text) if (m := HEADING.match(l))}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------- plan ----------

def plan_documents(project: Path) -> list[dict[str, str]]:
    rows = table_rows(read(project / PLAN), PLAN_DOCS_HEADING)
    docs = []
    for r in rows:
        if len(r) < 2:
            raise Fail(f"{PLAN}: a Documents row has fewer than 2 cells")
        docs.append({"file": r[0], "template": r[1]})
    return docs


def plan_outline(project: Path) -> dict[str, list[tuple[str, str]]]:
    text = read(project / PLAN)
    lines = text.splitlines()
    idx = [i for i, l in enumerate(lines) if l.strip() == PLAN_OUTLINE_HEADING]
    if not idx:
        raise Fail(f"{PLAN}: heading '{PLAN_OUTLINE_HEADING}' not found")
    out: dict[str, list[tuple[str, str]]] = {}
    current = None
    for line in lines[idx[0] + 1:]:
        if line.startswith("## "):
            break
        if line.startswith("### "):
            current = line[4:].strip()
            out[current] = []
        elif current and (m := re.match(r"^\s*-\s*([a-z0-9-]+):\s*(.+?)\s*$", line)):
            out[current].append((m.group(1), m.group(2)))
    return out


def resolve_template(project: Path, ref: str) -> Path:
    p = project / ref if ("/" in ref or ref.endswith(".md")) else BUILTIN_DOCS / f"{ref}.md"
    if not p.is_file():
        raise Fail(f"template '{ref}' not found at {p}")
    return p


# ---------- sources ----------

def code_sources(project: Path) -> list[tuple[str, str, str]]:
    out = []
    for r in table_rows(read(project / SOURCES)):
        if len(r) >= 4 and r[1].lower() == CODE_KIND and is_filled(r[0]):
            out.append((r[0], r[2], r[3]))
    return out


def stale_sources(project: Path) -> tuple[list[str], list[str]]:
    """(findings, notes). A note is a source the script could not examine."""
    findings, notes = [], []
    for sid, loc, commit in code_sources(project):
        repo = Path(loc)
        if not repo.is_dir():
            findings.append(f"{SOURCES}: {sid} location does not exist: {loc}")
            continue
        try:
            head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True,
                                  text=True, encoding="utf-8", timeout=30)
        except (OSError, subprocess.TimeoutExpired) as e:
            notes.append(f"{sid}: git not available ({e}); commit not compared")
            continue
        if head.returncode != 0:
            notes.append(f"{sid}: not a git repository; commit not compared")
            continue
        h = head.stdout.strip()
        if not commit or commit in ("—", "-") or not (h.startswith(commit) or commit.startswith(h)):
            findings.append(f"{SOURCES}: {sid} recorded commit '{commit}' differs from HEAD {h[:12]} — "
                            f"re-verify the claims it proves, then record the new commit")
    return findings, notes


# ---------- terms and outside links ----------

def term_bans(project: Path) -> list[tuple[re.Pattern[str], str, str]]:
    """(pattern, banned variant, the one name) for every filled row of the term register."""
    p = project / TERMS
    if not p.is_file():
        return []
    out = []
    for r in table_rows(read(p)):
        if len(r) < 3 or not is_filled(r[1]) or not is_filled(r[2]):
            continue
        for variant in (v.strip() for v in r[2].split(TERM_SEPARATOR)):
            if variant not in EMPTY_CELL:
                out.append((re.compile(rf"(?<!\w){re.escape(variant)}(?!\w)"), variant, r[1]))
    return out


def trusted_links(project: Path) -> list[str] | None:
    """Links the user confirmed; None when the file does not exist (no outside link allowed)."""
    p = project / TRUSTED
    if not p.is_file():
        return None
    links = [r[0].strip("<>").strip() for r in table_rows(read(p), TRUSTED_HEADING) if r and is_filled(r[0])]
    return [link for link in links if link]


def outside_targets(line: str) -> set[str]:
    """Outside link targets and bare addresses in one prose line with inline code removed."""
    out = {t for t in LINK.findall(line) if SCHEME.match(t)}
    out |= {m.group(0).rstrip(URL_TRAIL) for m in BARE_URL.finditer(line)}
    return out


# ---------- check ----------

def check(project: Path) -> tuple[list[str], list[str]]:
    findings: list[str] = []
    try:
        docs = plan_documents(project)
        outline = plan_outline(project)
    except Fail as e:
        return [str(e)], []
    if not docs or not all(is_filled(d["file"]) for d in docs):
        findings.append(f"{PLAN}: Documents table has no filled row")
    art = project / ARTIFACTS

    # required sections, via the plan outline
    for d in docs:
        f = d["file"]
        doc = art / f
        if not doc.is_file():
            findings.append(f"{ARTIFACTS / f}: planned document is missing")
            continue
        try:
            sections = template_sections(read(resolve_template(project, d["template"])))
        except Fail as e:
            findings.append(f"{PLAN}: {f}: {e}")
            continue
        if not sections:
            findings.append(f"{PLAN}: {f}: template '{d['template']}' has no sections: block")
        mapped = outline.get(f)
        if mapped is None:
            findings.append(f"{PLAN}: no '### {f}' block under {PLAN_OUTLINE_HEADING}")
            continue
        ids = {i for i, _ in mapped}
        for sid, need in sections.items():
            if need == "required" and sid not in ids:
                findings.append(f"{PLAN}: {f}: required section '{sid}' has no outline line")
        have = headings(read(doc))
        for sid, heading in mapped:
            if heading not in have:
                findings.append(f"{ARTIFACTS / f}: outline heading '{heading}' ({sid}) not found")

    # gap register and markers
    state = frontmatter(read(project / STATE))
    marker = state.get("gap_marker", "")
    gap_rows = table_rows(read(project / GAPS))
    allowed = set()
    for r in gap_rows:
        if len(r) < 5 or not is_filled(r[0]):
            continue
        decision = r[3].lower()
        if decision not in GAP_DECISIONS:
            findings.append(f"{GAPS}: {r[0]} decision '{r[3]}' is not one of {sorted(GAP_DECISIONS)}")
        elif decision == "open":
            findings.append(f"{GAPS}: {r[0]} is still open — show it to the user")
        elif decision == "marker":
            if not is_filled(r[4]) or r[4] in ("—", "-"):
                findings.append(f"{GAPS}: {r[0]} decision is marker but Marker text is empty")
            else:
                allowed.add(r[4])
    if not is_filled(marker):
        findings.append(f"{STATE}: gap_marker is not set")
    used = set()
    bans = term_bans(project)
    trusted = trusted_links(project)

    for doc in sorted(art.rglob("*.md")):
        rel = doc.relative_to(project)
        text = read(doc)
        fences = sum(1 for l in text.splitlines() if FENCE.match(l))
        if fences % 2:
            findings.append(f"{rel}: a code or Mermaid fence is not closed")
        for n, line in prose_lines(text):
            bare = INLINE_CODE.sub("", line)
            if PLACEHOLDER.search(bare):
                findings.append(f"{rel}:{n}: unfilled placeholder")
            if TEMPLATE_COMMENT in line:
                findings.append(f"{rel}:{n}: template comment left in the document")
            for rx, variant, name in bans:
                if rx.search(bare):
                    findings.append(f"{rel}:{n}: '{variant}' is listed in {TERMS} as not to use — write '{name}'")
            for target in sorted(outside_targets(bare)):
                if trusted is None:
                    findings.append(f"{rel}:{n}: outside link {target} — no {TRUSTED}, so no outside link is allowed")
                elif not any(target == t or target.startswith(t) for t in trusted):
                    findings.append(f"{rel}:{n}: outside link {target} is not in {TRUSTED}")
            for rx, what in INTERNAL_REFS:
                if m := rx.search(line):
                    findings.append(f"{rel}:{n}: internal reference ({what}): {m.group(0)}")
            if str(project) in line or project.as_posix() in line:
                findings.append(f"{rel}:{n}: internal reference (workspace path)")
            if is_filled(marker):
                body = re.sub(r"^[\s>*-]+", "", line)
                if body.startswith(marker):
                    text_after = body[len(marker):].strip()
                    if text_after in allowed:
                        used.add(text_after)
                    else:
                        findings.append(f"{rel}:{n}: gap marker with no 'marker' row in {GAPS}")
            for target in LINK.findall(line):
                if re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|/)", target, re.I):
                    continue
                path = target.split("#", 1)[0]
                if path and not (doc.parent / path).exists():
                    findings.append(f"{rel}:{n}: link target not found: {target}")
    for t in sorted(allowed - used):
        findings.append(f"{GAPS}: marker row '{t}' has no marker in artifacts — change its decision")

    # traceability matrix
    trace = project / TRACEABILITY
    if not trace.is_file():
        findings.append(f"{TRACEABILITY}: missing")
    else:
        rows = table_rows(read(trace))
        if not rows:
            findings.append(f"{TRACEABILITY}: no rows")
        for i, r in enumerate(rows, 1):
            if len(r) < 4 or not all(is_filled(c) for c in r[:4]):
                findings.append(f"{TRACEABILITY}: row {i} has an empty or unfilled cell")
                continue
            m = LINK.search(r[1])
            target = art / m.group(1).split("#", 1)[0] if m else None
            if not target or not target.is_file():
                findings.append(f"{TRACEABILITY}: row {i} document link does not point to a file in artifacts/")
            elif r[2] not in headings(read(target)):
                findings.append(f"{TRACEABILITY}: row {i} section '{r[2]}' not found in {target.name}")

    stale, notes = stale_sources(project)
    return findings + stale, notes


# ---------- review ----------

def review_path(project: Path, file: str) -> Path:
    return project / REVIEWS / f"{Path(file).stem}.md"


def review_state(project: Path, file: str) -> str | None:
    """None when the review is clean and current; otherwise what is owed."""
    rp = review_path(project, file)
    if not rp.is_file():
        return f"review {file}"
    fm = frontmatter(read(rp))
    if fm.get("doc_sha256") != sha256(project / ARTIFACTS / file):
        return f"review {file} again — the document changed after its review"
    if fm.get("sources_sha256") != sha256(project / SOURCES):
        return f"review {file} again — the sources changed after its review"
    open_ = fm.get("open", "")
    if not open_.isdigit():
        return f"finish the review of {file} — 'open' is not filled in {rp.relative_to(project)}"
    if int(open_) > 0 and fm.get("accepted", "no").lower() != "yes":
        return f"fix the {open_} review finding(s) of {file}, then review it again"
    return None


# ---------- commands ----------

def inside_git(p: Path) -> Path | None:
    for d in [p, *p.parents]:
        if (d / ".git").exists():
            return d
    return None


def cmd_init(project: Path) -> int:
    repo = inside_git(project)
    if repo:
        print(f"refused: {project} is inside the git repository {repo}. "
              f"Choose a workspace outside any repository; only artifacts/ is ever copied into one.")
        return 1
    if (project / "work").exists():
        print(f"refused: {project} already has a workspace; run status")
        return 1
    for d in DIRS:
        (project / d).mkdir(parents=True, exist_ok=True)
    for src, dst in COPIES.items():
        (project / dst).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SKILL_TEMPLATES / src, project / dst)
    print(f"created workspace {project}")
    print(f"next: fill {INTAKE} — from the code first, then ask the user the rest in one round")
    return 0


def stage(project: Path) -> tuple[str, list[str]]:
    if not (project / "work").is_dir():
        return f"start — run docs.py init {project}", []
    if PLACEHOLDER.search(read(project / INTAKE)) or PLACEHOLDER.search(read(project / STATE)):
        return f"intake — fill {INTAKE} and gap_marker in {STATE}; ask the user only what sources do not show", []
    if not [r for r in table_rows(read(project / SOURCES)) if is_filled(r[0])]:
        return f"sources — register every source in {SOURCES}; copy non-code files to {SOURCE_FILES}", []
    plan = read(project / PLAN)
    if PLACEHOLDER.search(plan):
        return (f"plan — fill {PLAN}, {GAPS} and {TRACEABILITY}; then show them for approval", [])
    if frontmatter(plan).get("status") != "approved":
        return f"approval — show {PLAN}, {GAPS} and {TRACEABILITY}; offer approve / amend", []
    for d in plan_documents(project):
        doc = project / ARTIFACTS / d["file"]
        if not doc.is_file() or PLACEHOLDER.search(INLINE_CODE.sub("", "\n".join(l for _, l in prose_lines(read(doc))))):
            return f"write — {ARTIFACTS / d['file']}", []
    findings, notes = check(project)
    if findings:
        return f"fix — {len(findings)} check finding(s); run docs.py check", notes
    files = [d["file"] for d in plan_documents(project)]
    picked = cold_review_choice(project, files)
    if picked is None:
        return ("review offer — offer the cold reader for these documents (all / numbers / none), "
                f"then write the answer into cold_review in {STATE}: " + ", ".join(files), notes)
    for f in picked:
        owed = review_state(project, f)
        if owed:
            return f"review — {owed}", notes
    skipped = [f for f in files if f not in picked]
    if not skipped:
        return "done — artifacts/ is checked and every document has a clean cold review", notes
    reviewed = ", ".join(picked) if picked else "none"
    return (f"done — artifacts/ is checked; clean cold review: {reviewed}; "
            f"no cold review (tell the user): {', '.join(skipped)}", notes)


def cold_review_choice(project: Path, files: list[str]) -> list[str] | None:
    """The documents the user picked for a cold review; None while the offer is unanswered."""
    value = frontmatter(read(project / STATE)).get("cold_review", COLD_REVIEW_ASK).strip()
    if value in ("", COLD_REVIEW_ASK):
        return None
    if value == COLD_REVIEW_ALL:
        return list(files)
    if value == COLD_REVIEW_NONE:
        return []
    picked = [v.strip() for v in value.split(",") if v.strip()]
    unknown = [v for v in picked if v not in files]
    if unknown:
        raise Fail(f"{STATE}: cold_review names files not in the plan: {', '.join(unknown)}")
    return picked


def cmd_status(project: Path) -> int:
    try:
        s, notes = stage(project)
    except Fail as e:
        s, notes = f"fix — {e}", []
    print(f"project: {project.name}")
    print(f"step: {s}")
    for n in notes:
        print(f"note: {n}")
    return 0


def cmd_check(project: Path) -> int:
    findings, notes = check(project)
    for n in notes:
        print(f"note: {n}")
    for f in findings:
        print(f"FAIL {f}")
    if findings:
        print(f"{len(findings)} finding(s)")
        return 1
    print("OK")
    return 0


def cmd_review(project: Path, file: str) -> int:
    doc = project / ARTIFACTS / file
    if not doc.is_file():
        print(f"refused: {doc} does not exist")
        return 1
    rp = review_path(project, file)
    if rp.is_file():
        prev = rp.with_name(f"{rp.stem}-prev.md")
        shutil.move(str(rp), str(prev))
        print(f"previous review: {prev}")
    text = read(SKILL_TEMPLATES / "review.md")
    text = text.replace("{{file name in artifacts/}}", file, 1)
    text = re.sub(r"doc_sha256: \{\{[^}]*\}\}", f"doc_sha256: {sha256(doc)}", text)
    text = re.sub(r"sources_sha256: \{\{[^}]*\}\}", f"sources_sha256: {sha256(project / SOURCES)}", text)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(text, encoding="utf-8")
    print(f"review file: {rp}")
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    if len(argv) < 3 or argv[1] not in ("init", "status", "check", "review"):
        print(__doc__)
        return 2
    project = Path(argv[2]).expanduser().resolve()
    cmd = argv[1]
    if cmd == "init":
        return cmd_init(project)
    if not (project / "work").is_dir() and cmd != "status":
        print(f"refused: no workspace at {project}; run docs.py init first")
        return 1
    if cmd == "status":
        return cmd_status(project)
    if cmd == "check":
        return cmd_check(project)
    if len(argv) < 4:
        print("usage: docs.py review <project-dir> <file>")
        return 2
    return cmd_review(project, argv[3])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
