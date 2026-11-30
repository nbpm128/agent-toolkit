#!/usr/bin/env python3
"""Scaffold and validate a skill built from a design file.

    python skill.py new     <skill-dir>  create <name>-workspace/skill-design.md beside the skill
    python skill.py check   <skill-dir>  validate the structure of the skill, its design and cases
    python skill.py status  <skill-dir>  print the current step, computed from what is on disk
    python skill.py reopen  <skill-dir>  set an approved design back to draft for another round
    python skill.py iterate <skill-dir>  lay out the next eval run and write one task per run
    python skill.py timing  <skill-dir> <case> --tokens N --ms M  record one run's cost
    python skill.py bench   <skill-dir>  aggregate the graded runs into benchmark.json

The design, the eval cases and the runs live outside the skill, in a sibling `<name>-workspace/`
directory: it holds one change cycle and is deleted once the skill is final. Cases stay out of the
skill so an agent running the skill cannot read what it is graded on. While the design is `draft`,
the skill must not be written (new skill) or changed (existing skill: any file in it, compared
against the tree sha256 recorded by `new` or `reopen`).

The run files follow skill-creator's schemas (references/schemas.md there): `grading.json` per
run and `benchmark.json` per iteration, so its viewer and aggregator read them too.

Exit codes: 0 pass, 1 findings, 2 usage error. Standard library only; every file is UTF-8.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import math
import re
import shutil
import sys
from pathlib import Path

# Literals shared with assets/skill-design.template.md. Renaming one there without renaming it
# here must fail loudly, so each is named once.
SKILL_FILE = "SKILL.md"
DESIGN_FILE = "skill-design.md"
WORKSPACE_SUFFIX = "-workspace"
TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "skill-design.template.md"
REFERENCES_DIR = "references"
OLD_EVALS_DIR = "evals"  # pre-workspace location inside the skill; left alone, never copied

# Workspace layout for cases and runs. Relative to <name>-workspace/.
EVALS_FILE = Path("evals") / "evals.json"
TRIGGER_FILE = Path("evals") / "trigger_evals.json"
CASE_FILES_DIR = Path("evals") / "files"
SNAPSHOT_DIR = "skill-snapshot"
ITERATION_PREFIX = "iteration-"
EVAL_PREFIX = "eval-"
RUN_DIR = "run-1"
OUTPUTS_DIR = "outputs"
TASK_FILE = "task.md"
TRANSCRIPT_FILE = "transcript.md"
METADATA_FILE = "eval_metadata.json"
RUN_MANIFEST = "run.json"
GRADING_FILE = "grading.json"
BENCHMARK_FILE = "benchmark.json"
BENCHMARK_MD = "benchmark.md"
TRIGGERS_RESULT = "triggers.json"
CONFIG_WITH, CONFIG_WITHOUT, CONFIG_OLD = "with_skill", "without_skill", "old_skill"
DEFAULT_THRESHOLD = 1.0
SKIP_PARTS = {"__pycache__"}
SKIP_SUFFIXES = {".pyc"}

DESIGN_TYPE = "skill-design"
STATUS_DRAFT, STATUS_APPROVED = "draft", "approved"
STATUSES = {STATUS_DRAFT, STATUS_APPROVED}
MODE_NEW, MODE_EXISTING = "new", "existing"
MODES = {MODE_NEW, MODE_EXISTING}
NO_BASELINE = "none"

# Frontmatter rules of the skill spec, the same ones skill-creator's quick_validate.py applies.
ALLOWED_KEYS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}
NAME_MAX, DESCRIPTION_MAX, COMPATIBILITY_MAX = 64, 1024, 500

KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
CURLY = re.compile(r"\{\{[^{}]*\}\}")
INLINE_CODE = re.compile(r"`[^`]*`")
REF_MENTION = re.compile(r"references/[^\s`'\")\]|,;]+")


class Nested:
    """Marker for a key whose value is an indented block (e.g. `metadata:`). Not validated."""

    def __repr__(self) -> str:
        return "<nested>"


# --------------------------------------------------------------------------- parsing


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Split a document into a flat frontmatter mapping and its body.

    Handles `key: value`, quoted values, trailing ` # comment` on unquoted values, block
    scalars (`>` folds with spaces, `|` keeps newlines) and nested blocks (kept as Nested).
    Returns ({}, text) when there is no frontmatter, so the caller reports it as a finding.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return {}, text

    raw, body = lines[1:end], "\n".join(lines[end + 1 :])
    data: dict = {}
    i = 0
    while i < len(raw):
        line = raw[i]
        i += 1
        if not line.strip() or line.lstrip().startswith("#") or line[:1].isspace() or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()

        block: list[str] = []
        while i < len(raw) and (not raw[i].strip() or raw[i][:1].isspace()):
            block.append(raw[i])
            i += 1
        while block and not block[-1].strip():
            block.pop()

        if value[:1] in (">", "|"):
            parts = [b.strip() for b in block]
            data[key] = (" " if value[0] == ">" else "\n").join(p for p in parts if p or value[0] == "|")
        elif not value and block:
            data[key] = Nested()
        else:
            data[key] = _scalar(value)
    return data, body


def _scalar(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    hash_at = value.find(" #")
    if hash_at != -1:
        value = value[:hash_at]
    return value.strip()


def find_placeholders(body: str) -> list[str]:
    """Unfilled template placeholders: any `{{...}}`, and any paragraph that is wholly
    `[ ... ]` with no `](` inside (so a markdown link or checkbox never counts).
    Fenced code blocks and inline code spans are skipped: text in code *talks about*
    placeholders (`fill every {{placeholder}}`) rather than being one.
    """
    kept, fenced = [], False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        kept.append("" if fenced else INLINE_CODE.sub("", line))
    text = "\n".join(kept)

    found = CURLY.findall(text)
    for para in re.split(r"\n\s*\n", text):
        p = para.strip()
        if p.startswith("[") and p.endswith("]") and "](" not in p:
            found.append(_short(p))
    return found


def _short(text: str, limit: int = 60) -> str:
    one = " ".join(text.split())
    return one if len(one) <= limit else one[: limit - 3] + "..."


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paths_for(skill_dir: Path) -> tuple[str, Path, Path]:
    name = skill_dir.resolve().name
    workspace = skill_dir.resolve().parent / f"{name}{WORKSPACE_SUFFIX}"
    return name, workspace, workspace / DESIGN_FILE


def _skipped(rel: Path) -> bool:
    return any(part in SKIP_PARTS for part in rel.parts) or rel.suffix in SKIP_SUFFIXES


def tree_sha256(root: Path) -> str:
    """sha256 over every file under root: sorted relative posix paths and their bytes.
    Any edit to SKILL.md, a reference, a script or an asset changes it."""
    h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = f.relative_to(root)
        if _skipped(rel):
            continue
        h.update(rel.as_posix().encode("utf-8") + b"\0")
        h.update(f.read_bytes() + b"\0")
    return h.hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def set_frontmatter_field(path: Path, key: str, value: str) -> None:
    """Replace `key: ...` in the frontmatter, keeping a trailing `# comment`. Fails loudly."""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    pattern = re.compile(rf"^{re.escape(key)}:\s*(\S+)(\s*#.*)?$")
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            break
        m = pattern.match(line.rstrip("\r\n"))
        if m:
            comment = f"  {m.group(2).strip()}" if m.group(2) else ""
            lines[i] = f"{key}: {value}{comment}\n"
            path.write_text("".join(lines), encoding="utf-8")
            return
    raise SystemExit(f"ERROR: {path} has no `{key}:` field in its frontmatter")


# --------------------------------------------------------------------------- new


def cmd_new(args: argparse.Namespace) -> int:
    skill_dir = Path(args.skill_dir)
    name, workspace, design = paths_for(skill_dir)
    if design.exists():
        print(f"ERROR: {design} already exists; edit it instead of starting over")
        return 1
    if not TEMPLATE.is_file():
        print(f"ERROR: template missing: {TEMPLATE}")
        return 1

    skill_md = skill_dir / SKILL_FILE
    if skill_md.is_file():
        mode, baseline = MODE_EXISTING, tree_sha256(skill_dir)
    else:
        mode, baseline = MODE_NEW, NO_BASELINE

    text = TEMPLATE.read_text(encoding="utf-8")
    for key, value in {
        "name": name,
        "mode": mode,
        "baseline": baseline,
        "YYYY-MM-DD": _dt.date.today().isoformat(),
    }.items():
        token = "{{" + key + "}}"
        if token not in text:
            # The template and this script disagree on a literal: fail rather than write a
            # design that silently misses a field.
            print(f"ERROR: template has no {token}; template and skill.py are out of step")
            return 1
        text = text.replace(token, value)

    snapshot = workspace / SNAPSHOT_DIR
    if mode == MODE_EXISTING and snapshot.exists():
        print(f"ERROR: {snapshot} already exists; delete it or the whole workspace first")
        return 1

    workspace.mkdir(parents=True, exist_ok=True)
    design.write_text(text, encoding="utf-8")
    print(f"created {design} (mode: {mode})")
    if mode == MODE_EXISTING:
        # The reference the change cycle starts from: the baseline configuration runs on it.
        # Old in-skill evals are left out so a baseline run cannot read them.
        def ignore(directory: str, names: list[str]) -> set[str]:
            rel = Path(directory).resolve().relative_to(skill_dir.resolve())
            return {n for n in names if _skipped(rel / n) or (rel == Path(".") and n == OLD_EVALS_DIR)}

        shutil.copytree(skill_dir, snapshot, ignore=ignore)
        print(f"created {snapshot} (the reference for baseline runs)")
    return 0


# --------------------------------------------------------------------------- reopen


def cmd_reopen(args: argparse.Namespace) -> int:
    """Approved design → draft, baseline re-recorded from the SKILL.md as it is now, so the
    amended design goes through the gate again before the skill changes."""
    skill_dir = Path(args.skill_dir)
    _name, _workspace, design = paths_for(skill_dir)
    skill_md = skill_dir / SKILL_FILE
    if not design.is_file():
        print(f"ERROR: {design} does not exist; run skill.py new first")
        return 1
    meta, _body = parse_frontmatter(design.read_text(encoding="utf-8"))
    if meta.get("status") != STATUS_APPROVED:
        print(f"ERROR: {design} is {meta.get('status')!r}; only an approved design is reopened")
        return 1
    if not skill_md.is_file():
        print(f"ERROR: {skill_md} does not exist; nothing to reopen, write the skill first")
        return 1
    set_frontmatter_field(design, "status", STATUS_DRAFT)
    set_frontmatter_field(design, "mode", MODE_EXISTING)
    set_frontmatter_field(design, "baseline", tree_sha256(skill_dir))
    set_frontmatter_field(design, "updated", _dt.date.today().isoformat())
    print(f"reopened {design}: status draft, baseline re-recorded; log the change in section 8")
    return 0


# --------------------------------------------------------------------------- check
#
# What check does not judge — these need reading, so they are the agent's job, and a guess
# here would be a false alarm that teaches people to ignore the checker:
#   - prose quality of SKILL.md or the design;
#   - whether the Model section actually generates the rules;
#   - how many principles or prohibitions there are;
#   - whether the description triggers well;
#   - the contents of scripts/ and assets/;
#   - `references/` mentions containing `<`, `{` or `*` (skipped as patterns, not guessed at);
#   - evals contents: whether cases are good, traced to real failures, or check behaviour
#     rather than wording (only their shape is checked);
#   - whether a run was executed or graded well: `status` only sees that the files exist,
#     match the current skill and cases by hash, and clear the threshold;
#   - `<skill>/evals/`, the pre-workspace location: skills not yet migrated are not flagged.


def skill_changed(skill_dir: Path, baseline: str) -> bool:
    """Has any file of the skill changed since the baseline? The baseline is the tree sha256; a
    design written before that holds the sha256 of SKILL.md, and for it only SKILL.md is compared."""
    return baseline not in (tree_sha256(skill_dir), sha256_of(skill_dir / SKILL_FILE))


def check_design(design: Path, name: str, skill_md: Path) -> tuple[list[str], str]:
    findings: list[str] = []
    meta, body = parse_frontmatter(design.read_text(encoding="utf-8"))
    if not meta:
        return [f"{design}: no frontmatter"], "unreadable"

    status, mode = meta.get("status"), meta.get("mode")
    if meta.get("type") != DESIGN_TYPE:
        findings.append(f"{design}: type is {meta.get('type')!r}, expected {DESIGN_TYPE!r}")
    if meta.get("skill") != name:
        findings.append(f"{design}: skill is {meta.get('skill')!r}, expected {name!r} (the folder name)")
    if status not in STATUSES:
        findings.append(f"{design}: status is {status!r}, expected one of {sorted(STATUSES)}")
    if mode not in MODES:
        findings.append(f"{design}: mode is {mode!r}, expected one of {sorted(MODES)}")

    baseline = meta.get("baseline")
    if mode == MODE_EXISTING and not (isinstance(baseline, str) and SHA256_HEX.match(baseline)):
        findings.append(f"{design}: mode is existing but baseline is not a sha256 hex digest")

    if status == STATUS_APPROVED:
        for ph in find_placeholders(body):
            findings.append(f"{design}: approved but placeholder left: {ph}")

    if status == STATUS_DRAFT:
        if mode == MODE_NEW and skill_md.exists():
            findings.append(f"{skill_md} exists while {DESIGN_FILE} is draft; approve the design first")
        if mode == MODE_EXISTING and isinstance(baseline, str) and SHA256_HEX.match(baseline):
            if not skill_md.is_file():
                findings.append(f"{skill_md} is gone while {DESIGN_FILE} is draft")
            elif skill_changed(skill_md.parent, baseline):
                findings.append(f"{skill_md.parent} changed while {DESIGN_FILE} is draft; approve the design first")
    return findings, str(status)


def check_skill_md(skill_dir: Path, name: str) -> list[str]:
    skill_md = skill_dir / SKILL_FILE
    text = skill_md.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(text)
    if not meta:
        return [f"{skill_md}: no frontmatter"]

    findings: list[str] = []
    unknown = sorted(set(meta) - ALLOWED_KEYS)
    if unknown:
        findings.append(f"{skill_md}: unknown frontmatter key(s): {', '.join(unknown)}")

    fm_name = meta.get("name")
    if not isinstance(fm_name, str) or not fm_name:
        findings.append(f"{skill_md}: name is missing or not a string")
    else:
        if not KEBAB.match(fm_name):
            findings.append(f"{skill_md}: name {fm_name!r} is not kebab-case")
        if len(fm_name) > NAME_MAX:
            findings.append(f"{skill_md}: name is {len(fm_name)} chars, max {NAME_MAX}")
        if fm_name != name:
            findings.append(f"{skill_md}: name {fm_name!r} does not match folder {name!r}")

    desc = meta.get("description")
    if not isinstance(desc, str) or not desc:
        findings.append(f"{skill_md}: description is missing or not a string")
    else:
        if len(desc) > DESCRIPTION_MAX:
            findings.append(f"{skill_md}: description is {len(desc)} chars, max {DESCRIPTION_MAX}")
        if "<" in desc or ">" in desc:
            findings.append(f"{skill_md}: description contains < or >")

    compat = meta.get("compatibility")
    if isinstance(compat, str) and len(compat) > COMPATIBILITY_MAX:
        findings.append(f"{skill_md}: compatibility is {len(compat)} chars, max {COMPATIBILITY_MAX}")

    for ph in find_placeholders(body):
        findings.append(f"{skill_md}: placeholder left: {ph}")

    refs_dir = skill_dir / REFERENCES_DIR
    if refs_dir.is_dir():
        for f in sorted(p for p in refs_dir.rglob("*") if p.is_file()):
            rel = f.relative_to(skill_dir).as_posix()
            if rel not in text:
                findings.append(f"{skill_md}: {rel} is never mentioned, so nothing triggers reading it")
    for mention in sorted(set(REF_MENTION.findall(text))):
        mention = mention.rstrip(".:")
        if any(c in mention for c in "<{*"):
            continue
        if not (skill_dir / mention).exists():
            findings.append(f"{skill_md}: mentions {mention}, which does not exist")
    return findings


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def check_evals(skill_dir: Path) -> list[str]:
    """Shape of <workspace>/evals/evals.json: skill-creator's schema plus `name`, `context` and
    `pass_threshold`. And of trigger_evals.json, when present."""
    name, workspace, _design = paths_for(skill_dir)
    path = workspace / EVALS_FILE
    try:
        data = read_json(path)
    except json.JSONDecodeError as e:
        return [f"{path}: not valid JSON: {e}"]
    if not isinstance(data, dict) or not isinstance(data.get("evals"), list):
        return [f"{path}: top level must be an object with an `evals` list"]

    findings: list[str] = []
    if data.get("skill_name") != name:
        findings.append(f"{path}: skill_name is {data.get('skill_name')!r}, expected {name!r}")
    threshold = data.get("pass_threshold", DEFAULT_THRESHOLD)
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 < threshold <= 1:
        findings.append(f"{path}: pass_threshold must be a number in (0, 1]")
    if not data["evals"]:
        findings.append(f"{path}: no cases")
    laws = data.get("covers")
    if not isinstance(laws, dict) or not laws:
        findings.append(f"{path}: covers must map each law of the model to one line naming it")
        laws = {}
    for key, line in laws.items():
        if not KEBAB.match(key) or not _is_text(line):
            findings.append(f"{path}: covers entry {key!r} needs a kebab-case key and a line naming the law")
    covered: set[str] = set()

    names: set[str] = set()
    ids: set[int] = set()
    for i, case in enumerate(data["evals"]):
        where = f"{path}: case {i}"
        if not isinstance(case, dict):
            findings.append(f"{where}: not an object")
            continue
        cid = case.get("id")
        if isinstance(cid, bool) or not isinstance(cid, int):
            findings.append(f"{where}: id must be an integer")
        elif cid in ids:
            findings.append(f"{where}: duplicate id {cid}")
        else:
            ids.add(cid)
        cname = case.get("name")
        if not isinstance(cname, str) or not KEBAB.match(cname):
            findings.append(f"{where}: name must be kebab-case (it names the run directory)")
        elif cname in names:
            findings.append(f"{where}: duplicate name {cname!r}")
        else:
            names.add(cname)
        if not _is_text(case.get("prompt")):
            findings.append(f"{where}: prompt is missing or blank")
        for key in ("context", "expected_output"):
            if key in case and not isinstance(case[key], str):
                findings.append(f"{where}: {key} must be a string")
        files = case.get("files", [])
        if not isinstance(files, list) or any(not _is_text(f) for f in files):
            findings.append(f"{where}: files must be a list of paths")
        else:
            for f in files:
                if not (workspace / f).exists():
                    findings.append(f"{where}: file {f} does not exist (paths are relative to {workspace.name}/)")
        keys = case.get("covers")
        if not isinstance(keys, list) or not keys or any(not isinstance(k, str) for k in keys):
            findings.append(f"{where}: covers must list the law(s) the case tests")
        else:
            for k in keys:
                if k not in laws:
                    findings.append(f"{where}: covers {k!r} is not a key of the covers map")
            covered.update(keys)
        expectations = case.get("expectations")
        if not isinstance(expectations, list) or not expectations:
            findings.append(f"{where}: expectations must be a non-empty list")
        elif any(not _is_text(e) for e in expectations):
            findings.append(f"{where}: expectations hold a blank or non-string item")

    for key in laws:
        if key not in covered:
            findings.append(f"{path}: law {key!r} has no case; a law with none is a rule without a detector")

    trigger = workspace / TRIGGER_FILE
    if trigger.is_file():
        try:
            items = read_json(trigger)
        except json.JSONDecodeError as e:
            return findings + [f"{trigger}: not valid JSON: {e}"]
        if not isinstance(items, list) or not items:
            findings.append(f"{trigger}: must be a non-empty list of {{query, should_trigger}}")
        else:
            for i, item in enumerate(items):
                if not isinstance(item, dict) or not _is_text(item.get("query")) or not isinstance(
                    item.get("should_trigger"), bool
                ):
                    findings.append(f"{trigger}: item {i} needs a query string and a should_trigger boolean")
    return findings


def collect_findings(skill_dir: Path) -> tuple[list[str], str]:
    """Every finding `check` reports, and the design status. Shared with `status`."""
    name, _workspace, design = paths_for(skill_dir)
    skill_md = skill_dir / SKILL_FILE

    findings: list[str] = []
    status = "absent"
    if not skill_md.is_file() and not design.is_file():
        findings.append(f"nothing to check: neither {skill_md} nor {design} exists")
    if design.is_file():
        design_findings, status = check_design(design, name, skill_md)
        findings += design_findings
    if skill_md.is_file():
        findings += check_skill_md(skill_dir, name)
    if (_workspace / EVALS_FILE).is_file():
        findings += check_evals(skill_dir)
    return findings, status


def cmd_check(args: argparse.Namespace) -> int:
    skill_dir = Path(args.skill_dir)
    findings, status = collect_findings(skill_dir)
    for f in findings:
        print(f"ERROR: {f}")
    if findings:
        return 1
    print(f"OK: {skill_dir} (design: {status})")
    return 0


# --------------------------------------------------------------------------- iterate
#
# One iteration is one run of every case against the skill as it is on disk now. The layout is
# skill-creator's: iteration-N/eval-<name>/<config>/run-1/{outputs/, transcript.md, grading.json}.
# The hashes in run.json tie the iteration to the exact skill and cases it ran.

TASK_TEMPLATE = """# Eval task: {case} / {config}

