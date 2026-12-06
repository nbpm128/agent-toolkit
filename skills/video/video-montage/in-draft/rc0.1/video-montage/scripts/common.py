"""Shared constants and helpers for the video-montage scripts.

Everything that names a file, a folder, a gate or a stage lives here once. A script that looks for
one of these names imports it instead of typing the string again.
"""
from __future__ import annotations

try:
    import _utf8_console  # noqa: F401
except ImportError:
    pass

import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_DIR / "scripts"
TEMPLATES = SKILL_DIR / "templates"
ASSETS = SKILL_DIR / "assets"

EDIT_DIRNAME = "edit"
STATE = "state.json"
BRIEF = "brief.md"
STORYBOARD = "storyboard.md"
EDL = "edl.json"
PROJECT = "project.md"
TAKES = "takes_packed.md"
DIRS = ("transcripts", "animations", "renders", "qc", "verify", "sounds")

GATES = ("brief", "storyboard", "preview", "final")
DOC_GATES = {"brief": BRIEF, "storyboard": STORYBOARD}
RENDER_GATES = ("preview", "final")
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".m4v", ".avi", ".webm", ".mts", ".mxf"}

# A template's bracketed instructions ("[what goes here]") are placeholders. A document is filled when
# none of its template's exact placeholder strings is left in it; text the agent writes may still use
# brackets of its own.
PLACEHOLDER = re.compile(r"\[[^\[\]\n]{3,}\]")


class MontageError(SystemExit):
    """Exit with a message and a non-zero code."""

    def __init__(self, msg: str, code: int = 2):
        print(f"error: {msg}", file=sys.stderr)
        super().__init__(code)


def now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def edit_dir_of(path: str | Path) -> Path:
    """Accept either the videos folder or its edit/ folder."""
    p = Path(path).resolve()
    if (p / STATE).exists():
        return p
    if (p / EDIT_DIRNAME / STATE).exists():
        return p / EDIT_DIRNAME
    raise MontageError(f"no {EDIT_DIRNAME}/{STATE} under {p}: run `montage.py new <videos_dir>` first")


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(path: Path, chunk: int = 8 << 20) -> str:
    """Fast identity of a large media file: size + first and last 8 MB. Same file -> same value."""
    size = path.stat().st_size
    h = hashlib.sha256(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(chunk))
        if size > chunk:
            f.seek(max(chunk, size - chunk))
            h.update(f.read(chunk))
    return h.hexdigest()


def load_state(edit: Path) -> dict:
    return json.loads((edit / STATE).read_text(encoding="utf-8"))


def save_state(edit: Path, state: dict) -> None:
    tmp = edit / (STATE + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, edit / STATE)


def log_event(state: dict, event: str, **fields) -> None:
    state.setdefault("history", []).append({"at": now(), "event": event, **fields})


def unfilled_lines(path: Path) -> list[str]:
    """Placeholders of the document's template still present in it. Empty list = filled."""
    if not path.exists():
        return ["(file missing)"]
    template = TEMPLATES / path.name
    if not template.exists():
        raise MontageError(f"no template {template} to check {path.name} against")
    holes = set(PLACEHOLDER.findall(template.read_text(encoding="utf-8")))
    if not holes:
        raise MontageError(f"template {template.name} has no placeholders; the filledness check would always pass")
    text = path.read_text(encoding="utf-8")
    return sorted(h for h in holes if h in text)


def need_tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise MontageError(f"{name} not found on PATH (see references/install.md)")
    return found


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **kw)


def ffprobe(path: Path) -> dict:
    p = run(["ffprobe", "-v", "error", "-show_entries",
             "format=duration:stream=index,codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,"
             "color_transfer,pix_fmt:stream_side_data=rotation", "-of", "json", path])
    if p.returncode != 0:
        raise MontageError(f"ffprobe failed on {path}: {p.stderr.strip()[:300]}")
    return json.loads(p.stdout)


def duration(path: Path) -> float:
    try:
        return float(ffprobe(path)["format"]["duration"])
    except (KeyError, ValueError):
        return 0.0


# ---------------------------------------------------------------- EDL timeline mapping


def load_edl(edit: Path) -> dict:
    p = edit / EDL
    if not p.exists():
        raise MontageError(f"{p} does not exist yet")
    return json.loads(p.read_text(encoding="utf-8"))


def range_offsets(edl: dict) -> list[float]:
    """Output start time of every range, in order."""
    out, t = [], 0.0
    for r in edl["ranges"]:
        out.append(t)
        t += float(r["end"]) - float(r["start"])
    return out


def output_duration(edl: dict) -> float:
    return sum(float(r["end"]) - float(r["start"]) for r in edl["ranges"])


def map_source_time(edl: dict, source: str, t: float) -> float | None:
    """Output time of source time t, from the first range that contains it; None if cut out."""
    for off, r in zip(range_offsets(edl), edl["ranges"]):
        if r["source"] == source and float(r["start"]) <= t <= float(r["end"]):
            return off + t - float(r["start"])
    return None


def slot_window(edl: dict, slot: dict) -> tuple[float, float]:
    """Output-time window of a slot. A slot is anchored to a source time ("anchor") or placed at
    an output time ("start"); "duration" is its length. "lead" moves it earlier than the anchor, so an
    animation can land ON the anchored word instead of starting there."""
    if "anchor" in slot:
        a = slot["anchor"]
        t = map_source_time(edl, a["source"], float(a["t"]))
        if t is None:
            raise MontageError(f"slot {slot.get('id')}: anchor {a} falls in a part that is cut out")
        start = t - float(slot.get("lead", 0.0))
    else:
        start = float(slot["start"])
    return max(0.0, start), max(0.0, start) + float(slot["duration"])


def transcript_words(edit: Path, source: str) -> list[dict]:
    p = edit / "transcripts" / f"{source}.json"
    if not p.exists():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return [w for w in data.get("words", []) if w.get("type", "word") == "word" and (w.get("text") or "").strip()]


def output_words(edit: Path, edl: dict) -> list[dict]:
    """Every kept word on the output timeline, in order: {text, start, end, source}."""
    out = []
    cache: dict[str, list[dict]] = {}
    for off, r in zip(range_offsets(edl), edl["ranges"]):
        src, s, e = r["source"], float(r["start"]), float(r["end"])
        words = cache.setdefault(src, transcript_words(edit, src))
        for w in words:
            if w["end"] <= s or w["start"] >= e:
                continue
            out.append({"text": w["text"].strip(), "source": src,
                        "start": round(off + max(w["start"], s) - s, 3),
                        "end": round(off + min(w["end"], e) - s, 3)})
    return out


def norm_word(t: str) -> str:
    return re.sub(r"[^\w']", "", t.lower())


def repeated_phrase(words: list[str], sizes=(5, 4, 3, 2)) -> list[str] | None:
    """The longest phrase (2-5 normalised words) said twice in a row, or None."""
    for n in sizes:
        for i in range(len(words) - 2 * n + 1):
            if words[i:i + n] == words[i + n:i + 2 * n]:
                return words[i:i + n]
    return None


def next_version(edit: Path) -> int:
    """Versions are never reused: the next number after every file in renders/ and in the state."""
    nums = [int(m.group(1)) for p in (edit / "renders").glob("v*.mp4")
            if (m := re.fullmatch(r"v(\d+)", p.stem))]
    state = load_state(edit)
    nums += [r["version"] for r in state.get("renders", [])]
    return max(nums, default=0) + 1
