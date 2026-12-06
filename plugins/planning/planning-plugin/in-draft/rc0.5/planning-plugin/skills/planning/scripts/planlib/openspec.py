"""The rules of `openspec validate --strict` for one spec file of the plugin, ported by hand from
OpenSpec 2.2.0.

A spec file of the plugin is a delta that adds a capability: `## Purpose`, then `## ADDED
Requirements`. OpenSpec checks such a file with `validateChangeDeltaSpecs`
(src/core/validation/validator.ts:175) and the Purpose with the main spec's rule; `--strict` fails
on every ERROR and WARNING, never on INFO (validator.ts:1057-1075).

A new OpenSpec version is taken in this file alone: each function names the TypeScript it ports,
as `file:lines` under src/core/ of OpenSpec 2.2.0, to be read again against the new sources. A
regex holding `\\b` or `\\w` is compiled with re.ASCII, as JavaScript reads them without the `u`
flag; `\\s` is Unicode in both. Lengths count code points, where JavaScript counts UTF-16 units:
they differ only outside the Basic Multilingual Plane.

Not ported: scenario loss and merge conflicts against a main spec, the main-spec parser, and
everything about a change folder.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

OPENSPEC_VERSION = "2.2.0"
MIN_PURPOSE_LENGTH = 50  # validation/constants.ts:7
MAX_REQUIREMENT_TEXT_LENGTH = 500  # validation/constants.ts:11
DELTA_TITLES = ("added requirements", "modified requirements", "removed requirements", "renamed requirements")

# parsers/requirement-blocks.ts:48; parsers/requirement-text.ts:18-34
REQUIREMENT_HEADER = re.compile(r"^###\s*Requirement:\s*(.+)\s*$", re.I)
SECTION_HEADER = re.compile(r"^(##)\s+(.+)$")
TOP_LEVEL_HEADER = re.compile(r"^##\s+")
STRAY_HEADER = re.compile(r"^###\s+(.+?)\s*$")
HEADER_LINE = re.compile(r"^#{1,6}\s")
METADATA_LINE = re.compile(r"^\*\*[^*]+\*\*:")
SCENARIO_HEADER = re.compile(r"^####\s+")
SCENARIO_BODY_END = re.compile(r"^#{1,4}\s")
SCENARIO_LABEL = re.compile(r"^Scenario:\s*", re.I)
SHALL_OR_MUST = re.compile(r"\b(SHALL|MUST)\b", re.ASCII)
BOLD_TRIGGER = re.compile(r"(?:\*\*|__)(?:WHEN|GIVEN):?(?:\*\*|__)", re.I)
BARE_TRIGGER = re.compile(r"\b(?:WHEN|GIVEN)\b", re.ASCII)
BOLD_OUTCOME = re.compile(r"(?:\*\*|__)THEN:?(?:\*\*|__)", re.I)
BARE_OUTCOME = re.compile(r"\bTHEN\b", re.ASCII)
UNRECOGNIZED_DELTA = re.compile(r"\brequirements?$", re.I | re.ASCII)
NAMELESS = re.compile(r"^requirement:?$", re.I)
# parsers/requirement-blocks.ts:586, 632-633
REMOVED_BULLET = re.compile(r"^\s*[-*+]\s*`?###\s*Requirement:\s*(.+?)`?\s*$")
RENAME_FROM = re.compile(r"^\s*[-*+]?\s*FROM:\s*`?###\s*Requirement:\s*(.+?)`?\s*$")
RENAME_TO = re.compile(r"^\s*[-*+]?\s*TO:\s*`?###\s*Requirement:\s*(.+?)`?\s*$")
# Python's Unicode \w stands for [\p{L}\p{N}_] (requirement-blocks.ts:393).
FRONTMATTER_KEY = re.compile(r"""^(?:"[^"]+"|'[^']+'|[\w.-]+)\s*:(?:\s|$)""")
FRONTMATTER_SECTION = re.compile(r"^#{2,6}(?:\s|$)")
FENCE_OPEN = re.compile(r"^\s*(`{3,}|~{3,})(.*)")
FENCE_CLOSE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
# validation/purpose-placeholder.ts:60-72; a letter, digit, mark or `_` ends no word.
PURPOSE_HEADER = re.compile(r"^##\s+Purpose(?:[ \t]+#+)?\s*$", re.I)
_WORD_END = r"(?![^\W]|[̀-ͯ])"
MARKER_SHOUTED = re.compile(r"^(?:TBD|TODO)" + _WORD_END)
MARKER_PUNCTUATED = re.compile(r"^(?:TBD|TODO)" + _WORD_END + r"(?=[ \t]*(?:$|\n|[:\-–—.,;()\[\]{}]))", re.I)