You are running one test case of an agent skill. Behave exactly as you would in a real session.

- Skill: {skill}
- Working directory: {outputs}
  Treat it as the project root. Files the case starts from are already there.
- Read only the working directory{skill_scope}. Do not read anything else in the workspace.
- Keep every temporary file (screenshots, scratch scripts) inside {run_dir}. Other runs work in
  parallel: a shared temp or scratchpad folder gets overwritten.

## Situation before the message

{context}

## The user's message

{prompt}

## When you are done

Reply to this one message as you would in a real session, then stop: there is no next turn.
If you would ask the user something, ask it and stop.
Write {transcript} with two sections: `## Steps` (what you did, one line per tool call or
decision, with commands and their key output) and `## Reply` (your final message, verbatim).
"""


def iteration_dirs(workspace: Path) -> list[Path]:
    found = []
    for d in workspace.glob(f"{ITERATION_PREFIX}*"):
        suffix = d.name[len(ITERATION_PREFIX) :]
        if d.is_dir() and suffix.isdigit():
            found.append((int(suffix), d))
    return [d for _n, d in sorted(found)]


def failed_cases(iteration: Path) -> set[str]:
    bench = iteration / BENCHMARK_FILE
    return set(failing_cases(read_json(bench))) if bench.is_file() else set()


def sample(data: dict, previous: Path | None, workspace: Path) -> list[dict]:
    """One case per law, in the order of the covers map, the first by id that covers it; plus every
    case that failed with the skill in the previous iteration, and every case that was not in the
    cases file when it ran (new or renamed).
    A wrong model shows in one case per law; the rest are regressions that rerun when they matter."""
    cases = sorted(data["evals"], key=lambda c: c["id"])
    picked: set[str] = set()
    for law in data["covers"]:
        if not any(law in c["covers"] for c in cases if c["name"] in picked):
            first = next(c for c in cases if law in c["covers"])
            picked.add(first["name"])
    if previous is not None:
        # A case counts as new when it is absent from the previous run's cases or its hash changed.
        recorded = read_json(previous / RUN_MANIFEST).get("case_sha256", {})
        now = case_hashes(workspace)
        picked |= failed_cases(previous)
        picked |= {c["name"] for c in cases if recorded.get(c["name"]) != now[c["name"]]}
    return [c for c in cases if c["name"] in picked]


# What a run depends on: what a case gives the executor and what the grader checks. Not `covers`
# (it only picks cases) and not `pass_threshold` (it only reads the result), so editing those
# leaves a run fresh. The start states under evals/files/ do count.
RUN_FIELDS = ("id", "name", "context", "prompt", "expected_output", "files", "expectations")


def case_hashes(workspace: Path) -> dict[str, str]:
    out = {}
    for case in read_json(workspace / EVALS_FILE)["evals"]:
        canon = json.dumps({k: case.get(k) for k in RUN_FIELDS}, sort_keys=True, ensure_ascii=False)
        state = workspace / CASE_FILES_DIR / case["name"]
        out[case["name"]] = hashlib.sha256(
            canon.encode("utf-8") + b"\0" + (tree_sha256(state) if state.is_dir() else "").encode()).hexdigest()
    return out


def current_hashes(skill_dir: Path, workspace: Path) -> dict:
    cases = case_hashes(workspace)
    joined = "\n".join(f"{n}={h}" for n, h in sorted(cases.items()))
    return {"skill_sha256": tree_sha256(skill_dir),
            "evals_sha256": hashlib.sha256(joined.encode("utf-8")).hexdigest()}


def cmd_iterate(args: argparse.Namespace) -> int:
    skill_dir = Path(args.skill_dir)
    name, workspace, _design = paths_for(skill_dir)
    if not (skill_dir / SKILL_FILE).is_file():
        print(f"ERROR: {skill_dir / SKILL_FILE} does not exist; write the skill first")
        return 1
    if not (workspace / EVALS_FILE).is_file():
        print(f"ERROR: {workspace / EVALS_FILE} does not exist; seed the cases first")
        return 1
    findings = check_evals(skill_dir)
    if findings:
        for f in findings:
            print(f"ERROR: {f}")
        return 1

    snapshot = workspace / SNAPSHOT_DIR
    configs = [CONFIG_WITH]
    baseline_note = None
    if args.inline:
        baseline_note = "inline run: no baseline, as in skill-creator without sub-agents"
    elif args.no_baseline:
        baseline_note = "skipped with --no-baseline"
    else:
        configs.append(CONFIG_OLD if snapshot.is_dir() else CONFIG_WITHOUT)

    existing = iteration_dirs(workspace)
    number = int(existing[-1].name[len(ITERATION_PREFIX) :]) + 1 if existing else 1
    iteration = workspace / f"{ITERATION_PREFIX}{number}"
    data = read_json(workspace / EVALS_FILE)
    selected = data["evals"] if args.all else sample(data, existing[-1] if existing else None, workspace)

    tasks = []
    for case in selected:
        eval_dir = iteration / f"{EVAL_PREFIX}{case['name']}"
        # No expectations here: this file sits next to the executor's working directory.
        write_json(eval_dir / METADATA_FILE, {"eval_id": case["id"], "eval_name": case["name"],
                                              "prompt": case["prompt"], "assertions": []})
        for config in configs:
            run_dir = eval_dir / config / RUN_DIR
            outputs = run_dir / OUTPUTS_DIR
            state = workspace / CASE_FILES_DIR / case["name"]
            if state.is_dir():
                shutil.copytree(state, outputs)
            else:
                outputs.mkdir(parents=True)
            for f in case.get("files", []):
                src = workspace / f
                if not str(Path(f).as_posix()).startswith(f"{CASE_FILES_DIR.as_posix()}/{case['name']}/"):
                    dst = outputs / Path(f).name
                    if src.is_dir():
                        shutil.copytree(src, dst, dirs_exist_ok=True)
                    else:
                        shutil.copy2(src, dst)
            skill = {CONFIG_WITH: skill_dir.resolve(), CONFIG_OLD: snapshot.resolve()}.get(config)
            task = TASK_TEMPLATE.format(
                case=case["name"],
                config=config,
                skill=f"{skill.as_posix()} — read its SKILL.md and follow it" if skill else
                "none — work without any skill",
                outputs=outputs.resolve().as_posix(),
                skill_scope=" and the skill folder" if skill else "",
                context=case.get("context") or "None.",
                prompt=case["prompt"],
                transcript=(run_dir / TRANSCRIPT_FILE).resolve().as_posix(),
                run_dir=run_dir.resolve().as_posix(),
            )
            (run_dir / TASK_FILE).write_text(task, encoding="utf-8")
            tasks.append(run_dir / TASK_FILE)

    write_json(iteration / RUN_MANIFEST, {
        "skill_name": name,
        "skill_path": skill_dir.resolve().as_posix(),
        **current_hashes(skill_dir, workspace),
        "configurations": configs,
        "scope": "all" if args.all else "sample",
        "selected": [c["name"] for c in selected],
        "cases": [c["name"] for c in data["evals"]],
        "case_sha256": case_hashes(workspace),
        "baseline_note": baseline_note,
        "isolated": not args.inline,
        "created": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    scope = "all" if args.all else f"sample of {len(data['evals'])}"
    print(f"created {iteration} ({len(selected)} case(s), {scope} × {', '.join(configs)})")
    if baseline_note:
        print(f"baseline: {baseline_note}")
    print("tasks:")
    for t in tasks:
        print(f"  {t.resolve().as_posix()}")
    return 0


# --------------------------------------------------------------------------- timing


def cmd_timing(args: argparse.Namespace) -> int:
    """timing.json from a sub-agent's completion notice: the only place tokens and duration appear."""
    _name, workspace, _design = paths_for(Path(args.skill_dir))
    iterations = iteration_dirs(workspace)
    if not iterations:
        print(f"ERROR: no {ITERATION_PREFIX}N in {workspace}; run skill.py iterate first")
        return 1
    run_dir = iterations[-1] / f"{EVAL_PREFIX}{args.case}" / args.config / RUN_DIR
    if not run_dir.is_dir():
        print(f"ERROR: {run_dir} does not exist; check the case name and configuration")
        return 1
    write_json(run_dir / "timing.json", {"total_tokens": args.tokens, "duration_ms": args.ms,
                                         "total_duration_seconds": round(args.ms / 1000, 1)})
    print(f"wrote {run_dir / 'timing.json'}")
    return 0


