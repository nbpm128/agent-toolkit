"""Reading and editing markdown documents: frontmatter, sections, tables, generated blocks.

The frontmatter subset understood is what the templates use: `key: scalar`, `key: [a, b]`,
`key: null` and trailing `# comments`. Text is read and written as UTF-8 with `\\n` line ends.
"""

from __future__ import annotations

import datetime as _dt
import re
from pathlib import Path

from . import spec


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
    data: dict = {}
    for line in raw.split("\n"):
        line = _strip_comment(line)
        if not line.strip() or ":" not in line:
            continue
        key, _, value = line.partition(":")
        data[key.strip()] = _coerce(value.strip())
    return data, body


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


def as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [v.strip() for v in str(value).split(",") if v.strip()]


def set_field(text: str, key: str, value: str) -> str:
    """Replace `key:` in a document's frontmatter, keeping its trailing `# comment`.

    Raises when the key is absent: a silent no-op would leave the file claiming the old value.
    """
    end = text.find("\n---", 3)
    if not text.startswith("---") or end == -1:
        raise ValueError(f"no frontmatter to set {key!r} in")
    head, rest = text[:end], text[end:]
    pattern = re.compile(rf"^({re.escape(key)}:)([^\n#]*)(\s+#[^\n]*)?$", re.M)
    if not pattern.search(head):
        raise ValueError(f"frontmatter has no {key!r} field")
    head = pattern.sub(lambda m: f"{m.group(1)} {value}" + (m.group(3) or ""), head, count=1)
    return head + rest


# --------------------------------------------------------------------------- body


def filled(text: str) -> bool:
    """WHEN a log value says something: not empty, not a bare label, not a template slot.

    `[hint]` and `{{slot}}` are what the templates ship, and `Run:` alone is a label with
    nothing after it. Each would let an empty entry open the gate it is meant to hold.
    """
    text = text.strip()
    if not text or text.startswith("[") or spec.PLACEHOLDER in text:
        return False
    return not re.fullmatch(r"[\w-]+:", text)


def placeholder_lines(body: str) -> list[int]:
    """1-based line numbers of the body that still hold a `{{slot}}`."""
    return [i for i, ln in enumerate(body.split("\n"), 1) if spec.PLACEHOLDER in ln]


def purpose_line(body: str) -> str:
    """The blockquote right under the H1 — the deliverable, as the index shows it."""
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


def append_revision(path: Path, change: str, why: str) -> bool:
    """Add a row to the Revision Log table of plan.md. False when the table is missing."""
    lines = read(path).split("\n")
    regex = _heading_re(spec.REVISION_SECTION)
    start = next((i for i, ln in enumerate(lines) if regex.match(ln)), None)
    if start is None:
        return False
    stop = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    last = max((i for i in range(start, stop) if lines[i].strip().startswith("|")), default=None)
    if last is None:
        return False
    lines.insert(last + 1, f"| {today()} | {change} | {why} |")
    write(path, "\n".join(lines))
    return True


# --------------------------------------------------------------------------- generated blocks


def extract_block(text: str) -> str | None:
    """What sits between the BEGIN/END GENERATED markers, or None if they are absent."""
    start = text.find(spec.BEGIN)
    if start == -1:
        return None
    open_end = text.find("-->", start)
    if open_end == -1:
        return None
    stop = text.find(spec.END, open_end)
    if stop == -1:
        return None
    return text[open_end + 3 : stop]


def replace_block(text: str, payload: str) -> str | None:
    start = text.find(spec.BEGIN)
    if start == -1:
        return None
    open_end = text.find("-->", start)
    if open_end == -1:
        return None
    stop = text.find(spec.END, open_end)
    if stop == -1:
        return None
    return text[: open_end + 3] + "\n" + payload + text[stop:]


# --------------------------------------------------------------------------- one document


class Document:
    """One markdown file: its text, frontmatter and body, edited in memory and saved once."""

    def __init__(self, path: Path):
        self.path = path
        self.text = read(path) if path.is_file() else ""
        self.meta, self.body = parse_frontmatter(self.text)

    @property
    def exists(self) -> bool:
        return self.path.is_file()

    def section(self, heading: str) -> str:
        return section(self.body, heading)

    def set_field(self, key: str, value: str) -> None:
        self.text = set_field(self.text, key, value)
        self.meta, self.body = parse_frontmatter(self.text)

    def append(self, heading: str, lines: list[str]) -> None:
        self.text = append_to_section(self.text, heading, lines)
        self.meta, self.body = parse_frontmatter(self.text)

    def save(self) -> None:
        write(self.path, self.text)
