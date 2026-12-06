"""Reading and editing markdown documents: frontmatter, sections, tables, and the approval and
reopen of a plan document (`Document.stamp_approved`, `Document.mark_reopened`).

The frontmatter subset understood is what the templates use: `key: scalar`, `key: [a, b]`,
`key: null` and trailing `# comments`. A key with no value may open a block of such lines indented
by two spaces, at most two levels deep (`plan:` → `  review:` → `    mode: none`); a field inside a
block is addressed by its dotted path, `plan.review.mode`. A value `{key: value, …}` is an inline
map, read into a dict one level deep, its values scalars or flat lists; a value that starts with
two opening braces is a template slot and stays a string. `frontmatter_problems` reports any other
indentation and every malformed inline map, and the parser skips those lines rather than guess.
Text is read and written as UTF-8 with `\\n` line ends.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import names


def today() -> str:
    return _dt.date.today().isoformat()


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- frontmatter


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Split a document into its frontmatter mapping and its body.

    Returns ({}, text) when there is no frontmatter, so a caller reports that as a finding
    instead of crashing on it.
    """
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    raw = text[text.find("\n") + 1 : end]
    body = text[end + 4 :].lstrip("\n")
    data, _ = _scan(raw)
    return data, body


def frontmatter_problems(text: str) -> list[str]:
    """Every line of the frontmatter that `parse_frontmatter` skipped — its nesting is not one it
    reads, it repeats a key, or its value is a malformed inline map — as `line <n>: <reason>`,
    `<n>` counting from the line after the opening `---`.

    Empty for a well-formed or flat frontmatter, and for a text with no frontmatter: a missing
    frontmatter is the caller's finding, not this one's.
    """
    if not text.startswith("---"):
        return []
    end = text.find("\n---", 3)
    if end == -1:
        return []
    _, problems = _scan(text[text.find("\n") + 1 : end])
    return problems


_LEVELS = (0, 2, 4)  # the indents read: a top-level key, a key in a block, a key in a block's block


def _scan(raw: str) -> tuple[dict, list[str]]:
    """The mapping the frontmatter lines `raw` hold, and the lines skipped with their reasons.

    A key with no value becomes a block (a dict) when an indented line follows it; with none it
    stays None, as a flat key with no value always has. Nothing here raises on content.
    """
    data: dict = {}
    problems: list[str] = []
    # The latest key read at indent 0 and at indent 2: (key, has a value, the mapping holding it,
    # skipped). A skipped key — a repeat — takes the lines indented under it down with it, so they
    # never land in the block of the key it repeats.
    last: dict[int, tuple[str, bool, dict, bool] | None] = {0: None, 2: None}
    for n, line in enumerate(raw.split("\n"), 1):
        if not line.strip():
            continue
        lead = line[: len(line) - len(line.lstrip(" \t"))]
        if "\t" in lead:
            problems.append(f"line {n}: indented with a tab; indent by two spaces per level")
            continue
        indent = len(lead)
        if indent not in _LEVELS:
            deeper = indent > _LEVELS[-1] and indent % 2 == 0
            reason = "nested deeper than two levels" if deeper else f"indented by {indent} spaces; use 0, 2 or 4"
            problems.append(f"line {n}: {reason}")
            continue
        stripped = _strip_comment(line).strip()
        if ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        key, value = key.strip(), value.strip()
        if indent == 0:
            mapping = data
            last[2] = None  # a new top-level key closes the block of the one before
        else:
            parent = last[indent - 2]
            if parent is None:
                problems.append(f"line {n}: indented by {indent} spaces with no block above it at indent {indent - 2}")
                continue
            parent_key, parent_has_value, holder, parent_skipped = parent
            if parent_skipped:
                problems.append(f"line {n}: indented under the repeated {parent_key!r}, skipped with it")
                if indent in last:
                    last[indent] = (key, False, holder, True)
                continue
            if parent_has_value:
                problems.append(f"line {n}: indented under {parent_key!r}, which has a value")
                continue
            if not isinstance(holder.get(parent_key), dict):
                holder[parent_key] = {}
            mapping = holder[parent_key]
        if key in mapping:
            problems.append(f"line {n}: repeats {key!r} in its block")
            if indent in last:
                last[indent] = (key, False, mapping, True)
            continue
        if _is_inline_map(value):
            parsed, reason = _inline_map(value)
            if reason is not None:
                problems.append(f"line {n}: {reason}")
                if indent in last:
                    # lines indented under it are reported as under a key with a value
                    last[indent] = (key, True, mapping, False)
                continue
            mapping[key] = parsed
        else:
            mapping[key] = _coerce(value)
        if indent in last:
            last[indent] = (key, bool(value), mapping, False)
    return data, problems