# --------------------------------------------------------------------------- bench
#
# Port of skill-creator's scripts/aggregate_benchmark.py (Apache-2.0, see NOTICE): same
# benchmark.json schema, plus the hashes, threshold, isolation flag and trigger results that
# `status` needs. Unlike the original it fails, instead of warning, on a missing grading.json.


def calculate_stats(values: list[float]) -> dict:
    if not values:
        return {"mean": 0.0, "stddev": 0.0, "min": 0.0, "max": 0.0}
    n = len(values)
    mean = sum(values) / n
    stddev = math.sqrt(sum((x - mean) ** 2 for x in values) / (n - 1)) if n > 1 else 0.0
    return {k: round(v, 4) for k, v in
            {"mean": mean, "stddev": stddev, "min": min(values), "max": max(values)}.items()}


def load_runs(iteration: Path, configs: list[str]) -> tuple[list[dict], list[str]]:
    runs, missing = [], []
    for eval_dir in sorted(iteration.glob(f"{EVAL_PREFIX}*")):
        meta = read_json(eval_dir / METADATA_FILE)
        for config in configs:
            run_dir = eval_dir / config / RUN_DIR
            grading_file = run_dir / GRADING_FILE
            if not grading_file.is_file():
                missing.append(grading_file.relative_to(iteration).as_posix())
                continue
            g = read_json(grading_file)
            summary = g.get("summary", {})
            timing = g.get("timing", {})
            seconds, tokens = timing.get("total_duration_seconds", 0.0), 0
            if (run_dir / "timing.json").is_file():
                t = read_json(run_dir / "timing.json")
                seconds = seconds or t.get("total_duration_seconds", 0.0)
                tokens = t.get("total_tokens", 0)
            metrics = g.get("execution_metrics", {})
            notes_summary = g.get("user_notes_summary", {})
            runs.append({
                "eval_id": meta["eval_id"],
                "eval_name": meta["eval_name"],
                "configuration": config,
                "run_number": 1,
                "result": {
                    "pass_rate": summary.get("pass_rate", 0.0),
                    "passed": summary.get("passed", 0),
                    "failed": summary.get("failed", 0),
                    "total": summary.get("total", 0),
                    "time_seconds": seconds,
                    "tokens": tokens,
                    "tool_calls": metrics.get("total_tool_calls", 0),
                    "errors": metrics.get("errors_encountered", 0),
                },
                "expectations": g.get("expectations", []),
                "notes": [n for k in ("uncertainties", "needs_review", "workarounds")
                          for n in notes_summary.get(k, [])],
                "eval_feedback": g.get("eval_feedback", {}),
            })
    return runs, missing