DROPPED_ADVICE = "is not carried into the main spec by archive. Move it into a requirement, or into research.md or a design/ decision."
SHALL_HINT = 'in the requirement body, not only in the header. Move the SHALL/MUST statement to the line immediately after the "### Requirement: ..." header.'
RFC_2119 = " (RFC 2119 best practice for English specs)"


@dataclass(frozen=True)
class Issue:
    level: str  # "ERROR", "WARNING" or "INFO"
    line: int | None  # 1-based, in the file as written
    message: str


@dataclass(frozen=True)
class Block:
    name: str
    line: int  # the header's line, 1-based
    raw: str  # the header line and its body, trailing whitespace stripped


@dataclass(frozen=True)
class Section:
    title: str  # as written, closing run stripped
    index: int  # the header line, 0-based
    end: int  # the line after the body, 0-based


# Every `line` below is 1-based, in the file as written, as Block.line is.
@dataclass(frozen=True)
class Removal:
    name: str
    line: int
    bullet: bool  # written as a bullet line, not as a `### Requirement:` header


@dataclass(frozen=True)
class Rename:
    old: str
    new: str
    line: int  # the FROM: line


@dataclass(frozen=True)
class Unpaired:
    side: str  # "FROM" or "TO"
    name: str
    line: int


@dataclass(frozen=True)
class Delta:
    """A spec file as parseDeltaSpec reads it (parsers/requirement-blocks.ts:237-298)."""

    added: list[Block]
    modified: list[Block]
    removed: list[Removal]
    removed_blocks: list[Block]
    renamed: list[Rename]
    unpaired: list[Unpaired]
    present: list[str]  # the delta sections found, "## ADDED Requirements" …, in the order ADDED, MODIFIED, REMOVED, RENAMED
    skipped: list[tuple[int, str, str]]  # (line, header text, section title) under ADDED and MODIFIED, by line


def normalize(text: str) -> str:
    """Strip one leading BOM and read every line end as `\\n` (parsers/requirement-blocks.ts:217-221)."""
    if text.startswith("﻿"):
        text = text[1:]
    return re.sub(r"\r\n?", "\n", text)


def frontmatter_end(lines: list[str]) -> int:
    """The line after a frontmatter block, or 0 when the file has none; the block is opaque
    (parsers/requirement-blocks.ts:393-419)."""
    if not lines or lines[0].rstrip() != "---":
        return 0
    saw_key = saw_comment = False
    for i in range(1, len(lines)):
        line = lines[i]
        if FRONTMATTER_SECTION.match(line) or REQUIREMENT_HEADER.match(line):
            return 0
        if line.rstrip() == "---":
            return i + 1 if saw_key or not saw_comment else 0
        if saw_key or not line.strip():
            continue
        if line.lstrip().startswith("#"):
            saw_comment = True
            continue
        if not FRONTMATTER_KEY.match(line):
            return 0
        saw_key = True
    return 0


def fence_mask(lines: list[str]) -> list[bool]:
    """True for every line inside a fenced block, both fence lines included (parsers/code-fence.ts:16-71)."""
    mask = [False] * len(lines)
    active: tuple[str, int] | None = None
    for i, line in enumerate(lines):
        if active is None:
            m = FENCE_OPEN.match(line)
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
                active = (m.group(1)[0], len(m.group(1)))
                mask[i] = True
            continue
        mask[i] = True
        m = FENCE_CLOSE.match(line)
        if m and m.group(1)[0] == active[0] and len(m.group(1)) >= active[1]:
            active = None
    return mask