def get_path(meta: dict, path: str):
    """The value at a dotted path such as `plan.review.mode`, or None when any part is missing or
    a part before the last is not a block."""
    value = meta
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def flatten(meta: dict, prefix: str = "") -> dict:
    """Every leaf under its dotted key: `{"plan": {"review": {"mode": "x"}}}` gives
    `{"plan.review.mode": "x"}`; a top-level leaf keeps its own key. An empty block has no leaf."""
    out: dict = {}
    for key, value in meta.items():
        dotted = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(flatten(value, dotted + "."))
        else:
            out[dotted] = value
    return out


def _strip_comment(line: str) -> str:
    """Drop a trailing ` # comment`, which the templates use to list a field's allowed values.

    A quoted value keeps its `#`: there it is data, and cutting at it would truncate silently.
    """
    key, sep, value = line.partition(":")
    if not sep or value.strip()[:1] in ("'", '"'):
        return line.rstrip()
    return (key + sep + value.split(" #", 1)[0]).rstrip()


def _coerce(value: str):
    if value in ("", "null", "None", "~"):
        return None
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [v.strip().strip("'\"") for v in inner.split(",") if v.strip()]
    if value.isdigit():
        return int(value)
    return value.strip("'\"")


_MAP_KEY = re.compile(r"[a-z][a-z0-9-]*\Z")


def _is_inline_map(value: str) -> bool:
    """A value read as an inline map: it opens with one brace. Two opening braces are a template
    slot, which stays a string."""
    return value.startswith("{") and not value.startswith("{{")


def _inline_map(value: str) -> tuple[dict | None, str | None]:
    """Read an inline map value such as `{mode: auto, roles: [a, b], rounds: 2}`.

    Returns (the dict, None), or (None, the reason) when the map is malformed. One level only:
    each value is what `_coerce` makes of it — a scalar, an int, None, or a flat list.
    """
    if not value.endswith("}"):
        return None, "inline map not closed"
    inner = value[1:-1].strip()
    if not inner:
        return {}, None
    entries: list[str] = []
    square = curly = 0
    start = 0
    for i, ch in enumerate(inner):
        if ch == "[":
            square += 1
        elif ch == "{":
            curly += 1
        elif ch == "]" or ch == "}":
            if (square if ch == "]" else curly) == 0:
                return None, "inline map has an unbalanced bracket"
            if ch == "]":
                square -= 1
            else:
                curly -= 1
        elif ch == "," and square == 0 and curly == 0:
            entries.append(inner[start:i])
            start = i + 1
    if square or curly:
        return None, "inline map has an unbalanced bracket"
    entries.append(inner[start:])
    mapping: dict = {}
    for entry in entries:
        entry = entry.strip()
        if ":" not in entry:
            return None, f"inline map entry {entry!r} has no ':'"
        key, _, item = entry.partition(":")
        key, item = key.strip(), item.strip()
        if not key:
            return None, "inline map has an empty key"
        if not _MAP_KEY.match(key):
            return None, f"inline map key {key!r} is not kebab-case"
        if key in mapping:
            return None, f"inline map repeats {key!r}"
        nested_list = item.startswith("[") and any(c in item[1:-1] for c in "[{")
        if "{" in item or nested_list:
            return None, f"inline map nests a list or map in {key!r}"
        mapping[key] = _coerce(item)
    return mapping, None