def summarize(runs: list[dict], configs: list[str]) -> dict:
    summary = {}
    for config in configs:
        mine = [r["result"] for r in runs if r["configuration"] == config]
        summary[config] = {
            "pass_rate": calculate_stats([r["pass_rate"] for r in mine]),
            "time_seconds": calculate_stats([r["time_seconds"] for r in mine]),
            "tokens": calculate_stats([r["tokens"] for r in mine]),
        }
    primary = summary[configs[0]]
    base = summary[configs[1]] if len(configs) > 1 else None

    def delta(metric: str, fmt: str) -> str:
        return format(primary[metric]["mean"] - base[metric]["mean"], fmt) if base else "—"

    summary["delta"] = {"pass_rate": delta("pass_rate", "+.2f"),
                        "time_seconds": delta("time_seconds", "+.1f"),
                        "tokens": delta("tokens", "+.0f")}
    return summary


def trigger_summary(workspace: Path, iteration: Path, reason: str | None) -> dict:
    if not (workspace / TRIGGER_FILE).is_file():
        return {"status": "none", "reason": f"no {TRIGGER_FILE.as_posix()}"}
    result = iteration / TRIGGERS_RESULT
    if result.is_file():
        data = read_json(result)
        return {"status": "run", "summary": data.get("summary", {}), "results": data.get("results", [])}
    return {"status": "not run", "reason": reason or "no claude -p on this harness"}