def mask_comments(lines: list[str], mask: list[bool]) -> list[str]:
    """The lines with every HTML comment turned into spaces; fenced lines keep their text
    (parsers/requirement-blocks.ts:383-391)."""
    joined = "\n".join("" if mask[i] else line for i, line in enumerate(lines))
    blanked = re.sub(r"<!--.*?(?:--!?>|\Z)", lambda m: re.sub(r"[^\n]", " ", m.group(0)), joined, flags=re.S).split("\n")
    return [line if mask[i] else blanked[i] for i, line in enumerate(lines)]


def strip_closing(title: str) -> str:
    """An ATX heading's title without its closing run of `#` (parsers/requirement-blocks.ts:23-25)."""
    return re.sub(r"[ \t]+#+[ \t]*$", "", title).strip()


def sections(lines: list[str], mask: list[bool]) -> list[Section]:
    """Every `## ` section in file order, repeated titles kept (parsers/requirement-blocks.ts:465-501)."""
    starts = [(i, strip_closing(m.group(2))) for i, line in enumerate(lines) if not mask[i] and (m := SECTION_HEADER.match(line))]
    return [Section(title, i, starts[k + 1][0] if k + 1 < len(starts) else len(lines)) for k, (i, title) in enumerate(starts)]


def _prepare(text: str) -> tuple[list[str], list[bool]]:
    """The lines as OpenSpec reads them: normalized, the frontmatter blanked (the line count kept),
    and their fence mask (parsers/requirement-blocks.ts:237-243)."""
    lines = normalize(text).split("\n")
    end = frontmatter_end(lines)
    lines[:end] = [""] * end
    return lines, fence_mask(lines)


def _blocks(lines: list[str], mask: list[bool], secs: list[Section], title: str, record: bool = True) -> tuple[list[Block], list[tuple[int, str, str]]]:
    """The requirement blocks of every section whose lowered title is `title`, and, when `record`,
    the `###` headers the reader skips, each as (1-based line, header text, the first such section's
    title as written) (parsers/requirement-blocks.ts:519-568, recordIfSkippedHeader at 527-537)."""
    matching = [s for s in secs if s.title.lower() == title]
    blocks: list[Block] = []
    skipped: list[tuple[int, str, str]] = []
    if not matching:
        return blocks, skipped
    spelled = matching[0].title

    def header(i: int) -> bool:
        return not mask[i] and REQUIREMENT_HEADER.match(lines[i]) is not None

    def note(i: int) -> None:
        if mask[i] or not record:
            return
        m = STRAY_HEADER.match(lines[i])
        if m and not REQUIREMENT_HEADER.match(lines[i]):
            skipped.append((i + 1, m.group(1).strip(), spelled))

    for s in matching:
        i, end = s.index + 1, s.end
        while i < end:
            while i < end and not header(i):
                note(i)
                i += 1
            if i >= end:
                break
            start, buf = i, [lines[i]]
            name = strip_closing(REQUIREMENT_HEADER.match(lines[i]).group(1))
            i += 1
            while i < end and not header(i) and not (not mask[i] and TOP_LEVEL_HEADER.match(lines[i])):
                note(i)
                buf.append(lines[i])
                i += 1
            blocks.append(Block(name, start + 1, "\n".join(buf).rstrip()))
    skipped.sort()
    return blocks, skipped


def _removals(lines: list[str], mask: list[bool], secs: list[Section]) -> list[Removal]:
    """The names a REMOVED section lists, as a `### Requirement:` header or a bullet line carrying one
    (parsers/requirement-blocks.ts:562-588)."""
    out: list[Removal] = []
    for s in secs:
        if s.title.lower() != "removed requirements":
            continue
        for i in range(s.index + 1, s.end):
            if mask[i]:
                continue
            if m := REQUIREMENT_HEADER.match(lines[i]):
                out.append(Removal(strip_closing(m.group(1)), i + 1, False))
            elif m := REMOVED_BULLET.match(lines[i]):
                out.append(Removal(strip_closing(m.group(1)), i + 1, True))
    return out