def as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [v.strip() for v in str(value).split(",") if v.strip()]


def set_field(text: str, key: str, value: str) -> str:
    """Replace `key:` in a document's frontmatter, keeping its trailing `# comment`.

    Raises when the key is absent: a silent no-op would leave the file claiming the old value. Raises
    too when the key opens a block: a value on that line would orphan the lines indented under it.
    """
    end = text.find("\n---", 3)
    if not text.startswith("---") or end == -1:
        raise ValueError(f"no frontmatter to set {key!r} in")
    head, rest = text[:end], text[end:]
    parts = key.split(".")
    lines = head.split("\n")
    found = _find_path(lines, parts)
    if len(found) == len(parts) and any(line.strip() for line in lines[found[-1][0] + 1 : found[-1][1]]):
        raise ValueError(f"{key!r} is a block, not a field: set the fields inside it")
    _refuse_inside_inline_map(lines, found, parts, key)
    if len(parts) > 1:
        if len(found) < len(parts):
            raise ValueError(f"frontmatter has no {key!r} field")
        i = found[-1][0]
        lines[i] = _value_line(lines[i], parts[-1], value)
        return "\n".join(lines) + rest
    pattern = re.compile(rf"^({re.escape(key)}:)([^\n]*?)(\s+#[^\n]*)?$", re.M)
    if not pattern.search(head):
        raise ValueError(f"frontmatter has no {key!r} field")
    head = pattern.sub(lambda m: f"{m.group(1)} {value}" + (m.group(3) or ""), head, count=1)
    return head + rest


def put_field(text: str, key: str, value: str) -> str:
    """Set `key:` in the frontmatter, adding it as the last field when it is absent.

    A dotted path adds the leaf as the last line of its block, and any block on the path that is
    missing as the last line of the block holding it.
    """
    end = text.find("\n---", 3)
    if not text.startswith("---") or end == -1:
        raise ValueError(f"no frontmatter to put {key!r} in")
    if "\n" in value or "\r" in value:
        raise ValueError(f"a frontmatter value is one line: {key!r}")
    if "." in key:
        parts = key.split(".")
        lines = text[:end].split("\n")
        found = _find_path(lines, parts)
        if len(found) == len(parts):
            return set_field(text, key, value)
        _refuse_inside_inline_map(lines, found, parts, key)
        if found and _has_value(lines[found[-1][0]]):
            raise ValueError(f"cannot put {key!r}: {'.'.join(parts[: len(found)])!r} has a value, not a block")
        at = found[-1][1] if found else len(lines)
        depth = len(found)
        new = [f"{'  ' * d}{part}:" for d, part in enumerate(parts[depth:-1], depth)]
        new.append(f"{'  ' * (len(parts) - 1)}{parts[-1]}: {value}")
        lines[at:at] = new
        return "\n".join(lines) + text[end:]
    if re.search(rf"^{re.escape(key)}:", text[:end], re.M):
        return set_field(text, key, value)
    return text[:end] + f"\n{key}: {value}" + text[end:]


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _find_path(lines: list[str], parts: list[str]) -> list[tuple[int, int]]:
    """For each leading part of a dotted path found in the frontmatter `lines` (the opening `---`
    first), the index of its line and the index just past its block; the list stops at the first
    part that is missing. A part at depth d is a line indented by 2·d spaces inside the block found
    for the part before it. The first line of a key wins, as `_scan` keeps the first and skips a repeat."""
    found: list[tuple[int, int]] = []
    lo, hi = 1, len(lines)
    for depth, part in enumerate(parts):
        ind = 2 * depth
        hit = None
        for i in range(lo, hi):
            line = lines[i]
            if not line.strip():
                continue
            if _indent(line) == ind and re.match(rf"{re.escape(part)}\s*:", line[ind:]):
                hit = i
                break
        if hit is None:
            break
        stop = hit + 1
        while stop < hi and (not lines[stop].strip() or _indent(lines[stop]) > ind):
            stop += 1
        found.append((hit, stop))
        lo, hi = hit + 1, stop
    return found