def benchmark_markdown(bench: dict) -> str:
    meta, summary = bench["metadata"], bench["run_summary"]
    configs = meta["configurations"]
    head = "| Metric | " + " | ".join(c.replace("_", " ").title() for c in configs) + " | Delta |"
    lines = [
        f"# Skill Benchmark: {meta['skill_name']}", "",
        f"**Date**: {meta['timestamp']}",
        f"**Evals**: {len(meta['evals_run'])} · **Isolated**: {meta['isolated']} · "
        f"**Threshold**: {meta['pass_threshold']}", "",
        "## Summary", "", head, "|---" * (len(configs) + 2) + "|",
    ]
    for metric, label, fmt in (("pass_rate", "Pass Rate", "{:.0%}"), ("time_seconds", "Time", "{:.1f}s"),
                               ("tokens", "Tokens", "{:.0f}")):
        cells = [fmt.format(summary[c][metric]["mean"]) for c in configs]
        lines.append(f"| {label} | " + " | ".join(cells) + f" | {summary['delta'][metric]} |")
    lines += ["", "## Case × expectation", "", "| Case | Config | Expectation | Result | Evidence |",
              "|---|---|---|---|---|"]
    for r in bench["runs"]:
        for e in r["expectations"]:
            evidence = " ".join(str(e.get("evidence", "")).split()).replace("|", "\\|")
            text = str(e.get("text", "")).replace("|", "\\|")
            lines.append(f"| {r['eval_name']} | {r['configuration']} | {text} | "
                         f"{'pass' if e.get('passed') else 'FAIL'} | {evidence} |")
    trig = meta["triggers"]
    lines += ["", "## Triggers", "", f"{trig['status']}" + (f": {trig['reason']}" if trig.get("reason") else "")]
    for t in trig.get("results", []):
        lines.append(f"- {'pass' if t.get('pass') else 'FAIL'} · {t.get('triggers')}/{t.get('runs')} · "
                     f"should_trigger={t.get('should_trigger')} · {t.get('query', '')[:80]}")
    lines += ["", "## Case feedback", ""]
    feedback = [(r, s) for r in bench["runs"] for s in r.get("eval_feedback", {}).get("suggestions", [])]
    if not feedback:
        lines.append("None.")
    for r, s in feedback:
        about = f" — on \"{s['assertion']}\"" if s.get("assertion") else ""
        lines.append(f"- {r['eval_name']} / {r['configuration']}{about}: {s.get('reason', '')}")
    if bench.get("notes"):
        lines += ["", "## Notes", ""] + [f"- {n}" for n in bench["notes"]]
    return "\n".join(lines) + "\n"