def _renames(lines: list[str], mask: list[bool], secs: list[Section]) -> tuple[list[Rename], list[Unpaired]]:
    """FROM:/TO: pairs of each RENAMED section, and every line that formed none
    (parsers/requirement-blocks.ts:589-656)."""
    pairs: list[Rename] = []
    unpaired: list[Unpaired] = []
    for s in secs:
        if s.title.lower() != "renamed requirements":
            continue
        pending: tuple[str, int] | None = None
        for i in range(s.index + 1, s.end):
            if mask[i]:
                continue
            if m := RENAME_FROM.match(lines[i]):
                if pending:
                    unpaired.append(Unpaired("FROM", *pending))
                pending = (strip_closing(m.group(1)), i + 1)
            elif m := RENAME_TO.match(lines[i]):
                new = strip_closing(m.group(1))
                if pending is None:
                    unpaired.append(Unpaired("TO", new, i + 1))
                    continue
                pairs.append(Rename(pending[0], new, pending[1]))
                pending = None
        if pending:
            unpaired.append(Unpaired("FROM", *pending))
    unpaired.sort(key=lambda u: u.line)
    return pairs, unpaired


def _delta(lines: list[str], mask: list[bool], secs: list[Section]) -> Delta:
    added, skipped_added = _blocks(lines, mask, secs, "added requirements")
    modified, skipped_modified = _blocks(lines, mask, secs, "modified requirements")
    removed_blocks, _ = _blocks(lines, mask, secs, "removed requirements", record=False)
    renamed, unpaired = _renames(lines, mask, secs)
    found = {s.title.lower() for s in secs}
    present = [f"## {t}" for t in ("ADDED Requirements", "MODIFIED Requirements", "REMOVED Requirements", "RENAMED Requirements") if t.lower() in found]
    skipped = sorted(skipped_added + skipped_modified)
    return Delta(added, modified, _removals(lines, mask, secs), removed_blocks, renamed, unpaired, present, skipped)


def delta(text: str) -> Delta:
    """The four delta sections of a spec file (parsers/requirement-blocks.ts:237-298)."""
    lines, mask = _prepare(text)
    return _delta(lines, mask, sections(lines, mask))


def added_blocks(text: str) -> list[Block]:
    """The `### Requirement:` blocks under every `## ADDED Requirements`, in file order
    (parsers/requirement-blocks.ts:48, 519-568)."""
    return delta(text).added


def body_lines(raw: str) -> list[str]:
    """The lines of a requirement block that extractRequirementBody reads: after the header, fenced
    lines skipped, up to the first header line, each trimmed, blank ones left out
    (parsers/requirement-text.ts:18-21, 70-98)."""
    lines = raw.split("\n")[1:]
    mask = fence_mask(lines)
    out: list[str] = []
    for i, line in enumerate(lines):
        if mask[i]:
            continue
        if HEADER_LINE.match(line):
            break
        if line.strip():
            out.append(line.strip())
    return out


def requirement_body(raw: str) -> str:
    """The requirement text without its metadata lines; the metadata when nothing else is there
    (parsers/requirement-text.ts:70-98)."""
    lines = body_lines(raw)
    captured = [ln for ln in lines if not METADATA_LINE.match(ln)]
    return "\n".join(captured) if captured else "\n".join(ln for ln in lines if METADATA_LINE.match(ln))


def scenario_bodies(lines: list[str]) -> list[str]:
    """The body of each `#### ` header, up to the next header of level 1-4
    (parsers/requirement-text.ts:31-34, 167-176)."""
    mask = fence_mask(lines)
    bodies: list[str] = []
    for i, line in enumerate(lines):
        if mask[i] or not SCENARIO_HEADER.match(line):
            continue
        end = i + 1
        while end < len(lines) and (mask[end] or not SCENARIO_BODY_END.match(lines[end])):
            end += 1
        bodies.append("\n".join(lines[i + 1 : end]))
    return bodies