def _value_line(line: str, key: str, value: str) -> str:
    """`line` with the value of `key` replaced, its indent and trailing ` # comment` kept."""
    m = re.match(rf"^(\s*{re.escape(key)}\s*:)([^\n]*?)(\s+#[^\n]*)?$", line)
    if not m:
        raise ValueError(f"cannot read the line of {key!r}: {line!r}")
    return f"{m.group(1)} {value}" + (m.group(3) or "")


def _has_value(line: str) -> bool:
    return bool(_strip_comment(line).partition(":")[2].strip())


def _refuse_inside_inline_map(lines: list[str], found: list[tuple[int, int]], parts: list[str], key: str) -> None:
    """Raise when the path `key` goes past a key whose value is an inline map: the map is one line,
    so a field inside it is changed by editing that line. A path that ends at the map's own key is
    not refused; its whole value is replaced."""
    if found and len(found) < len(parts):
        value = _strip_comment(lines[found[-1][0]]).partition(":")[2].strip()
        if _is_inline_map(value):
            raise ValueError(f"{key} is inside an inline map; edit its line")


def body_digest(text: str) -> str:
    """SHA256 of the document's body: every line after the frontmatter.

    What an approval covers: a change here is a change the user has not approved. The frontmatter
    is rewritten by the script itself, so it stays outside.
    """
    return hashlib.sha256(parse_frontmatter(text)[1].encode("utf-8")).hexdigest()