def failing_cases(bench: dict) -> list[str]:
    return sorted({r["eval_name"] for r in bench["runs"]
                   if r["configuration"] == CONFIG_WITH and r["result"]["failed"]})


def cmd_bench(args: argparse.Namespace) -> int:
    skill_dir = Path(args.skill_dir)
    name, workspace, _design = paths_for(skill_dir)
    iterations = iteration_dirs(workspace)
    if not iterations:
        print(f"ERROR: no {ITERATION_PREFIX}N in {workspace}; run skill.py iterate first")
        return 1
    iteration = iterations[-1]
    manifest = read_json(iteration / RUN_MANIFEST)
    now = current_hashes(skill_dir, workspace)
    stale = [k for k in now if manifest.get(k) != now[k]]
    if stale:
        print(f"ERROR: {iteration.name} is stale ({', '.join(stale)} changed since iterate); run iterate again")
        return 1

    configs = manifest["configurations"]
    runs, missing = load_runs(iteration, configs)
    if missing:
        for m in missing:
            print(f"ERROR: {iteration.name}/{m} is missing; grade that run first")
        return 1
    for r in runs:
        for e in r["expectations"]:
            if not {"text", "passed", "evidence"} <= set(e):
                print(f"ERROR: eval-{r['eval_name']}/{r['configuration']}: an expectation lacks text/passed/evidence")
                return 1

    data = read_json(workspace / EVALS_FILE)
    bench = {
        "metadata": {
            "skill_name": name,
            "skill_path": manifest["skill_path"],
            "executor_model": args.executor_model,
            "analyzer_model": args.executor_model,
            "timestamp": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "evals_run": [c["id"] for c in data["evals"] if c["name"] in manifest.get("selected", [])],
            "scope": manifest.get("scope", "all"),
            "runs_per_configuration": 1,
            "configurations": configs,
            "baseline_note": manifest.get("baseline_note"),
            "skill_sha256": manifest["skill_sha256"],
            "evals_sha256": manifest["evals_sha256"],
            "isolated": manifest["isolated"],
            "pass_threshold": data.get("pass_threshold", DEFAULT_THRESHOLD),
            "triggers": trigger_summary(workspace, iteration, args.triggers_reason),
        },
        "runs": runs,
        "run_summary": summarize(runs, configs),
        "notes": args.note or [],
    }
    write_json(iteration / BENCHMARK_FILE, bench)
    (iteration / BENCHMARK_MD).write_text(benchmark_markdown(bench), encoding="utf-8")
    rate = bench["run_summary"][CONFIG_WITH]["pass_rate"]["mean"]
    print(f"wrote {iteration / BENCHMARK_FILE} and {BENCHMARK_MD}")
    print(f"{CONFIG_WITH}: pass rate {rate:.0%} (threshold {bench['metadata']['pass_threshold']:.0%})")
    for c in failing_cases(bench):
        print(f"  failing: {c}")
    return 0