def scenario_blocks(raw: str) -> list[tuple[str, bool, str]]:
    """(name, labeled `Scenario:`, raw) for each `#### ` block up to the next one
    (parsers/requirement-blocks.ts:759-842)."""
    lines = raw.split("\n")
    mask = fence_mask(lines)
    starts = [i for i, line in enumerate(lines) if not mask[i] and SCENARIO_HEADER.match(line)]
    out: list[tuple[str, bool, str]] = []
    for k, i in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(lines)
        text = SCENARIO_HEADER.sub("", lines[i], count=1)
        name = SCENARIO_LABEL.sub("", re.sub(r"[ \t]+#+[ \t]*$", "", text), count=1).strip()
        out.append((name, SCENARIO_LABEL.match(text) is not None, "\n".join(lines[i:end]).rstrip()))
    return out


def step_coverage(scenario_raw: str) -> tuple[bool, bool]:
    """(has a WHEN/GIVEN step, has a THEN step) among the unfenced lines after the header
    (parsers/requirement-text.ts:122-155)."""
    lines = scenario_raw.split("\n")
    mask = fence_mask(lines)
    trigger = outcome = False
    for i in range(1, len(lines)):
        if mask[i]:
            continue
        trigger = trigger or bool(BOLD_TRIGGER.search(lines[i]) or BARE_TRIGGER.search(lines[i]))
        outcome = outcome or bool(BOLD_OUTCOME.search(lines[i]) or BARE_OUTCOME.search(lines[i]))
    return trigger, outcome


def _orphans(lines: list[str], mask: list[bool], masked: list[str]) -> list[Issue]:
    """A requirement header outside every delta section (parsers/requirement-blocks.ts:318-362;
    validation/validator.ts:260-270)."""
    out: list[Issue] = []
    section: str | None = None
    for i, line in enumerate(lines):
        if mask[i]:
            continue
        if m := SECTION_HEADER.match(line):
            section = strip_closing(m.group(2))
            continue
        if section is not None and section.lower() in DELTA_TITLES:
            continue
        if h := REQUIREMENT_HEADER.match(masked[i]):
            name = strip_closing(h.group(1))
            where = f'under "## {section}"' if section is not None else 'above the first "## " section'
            error = section is not None and UNRECOGNIZED_DELTA.search(section) is not None
            out.append(Issue("ERROR" if error else "WARNING", i + 1, f'Requirement "{name}" is {where}, which is not a delta section, so it is ignored. Move it under "## ADDED Requirements".'))
    return out


def _dropped(lines: list[str], mask: list[bool], masked: list[str], secs: list[Section]) -> list[Issue]:
    """Text archive would not carry into the main spec (parsers/requirement-blocks.ts:364-371,
    421-463; validation/validator.ts:274-281)."""

    def first_text(start: int, stop: int, skip: re.Pattern | None = None) -> int:
        return next((i for i in range(start, stop) if masked[i].strip() and not (skip and skip.match(masked[i]))), -1)

    out: list[Issue] = []
    above = first_text(0, secs[0].index if secs else len(lines), re.compile(r"^#\s"))
    if above != -1:
        out.append(Issue("WARNING", above + 1, f'Text above the first "## " section {DROPPED_ADVICE}'))
    for s in secs:
        folded, start = s.title.lower(), s.index + 1
        if folded in ("added requirements", "modified requirements"):
            block = next((i for i in range(start, s.end) if not mask[i] and REQUIREMENT_HEADER.match(lines[i])), s.end)
            first = first_text(start, block, re.compile(r"^###\s"))
            if first != -1:
                out.append(Issue("WARNING", first + 1, f'Text before the first requirement in "## {s.title}" {DROPPED_ADVICE}'))
        elif folded not in DELTA_TITLES:
            if folded == "purpose" and masked[s.index].strip():
                continue
            if first_text(start, s.end) != -1:
                out.append(Issue("WARNING", start, f'Section "## {s.title}" {DROPPED_ADVICE}'))
    return out