def route_digest(text: str) -> str:
    """SHA256 of the route held by policy.md: every field `names.in_route_stamp` keeps, by its dotted
    path and sorted, and the whole body.

    Comments are not part of the route: a frontmatter line's ` # comment` is dropped before hashing,
    so rewording one keeps the stamp. A step's map in `council.steps` is hashed by its `mode`, under
    the step's own key, so `design: auto` and `design: {mode: auto, roles: [...]}` stamp alike.
    """
    meta, body = parse_frontmatter(text)
    fields = {k: v for k, v in flatten(meta).items() if names.in_route_stamp(k)}
    # council.steps.<step>.mode — four parts — is hashed as council.steps.<step>
    fields = {(k.removesuffix(".mode") if k.startswith("council.steps.") and k.count(".") == 3 else k): v for k, v in fields.items()}
    route = json.dumps(fields, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256((route + "\n" + body).encode("utf-8")).hexdigest()


def stamp_holds(path: Path) -> bool:
    """False only when the document carries an approval hash that its body no longer matches."""
    doc = Document(path)
    stamp = doc.meta.get(names.APPROVED_HASH_FIELD)
    return not stamp or body_digest(doc.text) == str(stamp)


def refresh_digest(path: Path) -> None:
    """Re-stamp plan.md after an edit the user decided (a split, a drop).

    The caller checks `stamp_holds` before its edit, so a hand edit is never stamped as approved.
    A plan.md without the field stays without it; `plan.py check` reports it.
    """
    doc = Document(path)
    if doc.meta.get(names.APPROVED_HASH_FIELD):
        doc.put_field(names.APPROVED_HASH_FIELD, body_digest(doc.text))
        doc.save()


# --------------------------------------------------------------------------- body


def filled(text: str) -> bool:
    """WHEN a log value says something: not empty, not a bare label, not a template slot.

    `[hint]` and `{{slot}}` are what the templates ship, and `Run:` alone is a label with
    nothing after it. Each would let an empty entry open the gate it is meant to hold.
    """
    text = text.strip()
    if not text or text.startswith("[") or names.PLACEHOLDER in text:
        return False
    return not re.fullmatch(r"[\w-]+:", text)


def placeholder_lines(body: str) -> list[int]:
    """1-based line numbers of the body that still hold a `{{slot}}`."""
    return [i for i, ln in enumerate(body.split("\n"), 1) if names.PLACEHOLDER in ln]


def purpose_line(body: str) -> str:
    """The blockquote right under the H1: the task's deliverable."""
    lines: list[str] = []
    seen_h1 = False
    for line in body.split("\n"):
        if line.startswith("# "):
            seen_h1 = True
            continue
        if not seen_h1:
            continue
        if line.startswith(">"):
            lines.append(line.lstrip("> ").strip())
        elif lines or line.strip():
            break
    return " ".join(lines).strip()


def _heading_re(heading: str) -> re.Pattern:
    return re.compile(r"^##\s+" + re.escape(heading) + r"\s*$")


def section(body: str, heading: str) -> str:
    """The text under a `## heading`, up to the next `## `. Empty when the heading is absent."""
    pattern = re.compile(r"^##\s+" + re.escape(heading) + r"\s*$(.*?)(?=^##\s|\Z)", re.M | re.S)
    match = pattern.search(body)
    return match.group(1) if match else ""


def has_section(body: str, heading: str) -> bool:
    regex = _heading_re(heading)
    return any(regex.match(ln) for ln in body.split("\n"))


def table_rows(body: str) -> list[list[str]]:
    """Every markdown table row in the text, as lists of stripped cells.

    Header and separator rows come back too; callers discard them by testing the first cell,
    which is cheaper than detecting a header reliably.
    """
    rows: list[list[str]] = []
    for line in body.split("\n"):
        line = line.strip()
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows


def append_to_section(text: str, heading: str, lines: list[str]) -> str:
    """Append lines at the end of a `## heading` section. Raises when the heading is absent."""
    all_lines = text.split("\n")
    regex = _heading_re(heading)
    start = next((i for i, ln in enumerate(all_lines) if regex.match(ln)), None)
    if start is None:
        raise ValueError(f"no section {heading!r} to append to")
    stop = next((i for i in range(start + 1, len(all_lines)) if all_lines[i].startswith("## ")), len(all_lines))
    last = stop
    while last > start + 1 and not all_lines[last - 1].strip():
        last -= 1
    out = all_lines[:last] + lines + all_lines[last:]
    if stop == len(all_lines) and out[-1] != "":
        out.append("")
    return "\n".join(out)


REVISION_HEADER = ["| Date | Change | Why |", "|---|---|---|"]


def append_revision(path: Path, change: str, why: str) -> bool:
    """Add a row to the Revision Log table of a plan document.

    A document without the section gets one at its end, numbered one past its highest `## <n>.`
    heading; a section without a table gets the table under its heading. False only when the file
    cannot be read.
    """
    try:
        lines = read(path).split("\n")
    except OSError:
        return False
    row = f"| {today()} | {change} | {why} |"
    regex = re.compile(r"^##\s+" + names.REVISION_HEADING_RE + r"\s*$")
    start = next((i for i, ln in enumerate(lines) if regex.match(ln)), None)
    if start is None:
        numbers = [int(m.group(1)) for ln in lines if (m := re.match(r"^##\s+(\d+)\.", ln))]
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", f"## {max(numbers, default=0) + 1}. Revision Log", "", *REVISION_HEADER, row, ""]
        write(path, "\n".join(lines))
        return True
    stop = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    last = max((i for i in range(start, stop) if lines[i].strip().startswith("|")), default=None)
    if last is None:
        lines[start + 1 : start + 1] = ["", *REVISION_HEADER, row, ""]
    else:
        lines.insert(last + 1, row)
    write(path, "\n".join(lines))
    return True


def revision_rows(body: str) -> list[list[str]]:
    """The rows of a document's Revision Log table, without its header and separator rows."""
    match = re.search(r"^##\s+" + names.REVISION_HEADING_RE + r"\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S)
    rows = table_rows(match.group(1)) if match else []
    return [r for r in rows if r and r[0] != "Date" and not set("".join(r)) <= set("-: ")]


# --------------------------------------------------------------------------- decided lines


@dataclass(frozen=True)
class Decided:
    """One `- Decided:` line, as names.DECIDED_RE reads it."""

    point: str  # `menu`, `findings 2`, `review planning-review-quality`
    option: str
    agents: list[str]  # empty for a user line
    user: bool
    date: str | None  # a user line's date
    words: str | None  # a user line's words
    session: str | None  # `council/NN-<stage>`, None for a user line
    round: int | None  # the round of a majority, else None
    line: str


def parse_decided(line: str) -> Decided | None:
    """The Decided line `line` holds, or None when it does not match names.DECIDED_RE."""
    text = line.strip()
    m = names.DECIDED_RE.match(text)
    if m is None:
        return None
    return Decided(
        point=m["point"],
        option=m["option"],
        agents=m["agents"].split(", ") if m["agents"] else [],
        user=m["date"] is not None,
        date=m["date"],
        words=m["words"],
        session=m["session"],
        round=int(m["round"]) if m["round"] else None,
        line=text,
    )


def revision_decided(change: str, why: str) -> str | None:
    """A Revision Log row joined into its Decided line, `- <Change>; <Why>`, or None when its
    Change does not start `Decided: `."""
    return f"- {change}; {why}" if change.startswith(names.DECIDED_CHANGE) else None


# --------------------------------------------------------------------------- one document


def reopened_on(meta: dict) -> str | None:
    """The date `plan.py reopen` put the document back to draft, or None."""
    value = meta.get(names.REOPENED_FIELD)
    return None if value in (None, "", "none") else str(value)


class Document:
    """One markdown file: its text, frontmatter and body, edited in memory and then saved.

    `mark_reopened` also appends to the Revision Log on disk and reads the file back, so the object
    stays equal to the file."""

    def __init__(self, path: Path):
        self.path = path
        self.text = read(path) if path.is_file() else ""
        self.meta, self.body = parse_frontmatter(self.text)

    @property
    def exists(self) -> bool:
        return self.path.is_file()

    @property
    def content(self) -> str:
        """The text a gate approves and a check reads for slots: the body."""
        return self.body

    def digest(self) -> str:
        """The hash of the text a gate approves."""
        return body_digest(self.text)

    @property
    def label(self) -> str:
        """The file as messages name it."""
        return self.path.name

    @property
    def status(self) -> str | None:
        return self.meta.get("status")

    @property
    def approved(self) -> bool:
        return self.status == "approved"

    @property
    def reopened_on(self) -> str | None:
        return reopened_on(self.meta)

    @property
    def approved_once(self) -> bool:
        """The document passed its gate through the script at least once: it carries the approval hash
        (64 hex characters, which approve writes and reopen keeps). A hand-typed value of any other
        shape does not count."""
        stamp = str(self.meta.get(names.APPROVED_HASH_FIELD) or "")
        return re.fullmatch(r"[0-9a-f]{64}", stamp) is not None

    def stamp_approved(self) -> None:
        """Approve the document: status, date, no reopen pending, and the hash of the body it
        approves."""
        self.set_field("status", "approved")
        self.set_field("updated", today())
        self.put_field(names.REOPENED_FIELD, "none")
        self.put_field(names.APPROVED_HASH_FIELD, self.digest())
        self.put_field(names.REOPENED_HASH_FIELD, "none")
        self.save()

    @property
    def reopen_digest(self) -> str | None:
        """The body digest `mark_reopened` wrote after its own Revision Log row, or None when there
        is none (`none`, missing, any other shape): the reopen failed to log, or predates the field."""
        stamp = str(self.meta.get(names.REOPENED_HASH_FIELD) or "")
        return stamp if re.fullmatch(r"[0-9a-f]{64}", stamp) else None

    def unchanged_since_reopen(self) -> bool:
        """The body is exactly what `mark_reopened` left: the digest it wrote after its own Revision
        Log row still matches. False when there is no such digest."""
        return self.reopen_digest is not None and self.reopen_digest == self.digest()

    def mark_reopened(self, reason: str) -> tuple[list[str], list[str]]:
        """Put the approved document back to draft and log why in its Revision Log.

        Returns the output lines in two parts, so a caller can put its own notes between them:
        `head` says what was reopened, `tail` holds the note for a Revision Log that could not be
        written, or nothing. The caller refuses a draft, a document approved without its approval
        hash, a blank reason and a reason holding `{{` or `}}` with its own words first; reaching
        here with any of them is a bug. Once the row is written the object is read back from the file.
        """
        if not self.approved or not self.meta.get(names.APPROVED_HASH_FIELD) or not reason.strip() or "{{" in reason or "}}" in reason:
            raise ValueError(f"mark_reopened needs an approved document with its approval hash and a reason: {self.path}")
        name = self.label
        self.set_field("status", "draft")
        self.put_field(names.REOPENED_FIELD, today())
        self.set_field("updated", today())
        self.save()
        head = [f"reopened {name}"]
        tail: list[str] = []
        if append_revision(self.path, "Reopened", " ".join(reason.replace("|", "/").split())):
            self.text = read(self.path)
            self.meta, self.body = parse_frontmatter(self.text)
            # The body as reopen leaves it, its own row included: approving it unchanged is a rejection.
            self.put_field(names.REOPENED_HASH_FIELD, self.digest())
            self.save()
        else:
            tail.append(f"note: could not write the Revision Log of {name} — add the Reopened row by hand")
        return head, tail

    def section(self, heading: str) -> str:
        return section(self.body, heading)

    def decided_rows(self) -> list[tuple[int, str]]:
        """(index of the row in the Revision Log table, its joined Decided line) for every row whose
        Change starts `Decided: `, matching or not."""
        return [
            (i, line)
            for i, row in enumerate(revision_rows(self.body))
            if len(row) >= 3 and (line := revision_decided(row[1], row[2])) is not None
        ]

    def decided_gate(self) -> Decided | None:
        """The newest `gate` decision after the newest `Reopened` row of the Revision Log, or
        among all its rows when the document was never reopened."""
        rows = revision_rows(self.body)
        start = max((i for i, row in enumerate(rows) if len(row) >= 2 and row[1] == "Reopened"), default=-1)
        found = [d for i, line in self.decided_rows() if i > start and (d := parse_decided(line)) and d.point == "gate"]
        return found[-1] if found else None

    def set_field(self, key: str, value: str) -> None:
        self.text = set_field(self.text, key, value)
        self.meta, self.body = parse_frontmatter(self.text)

    def put_field(self, key: str, value: str) -> None:
        self.text = put_field(self.text, key, value)
        self.meta, self.body = parse_frontmatter(self.text)

    def append(self, heading: str, lines: list[str]) -> None:
        self.text = append_to_section(self.text, heading, lines)
        self.meta, self.body = parse_frontmatter(self.text)

    def save(self) -> None:
        write(self.path, self.text)


class SpecDocument(Document):
    """One spec file: `spec/<capability>/spec.md`, a plain OpenSpec file, and beside it `record.md`,
    which holds what the plan keeps of it. `path`, `text`, `meta`, `body`, the fields, the Revision
    Log and the Decided rows are the record's; `content` and `digest` are spec.md's."""

    def __init__(self, spec_path: Path, label: str):
        self.spec_path = spec_path
        self._label = label
        self._content = read(spec_path) if spec_path.is_file() else ""
        super().__init__(spec_path.parent / names.SPEC_RECORD)

    @property
    def exists(self) -> bool:
        return self.spec_path.is_file() and self.path.is_file()

    @property
    def content(self) -> str:
        """The whole text of spec.md: it has no frontmatter, so all of it is what the user approves."""
        return self._content

    def digest(self) -> str:
        return hashlib.sha256(self._content.encode("utf-8")).hexdigest()

    @property
    def label(self) -> str:
        return self._label


class ResearchDocument(Document):
    """research.md as its gate reads it: the approval hash covers `names.RESEARCH_GATED_SECTIONS`
    only — what the plan rests on. Context, the Q&A Log, Unknowns and the Revision Log grow without
    a reopen. The reopen digest is this hash too, so a reopen that changes only those is Rejected."""

    def digest(self) -> str:
        gated = "\n".join(f"## {h}\n{section(self.body, h).strip()}" for h in names.RESEARCH_GATED_SECTIONS)
        return hashlib.sha256(gated.encode("utf-8")).hexdigest()