# --------------------------------------------------------------------------- status
#
# The step is the first artifact that is missing or not ready. Computed here so the agent
# asks instead of reasoning it out, and gets the same answer in every session.

STEP_START = "start"
STEP_DESIGN = "design"
STEP_APPROVAL = "approval"
STEP_WRITE = "write"
STEP_EVALS = "evals"
STEP_RUN = "run"
STEP_FIX = "fix"
STEP_DONE = "done"


def ask_before_run(skill_dir: Path, workspace: Path) -> str:
    """A run is N sub-agents, so starting one is the user's call: the question, with its cost."""
    data = read_json(workspace / EVALS_FILE)
    existing = iteration_dirs(workspace)
    k, n = len(sample(data, existing[-1] if existing else None, workspace)), len(data["evals"])
    return (f"ask the user before starting it — `run` ★ sample: {k * 2} sub-agents ({k} of {n} cases × 2 "
            f"configurations) / `run --all`: {n * 2} / `not now` (halve each with --no-baseline); "
            f"on an answer: skill.py iterate {skill_dir} [--all]")


def run_state(skill_dir: Path, workspace: Path) -> tuple[str, str] | None:
    """None when the latest iteration is fresh, benchmarked and at or above the threshold;
    otherwise (step, what to do)."""
    iterations = iteration_dirs(workspace)
    if not iterations:
        return STEP_RUN, f"no run yet; {ask_before_run(skill_dir, workspace)}"
    iteration = iterations[-1]
    manifest = read_json(iteration / RUN_MANIFEST)
    now = current_hashes(skill_dir, workspace)
    stale = [k.replace("_sha256", "") for k in now if manifest.get(k) != now[k]]
    if stale:
        return STEP_RUN, f"{iteration.name} is stale ({', '.join(stale)} changed); {ask_before_run(skill_dir, workspace)}"
    if not (iteration / BENCHMARK_FILE).is_file():
        ungraded = [p for p in iteration.glob(f"{EVAL_PREFIX}*/*/{RUN_DIR}") if not (p / GRADING_FILE).is_file()]
        return STEP_RUN, (f"{iteration.name}: {len(ungraded)} run(s) not graded; execute and grade them, "
                          f"then skill.py bench {skill_dir}")
    bench = read_json(iteration / BENCHMARK_FILE)
    if bench["metadata"].get("skill_sha256") != now["skill_sha256"]:
        return STEP_RUN, f"{iteration.name}/benchmark.json is stale; run skill.py bench {skill_dir}"
    rate = bench["run_summary"][CONFIG_WITH]["pass_rate"]["mean"]
    # The current threshold: lowering it is the user's call and needs no new run.
    threshold = read_json(workspace / EVALS_FILE).get("pass_threshold", DEFAULT_THRESHOLD)
    if rate < threshold:
        return STEP_FIX, (f"{iteration.name}: pass rate {rate:.0%} below {threshold:.0%}; failing: "
                          f"{', '.join(failing_cases(bench))} — show the evidence, the user decides "
                          f"whether the skill or the case is wrong")
    return None