def _purpose(lines: list[str], mask: list[bool], masked: list[str]) -> list[Issue]:
    """The Purpose: there, no placeholder, at least MIN_PURPOSE_LENGTH characters
    (specs-apply.ts:1383-1406; validation/purpose-placeholder.ts:60-178; validation/validator.ts:860-875;
    parsers/markdown-parser.ts:31-36)."""
    start = next((i for i, line in enumerate(masked) if not mask[i] and PURPOSE_HEADER.match(line)), None)
    text = ""
    if start is not None:
        end = next((i for i in range(start + 1, len(lines)) if not mask[i] and TOP_LEVEL_HEADER.match(masked[i])), len(lines))
        prose = "\n".join(masked[i] for i in range(start + 1, end) if not mask[i]).strip()
        text = "\n".join(lines[start + 1 : end]).strip() if prose else ""
    if not text:
        return [Issue("ERROR", None, "Spec must have a Purpose section")]
    own = text.split("\n")
    own_mask = fence_mask(own)
    words = "\n".join(line for i, line in enumerate(own) if not own_mask[i]).strip()
    if MARKER_SHOUTED.match(words) or MARKER_PUNCTUATED.match(words):
        line = next((i + 1 for i in range(start + 1, len(lines)) if not mask[i] and lines[i].strip()), None)
        return [Issue("WARNING", line, "Purpose section is still a placeholder rather than a Purpose anyone wrote (a marker word left in its place). Replace it with what this capability is for.")]
    if len(text) < MIN_PURPOSE_LENGTH:
        return [Issue("WARNING", None, f"Purpose section is too brief (less than {MIN_PURPOSE_LENGTH} characters)")]
    return []


def _block(block: Block, seen: set[str], op: str = "ADDED", check_length: bool = True) -> list[Issue]:
    """One ADDED or MODIFIED requirement; MODIFIED without the length rule, which OpenSpec applies
    against the main spec (validation/validator.ts:301-380, 1105-1168; constants.ts:55)."""
    p = f'{op} "{block.name}"'
    out: list[Issue] = []

    def add(level: str, message: str) -> None:
        out.append(Issue(level, block.line, message))

    if block.name in seen:
        add("ERROR", f'Duplicate requirement in {op}: "{block.name}"')
    seen.add(block.name)
    in_header = SHALL_OR_MUST.search(block.name) is not None
    text = requirement_body(block.raw)
    if not text:
        add("ERROR", f"{p} must contain SHALL or MUST {SHALL_HINT}" if in_header else f"{p} is missing requirement text")
    elif not SHALL_OR_MUST.search(text):
        add("WARNING", f"{p} should contain SHALL or MUST {SHALL_HINT}{RFC_2119}" if in_header else f"{p} should contain SHALL or MUST{RFC_2119}")
    if check_length and len(text) > MAX_REQUIREMENT_TEXT_LENGTH:
        add("WARNING", f"{p}: Requirement text is very long (>{MAX_REQUIREMENT_TEXT_LENGTH} characters). Move examples and edge cases into scenarios, or split it into separate requirements that each state one behavior.")
    bodies = scenario_bodies(block.raw.split("\n")[1:])
    if not any(b.strip() for b in bodies):
        hint = ' (a scenario header with no body under it does not count; add its steps, e.g. "- **WHEN** ..." and "- **THEN** ...")'
        add("ERROR", f"{p} must include at least one scenario" + (hint if any(not b.strip() for b in bodies) else ""))
    for name, labeled, raw in scenario_blocks(block.raw):
        if not "\n".join(raw.split("\n")[1:]).strip() or not labeled:
            continue
        trigger, outcome = step_coverage(raw)
        if trigger and outcome:
            continue
        missing = " and ".join(part for part, has in (("a WHEN/GIVEN step", trigger), ("a THEN step", outcome)) if not has)
        add("WARNING", f'{p}: scenario "{name}" is missing {missing}. A scenario needs a trigger and an outcome, e.g. "- **WHEN** an invoice is voided" and "- **THEN** a credit note is issued".')
    return out


def fold(name: str) -> str:
    """A requirement name folded for typo detection only: case and runs of whitespace
    (parsers/requirement-blocks.ts:43-45)."""
    return re.sub(r"\s+", " ", strip_closing(name).lower())