def compute_step(skill_dir: Path) -> tuple[str, str, str]:
    """Return (design line, step, what to do)."""
    _name, workspace, design = paths_for(skill_dir)
    skill_md = skill_dir / SKILL_FILE

    if not design.is_file():
        todo = f"run skill.py new {skill_dir}"
        if skill_md.is_file():
            todo += " (existing skill: audit mode)"
        return "absent", STEP_START, todo

    meta, body = parse_frontmatter(design.read_text(encoding="utf-8"))
    status, mode = meta.get("status"), meta.get("mode")
    design_line = f"{status} ({mode})"

    if status == STATUS_DRAFT:
        left = find_placeholders(body)
        if left:
            return design_line, STEP_DESIGN, f"fill the design: {len(left)} placeholder(s) left"
        return design_line, STEP_APPROVAL, "offer the design for approval"

    if status == STATUS_APPROVED:
        unwritten = (mode == MODE_NEW and not skill_md.is_file()) or (
            mode == MODE_EXISTING and skill_md.is_file() and not skill_changed(skill_dir, str(meta.get("baseline")))
        )
        if unwritten:
            return design_line, STEP_WRITE, "write the skill files from the design"
        if skill_md.is_file() and not (workspace / EVALS_FILE).is_file():
            return design_line, STEP_EVALS, (f"seed {workspace.name}/{EVALS_FILE.as_posix()} "
                                             f"from design section 7")

    findings, _status = collect_findings(skill_dir)
    if findings:
        return design_line, STEP_FIX, f"{len(findings)} finding(s); run skill.py check {skill_dir}"
    if status == STATUS_APPROVED and skill_md.is_file():
        pending = run_state(skill_dir, workspace)
        if pending:
            return design_line, *pending
        manifest = read_json(iteration_dirs(workspace)[-1] / RUN_MANIFEST)
        notes = [] if manifest["isolated"] else ["(not isolated)"]
        if manifest.get("scope") == "sample":
            total = len(read_json(workspace / EVALS_FILE)["evals"])
            notes.append(f"(sample: {len(manifest['selected'])} of {total} cases; run --all before finalizing)")
        if notes:
            return design_line, STEP_DONE, " ".join(notes) + " nothing left; the workspace can be deleted"
    return design_line, STEP_DONE, "nothing left; the workspace can be deleted"


def cmd_status(args: argparse.Namespace) -> int:
    skill_dir = Path(args.skill_dir)
    name, _workspace, _design = paths_for(skill_dir)
    design_line, step, todo = compute_step(skill_dir)
    print(f"skill: {name}")
    print(f"design: {design_line}")
    print(f"step: {step} — {todo}")
    return 0


# --------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd, func, text in (
        ("new", cmd_new, "create the design file in the sibling workspace"),
        ("check", cmd_check, "validate the skill, its design and its cases"),
        ("status", cmd_status, "print the current step, computed from disk"),
        ("reopen", cmd_reopen, "set an approved design back to draft, re-recording the baseline"),
        ("iterate", cmd_iterate, "lay out the next run and write one task per case and config"),
        ("bench", cmd_bench, "aggregate the graded runs of the latest iteration"),
        ("timing", cmd_timing, "write timing.json for one run from a sub-agent's completion notice"),
    ):
        p = sub.add_parser(cmd, help=text)
        p.add_argument("skill_dir")
        p.set_defaults(func=func)
        if cmd == "iterate":
            p.add_argument("--inline", action="store_true",
                           help="no sub-agents: cases run in this session, marked not isolated, no baseline")
            p.add_argument("--no-baseline", action="store_true", help="run with the skill only")
            p.add_argument("--all", action="store_true",
                           help="every case, not the sample of one per law plus failed and new ones")
        if cmd == "timing":
            p.add_argument("case")
            p.add_argument("--config", default=CONFIG_WITH)
            p.add_argument("--tokens", type=int, required=True)
            p.add_argument("--ms", type=int, required=True)
        if cmd == "bench":
            p.add_argument("--executor-model", default="<model-name>")
            p.add_argument("--triggers-reason", default=None,
                           help="why trigger cases were not run, when triggers.json is absent")
            p.add_argument("--note", action="append", help="an analyst note; repeatable")

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