def _section_list(items: list[str]) -> str:
    """`a`, `a and b`, `a, b and c` (validation/validator.ts:1171-1178)."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _conflicts(d: Delta) -> list[Issue]:
    """The same requirement in two sections (validation/validator.ts:433-466)."""
    added = list(dict.fromkeys(b.name for b in d.added))
    modified = list(dict.fromkeys(b.name for b in d.modified))
    removed = list(dict.fromkeys(r.name for r in d.removed))
    out: list[Issue] = []
    for n in modified:
        if n in removed:
            out.append(Issue("ERROR", None, f'Requirement present in both MODIFIED and REMOVED: "{n}"'))
        if n in added:
            out.append(Issue("ERROR", None, f'Requirement present in both MODIFIED and ADDED: "{n}"'))
    for n in added:
        if n in removed:
            out.append(Issue("ERROR", None, f'Requirement present in both ADDED and REMOVED: "{n}"'))
    for r in d.renamed:
        if r.old in modified:
            out.append(Issue("ERROR", None, f'MODIFIED references old name from RENAMED. Use new header for "{r.new}"'))
        if r.new in added:
            out.append(Issue("ERROR", None, f'RENAMED TO collides with ADDED for "{r.new}"'))
        match = next((n for n in removed if fold(n) == fold(r.old)), None)
        if match is not None:
            spelled = "" if match == r.old else f' (REMOVED spells it "{match}")'
            out.append(Issue("ERROR", None, f'Requirement present in both RENAMED and REMOVED: "{r.old}"{spelled}'))
    return out


def validate(text: str) -> list[Issue]:
    """Every issue `openspec validate --strict` 2.2.0 would report for this spec file, in a fixed
    order: orphans, text archive would drop, the Purpose, no entry, stray `###` headers (INFO),
    unpaired renames, each ADDED and MODIFIED requirement, REMOVED and RENAMED duplicates,
    cross-section conflicts."""
    lines, mask = _prepare(text)
    masked = mask_comments(lines, mask)
    secs = sections(lines, mask)
    d = _delta(lines, mask, secs)
    out = _orphans(lines, mask, masked) + _dropped(lines, mask, masked, secs) + _purpose(lines, mask, masked)
    if not (d.added or d.modified or d.removed or d.renamed):
        if d.present:
            out.append(Issue("ERROR", None, f'Delta sections {_section_list(d.present)} were found, but no requirement entries parsed. Ensure each section includes at least one "### Requirement:" block.'))
        else:
            out.append(Issue("ERROR", None, 'No delta sections found. Add the header "## ADDED Requirements".'))
    for line, h, title in d.skipped:
        if NAMELESS.match(h):
            message = f'Header "### {h}" in {title} is missing a requirement name and is ignored by validation. Add a name, e.g. "### Requirement: <name>".'
        else:
            message = f'Header "### {h}" in {title} is not a "### Requirement:" header and is ignored by validation. Use "### Requirement: {h}" if it should be validated as a requirement.'
        out.append(Issue("INFO", line, message))
    for u in d.unpaired:
        other = "TO" if u.side == "FROM" else "FROM"
        out.append(Issue("ERROR", u.line, f'RENAMED {u.side}: "{u.name}" has no matching {other}: line. Write each rename as a FROM: line followed immediately by its TO: line.'))
    seen: set[str] = set()
    for block in d.added:
        out += _block(block, seen)
    seen_modified: set[str] = set()
    for block in d.modified:
        out += _block(block, seen_modified, "MODIFIED", check_length=False)
    seen_removed: set[str] = set()
    for r in d.removed:
        if r.name in seen_removed:
            out.append(Issue("ERROR", r.line, f'Duplicate requirement in REMOVED: "{r.name}"'))
        seen_removed.add(r.name)
    seen_from: set[str] = set()
    seen_to: set[str] = set()
    for r in d.renamed:
        if r.old in seen_from:
            out.append(Issue("ERROR", r.line, f'Duplicate FROM in RENAMED: "{r.old}"'))
        seen_from.add(r.old)
        if r.new in seen_to:
            out.append(Issue("ERROR", r.line, f'Duplicate TO in RENAMED: "{r.new}"'))
        seen_to.add(r.new)
    return out + _conflicts(d)
