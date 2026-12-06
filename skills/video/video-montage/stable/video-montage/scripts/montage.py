"""video-montage state, gates and checks.

    uv run --project <skill> <skill>/scripts/montage.py new <videos_dir>
    uv run --project <skill> <skill>/scripts/montage.py status <videos_dir|edit_dir>
    uv run --project <skill> <skill>/scripts/montage.py approve <edit> <gate> [--note "..."]
    uv run --project <skill> <skill>/scripts/montage.py skip <edit> <gate> --reason "..."
    uv run --project <skill> <skill>/scripts/montage.py reopen <edit> <gate> --reason "..."
    uv run --project <skill> <skill>/scripts/montage.py doctor <edit>
    uv run --project <skill> <skill>/scripts/montage.py check-edl <edit> [--snap]

The step is the first artifact that is missing, stale or not approved. `status` computes it from
the files in edit/ and edit/state.json; nothing here is remembered by the agent.
Gates: brief, storyboard, preview, final. Only `approve` and `skip` change a gate.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (BRIEF, DIRS, DOC_GATES, EDIT_DIRNAME, EDL, GATES, PROJECT, RENDER_GATES, SCRIPTS,  # noqa: E402
                    STATE, STORYBOARD, TEMPLATES, VIDEO_EXTS, MontageError, duration, edit_dir_of, file_hash,
                    fingerprint, load_edl, load_state, log_event, norm_word, now, output_duration, output_words,
                    range_offsets, repeated_phrase, run, save_state, slot_window, transcript_words, unfilled_lines)

ENGINES = json.loads((SCRIPTS / "engines.json").read_text(encoding="utf-8"))["engines"]

# ---------------------------------------------------------------- new


def cmd_new(args) -> int:
    videos = Path(args.videos_dir).resolve()
    if not videos.is_dir():
        raise MontageError(f"not a folder: {videos}")
    edit = videos / EDIT_DIRNAME
    if (edit / STATE).exists() and not args.refresh:
        print(f"{edit} already exists; `status` shows where it stands (use --refresh to rescan sources)")
        return 0
    files = sorted(p for p in videos.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS)
    if not files:
        raise MontageError(f"no video files in {videos} (looked for {', '.join(sorted(VIDEO_EXTS))})")
    stems = [p.stem for p in files]
    dupes = sorted({s for s in stems if stems.count(s) > 1})
    if dupes:
        raise MontageError(f"two sources share a name: {', '.join(dupes)}; rename one, transcripts are keyed by name")
    edit.mkdir(exist_ok=True)
    for d in DIRS:
        (edit / d).mkdir(exist_ok=True)
    state = load_state(edit) if (edit / STATE).exists() else {"version": 1, "created": now(), "gates": {},
                                                                "renders": [], "qc": {}, "history": []}
    state["videos_dir"] = str(videos)
    state["sources"] = {p.stem: {"path": str(p), "fingerprint": fingerprint(p), "duration": round(duration(p), 3)}
                        for p in files}
    for name in (BRIEF, PROJECT):
        if not (edit / name).exists():
            shutil.copy(TEMPLATES / name, edit / name)
    log_event(state, "refresh" if args.refresh else "new", sources=list(state["sources"]))
    save_state(edit, state)
    print(f"edit folder: {edit}")
    for name, s in state["sources"].items():
        print(f"  source {name}: {s['duration']:.1f} s  {s['path']}")
    return 0


# ---------------------------------------------------------------- status


def _gate_rec(state: dict, gate: str) -> dict | None:
    return state.get("gates", {}).get(gate)


def _upstream_hashes(edit: Path, gate: str) -> dict:
    """Hashes of the documents a gate's artifact was made from."""
    out = {}
    if gate in ("storyboard", "preview", "final") and (edit / BRIEF).exists():
        out[BRIEF] = file_hash(edit / BRIEF)
    if gate in ("preview", "final") and (edit / STORYBOARD).exists():
        out[STORYBOARD] = file_hash(edit / STORYBOARD)
    if gate in ("preview", "final") and (edit / EDL).exists():
        out[EDL] = file_hash(edit / EDL)
    return out


def _latest_render(state: dict, kind: str) -> dict | None:
    rs = [r for r in state.get("renders", []) if r["kind"] == kind]
    return rs[-1] if rs else None


def compute_status(edit: Path) -> dict:
    """{step, gate, action, why, ok_gates}. `gate` is set when the next move is offering that gate."""
    state = load_state(edit)
    passed = []

    def result(step, action, gate=None, why=""):
        return {"step": step, "gate": gate, "action": action, "why": why, "passed": passed, "state": state}

    # 1. transcripts (cache key: source fingerprint + backend + model)
    stale = []
    for name, src in state.get("sources", {}).items():
        p = Path(src["path"])
        if not p.exists():
            return result("sources", f"source {name} is gone ({p}); restore it or run `new --refresh`")
        tr = edit / "transcripts" / f"{name}.json"
        meta = json.loads(tr.read_text(encoding="utf-8")).get("meta", {}) if tr.exists() else {}
        if meta.get("source_fingerprint") != fingerprint(p):
            stale.append(name)
    if stale:
        return result("transcribe", "run transcribe.py on the edit folder (missing or stale: " + ", ".join(stale) + ")")

    # 2-3. document gates
    for gate, doc in DOC_GATES.items():
        rec = _gate_rec(state, gate)
        if rec and rec["status"] == "skipped":
            passed.append(gate)
            continue
        path = edit / doc
        if not path.exists():
            return result(gate, f"create {doc} from templates/{doc} and fill it")
        holes = unfilled_lines(path)
        if holes:
            return result(gate, f"fill {doc}: {len(holes)} placeholder(s) left, first: {holes[0][:80]}")
        if not rec:
            return result(gate, f"disclose {doc} and offer the {gate} gate", gate=gate)
        if rec.get("hash") != file_hash(path):
            return result(gate, f"{doc} changed after approval: disclose the change and offer the {gate} gate again",
                          gate=gate, why="stale")
        if rec.get("inputs", {}) != {k: v for k, v in _upstream_hashes(edit, gate).items() if k in rec.get("inputs", {})}:
            return result(gate, f"an input of {doc} changed after approval: update {doc}, offer the {gate} gate again",
                          gate=gate, why="stale")
        passed.append(gate)

    # 4. EDL
    if not (edit / EDL).exists():
        return result("edl", f"write {EDL} from the approved storyboard, then run check-edl")
    errors, _warn, _sug = check_edl(edit, quiet=True)
    if errors:
        return result("edl", f"{EDL} has {len(errors)} error(s): run check-edl and fix them")

    # 5-6. render gates
    current = _upstream_hashes(edit, "final")
    for gate in RENDER_GATES:
        rec = _gate_rec(state, gate)
        if rec and rec["status"] == "skipped":
            passed.append(gate)
            continue
        r = _latest_render(state, gate)
        if not r or r.get("inputs") != current:
            return result(gate, f"render the {gate}: render.py <edit> --kind {gate}"
                          + (" (inputs changed since v%d)" % r["version"] if r else ""))
        q = state.get("qc", {}).get(f"v{r['version']}")
        if not q:
            return result(gate, f"run qc.py on v{r['version']}")
        if q["exit"] == 2:
            return result(gate, f"QC FAIL on v{r['version']}: fix (within the whitelist or with the user) and render again")
        if not rec or rec.get("version") != r["version"]:
            return result(gate, f"show v{r['version']} with its QC report and offer the {gate} gate", gate=gate)
        passed.append(gate)

    fin = _latest_render(state, "final")
    return result("done", f"final approved: deliver renders/v{fin['version']}.mp4 and append a session entry to {PROJECT}")


def cmd_status(args) -> int:
    edit = edit_dir_of(args.path)
    st = compute_status(edit)
    state = st["state"]
    print(f"Montage: {Path(state.get('videos_dir', edit.parent)).name} · {st['step']}"
          + (f" · gate {st['gate']} waits for the user" if st["gate"] else ""))
    print(f"next: {st['action']}")
    marks = []
    for g in GATES:
        rec = _gate_rec(state, g)
        mark = "approved" if g in st["passed"] and rec and rec["status"] == "approved" else (
            "skipped" if rec and rec["status"] == "skipped" else ("stale" if rec else "open"))
        marks.append(f"{g}={mark}")
    print("gates: " + "  ".join(marks))
    if state.get("renders"):
        last = state["renders"][-1]
        q = state.get("qc", {}).get(f"v{last['version']}")
        print(f"last render: v{last['version']} ({last['kind']})" + (f", QC exit {q['exit']}" if q else ", no QC yet"))
    return 0


# ---------------------------------------------------------------- gates


def cmd_approve(args) -> int:
    edit = edit_dir_of(args.edit)
    gate = args.gate
    st = compute_status(edit)
    if st["gate"] != gate:
        raise MontageError(f"the {gate} gate is not the one waiting. Current step: {st['step']} — {st['action']}")
    state = st["state"]
    rec = {"status": "approved", "at": now()}
    if gate in DOC_GATES:
        rec["hash"] = file_hash(edit / DOC_GATES[gate])
        rec["inputs"] = _upstream_hashes(edit, gate)
    else:
        r = _latest_render(state, gate)
        rec["version"] = r["version"]
        rec["fingerprint"] = r["fingerprint"]
    if args.note:
        rec["note"] = args.note
    state["gates"][gate] = rec
    log_event(state, "approve", gate=gate, **({"version": rec["version"]} if "version" in rec else {}))
    save_state(edit, state)
    if gate == "brief" and not (edit / STORYBOARD).exists():
        shutil.copy(TEMPLATES / STORYBOARD, edit / STORYBOARD)
        print(f"created {STORYBOARD} from the template")
    print(f"{gate}: approved")
    return cmd_status(argparse.Namespace(path=str(edit)))


def cmd_skip(args) -> int:
    edit = edit_dir_of(args.edit)
    state = load_state(edit)
    rec = _gate_rec(state, args.gate)
    if rec and rec["status"] == "approved" and args.gate in compute_status(edit)["passed"]:
        raise MontageError(f"{args.gate} is already approved; nothing to skip")
    state["gates"][args.gate] = {"status": "skipped", "at": now(), "reason": args.reason}
    log_event(state, "skip", gate=args.gate, reason=args.reason)
    save_state(edit, state)
    if args.gate == "brief" and not (edit / STORYBOARD).exists():
        shutil.copy(TEMPLATES / STORYBOARD, edit / STORYBOARD)
    print(f"{args.gate}: skipped ({args.reason})")
    return cmd_status(argparse.Namespace(path=str(edit)))


def cmd_reopen(args) -> int:
    edit = edit_dir_of(args.edit)
    state = load_state(edit)
    later = GATES[GATES.index(args.gate):]
    removed = [g for g in later if state["gates"].pop(g, None)]
    log_event(state, "reopen", gate=args.gate, reason=args.reason, removed=removed)
    save_state(edit, state)
    print(f"reopened {args.gate}: cleared {', '.join(removed) or 'nothing'} ({args.reason})")
    return cmd_status(argparse.Namespace(path=str(edit)))


# ---------------------------------------------------------------- doctor


def _engines_in_use(edit: Path) -> set[str]:
    used = set()
    if (edit / EDL).exists():
        edl = json.loads((edit / EDL).read_text(encoding="utf-8"))
        used |= {s["engine"] for s in edl.get("slots", [])}
        if edl.get("mode") == "composition":
            used.add("hyperframes")
        if (edl.get("captions") or {}).get("style", "none") != "none":
            used.add("ass")
    sb = edit / STORYBOARD
    if sb.exists():
        rows = [ln for ln in sb.read_text(encoding="utf-8").splitlines() if ln.strip().startswith("|")]
        if rows:
            head = [c.strip().lower() for c in rows[0].strip().strip("|").split("|")]
            if "engine" in head:
                col = head.index("engine")
                for ln in rows[2:]:
                    cells = [c.strip().lower() for c in ln.strip().strip("|").split("|")]
                    if col < len(cells):
                        used |= {t for t in re.findall(r"[a-z]+", cells[col]) if t in ENGINES}
    brief = edit / BRIEF
    if brief.exists() and re.search(r"(?im)^\s*-?\s*\**mode\**\s*:\s*composition", brief.read_text(encoding="utf-8")):
        used.add("hyperframes")
    return used


def cmd_doctor(args) -> int:
    edit = edit_dir_of(args.edit) if args.edit else None
    ok = True

    def line(name, good, detail):
        nonlocal ok
        ok &= bool(good)
        print(f"{'ok ' if good else 'NO '} {name:<14} {detail}")

    for tool in ("ffmpeg", "ffprobe", "uv"):
        found = shutil.which(tool)
        line(tool, found, found or "missing: see references/install.md")
    if shutil.which("ffmpeg"):
        filters = run(["ffmpeg", "-hide_banner", "-filters"]).stdout
        line("libass", re.search(r"\ssubtitles\s", filters), "subtitles filter present" if re.search(
            r"\ssubtitles\s", filters) else "ffmpeg built without libass: captions and ASS slots cannot burn")
    if shutil.which("uv"):
        p = subprocess.run(["uv", "run", "--script", str(SCRIPTS / "transcribe.py"), "--doctor"]
                           + (["--model", args.model] if args.model else []),
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        print("--- transcription")
        print((p.stdout + p.stderr).strip())
        print("---")
        line("whisper", p.returncode == 0, "ready" if p.returncode == 0 else "not ready (see above)")
    used = _engines_in_use(edit) if edit else set(ENGINES)
    print(f"engines to check: {', '.join(sorted(used)) or 'none named yet'}")
    if "hyperframes" in used:
        node = shutil.which("node")
        ver = run(["node", "--version"]).stdout.strip() if node else ""
        major = int(re.match(r"v(\d+)", ver).group(1)) if re.match(r"v(\d+)", ver) else 0
        line("node", major >= 22, f"{ver or 'missing'} (HyperFrames needs >= 22)")
        line("npx", shutil.which("npx"), shutil.which("npx") or "missing")
    if "lottie" in used:
        try:
            import rlottie_python  # noqa: F401
            line("rlottie", True, "rlottie-python importable")
        except Exception as exc:  # noqa: BLE001
            line("rlottie", False, f"rlottie-python missing: {exc}")
    return 0 if ok else 1


# ---------------------------------------------------------------- check-edl

PAD_MIN, PAD_MAX, AIR_WARN = 0.03, 0.20, 0.40
SNAP_WINDOW, SNAP_BEFORE, SNAP_AFTER = 0.30, 0.05, 0.08
SILENCE_DB, SILENCE_MIN = -35, 0.12


def source_silences(edit: Path, name: str, path: Path) -> list[tuple[float, float]]:
    """Measured silences of a source (ffmpeg silencedetect), cached per source fingerprint."""
    cache = edit / "transcripts" / f"{name}.silence.json"
    fp = fingerprint(path)
    key = f"{fp}:{SILENCE_DB}:{SILENCE_MIN}"
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("key") == key:
            return [tuple(s) for s in data["silences"]]
    p = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af",
             f"silencedetect=noise={SILENCE_DB}dB:d={SILENCE_MIN}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", p.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", p.stderr)]
    sil = list(zip(starts, ends + [duration(path)] * (len(starts) - len(ends))))
    cache.write_text(json.dumps({"key": key, "silences": sil}), encoding="utf-8")
    return sil


def check_edl(edit: Path, quiet: bool = False):
    """Returns (errors, warnings, suggestions). Suggestions: (range index, field, old, new, why)."""
    import jsonschema

    errors, warns, sugg = [], [], []
    try:
        edl = load_edl(edit)
    except (json.JSONDecodeError, MontageError) as exc:
        return [f"{EDL} unreadable: {exc}"], [], []
    schema = json.loads((SCRIPTS / "edl.schema.json").read_text(encoding="utf-8"))
    for e in jsonschema.Draft202012Validator(schema).iter_errors(edl):
        errors.append(f"schema: {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}")
    if errors:
        return errors, warns, sugg
    state = load_state(edit)
    for name, path in edl["sources"].items():
        if not Path(path).exists():
            errors.append(f"source {name}: file not found {path}")
        elif name not in state.get("sources", {}):
            warns.append(f"source {name} is not in state.json: run `montage.py new --refresh`")
    if errors:
        return errors, warns, sugg
    durs = {n: duration(Path(p)) for n, p in edl["sources"].items()}
    for i, r in enumerate(edl["ranges"]):
        tag = f"range {i} ({r['source']} {r['start']:.2f}-{r['end']:.2f})"
        if r["source"] not in edl["sources"]:
            errors.append(f"{tag}: unknown source")
            continue
        if r["end"] <= r["start"]:
            errors.append(f"{tag}: end is not after start")
            continue
        if r["end"] > durs[r["source"]] + 0.01:
            errors.append(f"{tag}: ends after the source ({durs[r['source']]:.2f} s)")
        words = transcript_words(edit, r["source"])
        if not words:
            warns.append(f"{tag}: no transcript words to check the edges against")
            continue
        for edge in ("start", "end"):
            t = float(r[edge])
            inside = [w for w in words if w["start"] + 0.03 < t < w["end"] - 0.03]
            if inside:
                errors.append(f"{tag}: {edge} {t:.2f} cuts inside the word '{inside[0]['text']}' "
                              f"({inside[0]['start']:.2f}-{inside[0]['end']:.2f})")
        kept = [w for w in words if w["end"] > r["start"] and w["start"] < r["end"]]
        if kept:
            lead = kept[0]["start"] - r["start"]
            tail = r["end"] - kept[-1]["end"]
            if lead > AIR_WARN:
                warns.append(f"{tag}: {lead:.2f} s of air before '{kept[0]['text']}'")
            elif 0 <= lead < PAD_MIN:
                warns.append(f"{tag}: start pad {lead * 1000:.0f} ms before '{kept[0]['text']}' (< {PAD_MIN * 1000:.0f} ms)")
            if tail > AIR_WARN:
                warns.append(f"{tag}: {tail:.2f} s of air after '{kept[-1]['text']}'")
            elif 0 <= tail < PAD_MIN:
                warns.append(f"{tag}: end pad {tail * 1000:.0f} ms after '{kept[-1]['text']}' (< {PAD_MIN * 1000:.0f} ms)")
        # snap edges to the measured silence (word times drift; the silence boundary is measured).
        # A snap never moves an edge INTO the first or last kept word: a soft onset ("th", "f") sits
        # under the silence threshold, so a silence end later than the word start is not trusted.
        if not kept:
            continue
        sil = source_silences(edit, r["source"], Path(edl["sources"][r["source"]]))
        s0, first = float(r["start"]), kept[0]
        near_end = [e for _s, e in sil if abs(e - s0) <= SNAP_WINDOW]
        if near_end:
            e = min(near_end, key=lambda x: abs(x - s0))
            prev_end = max([w["end"] for w in words if w["end"] <= first["start"]], default=0.0)
            new = round(min(max(e - SNAP_BEFORE, prev_end + 0.01), first["start"] - PAD_MIN), 3)
            if abs(new - s0) >= 0.02:
                sugg.append((i, "start", s0, new, f"speech resumes at {e:.2f} (silence end), "
                                                  f"'{first['text']}' at {first['start']:.2f}"))
        e0, last = float(r["end"]), kept[-1]
        near_start = [s for s, _e in sil if abs(s - e0) <= SNAP_WINDOW]
        if near_start:
            s = min(near_start, key=lambda x: abs(x - e0))
            next_start = min([w["start"] for w in words if w["start"] >= last["end"]], default=durs[r["source"]])
            new = round(max(min(s + SNAP_AFTER, next_start - 0.01), last["end"] + PAD_MIN), 3)
            if abs(new - e0) >= 0.02:
                sugg.append((i, "end", e0, new, f"speech stops at {s:.2f} (silence start), "
                                                f"'{last['text']}' ends {last['end']:.2f}"))
    # a phrase that ends one range and starts the next is a retake kept twice
    ow = output_words(edit, edl)
    for k, c in enumerate(range_offsets(edl)[1:], 1):
        before = [norm_word(w["text"]) for w in ow if w["end"] <= c + 0.01][-6:]
        after = [norm_word(w["text"]) for w in ow if w["start"] >= c - 0.01][:6]
        rp = repeated_phrase(before + after)
        if rp:
            warns.append(f"cut {k} at {c:.2f} s: '{' '.join(rp)}' is said on both sides (a retake kept twice?)")
    total = output_duration(edl)
    for slot in edl.get("slots", []):
        tag = f"slot {slot['id']} ({slot['engine']})"
        if slot["engine"] not in ENGINES:
            errors.append(f"{tag}: unknown engine; known: {', '.join(ENGINES)}")
            continue
        if edl["mode"] not in ENGINES[slot["engine"]]["modes"]:
            errors.append(f"{tag}: engine does not work in {edl['mode']} mode")
        try:
            a, b = slot_window(edl, slot)
            if b > total + 0.05:
                warns.append(f"{tag}: window {a:.2f}-{b:.2f} runs past the end ({total:.2f} s)")
        except MontageError as exc:
            errors.append(str(exc))
        if slot["engine"] == "ass":
            if not slot.get("spec") or not (edit / slot["spec"]).exists():
                errors.append(f"{tag}: needs `spec` pointing at an existing ASS title spec")
        elif not slot.get("file"):
            errors.append(f"{tag}: needs `file` (the rendered alpha video)")
        elif not (edit / slot["file"]).exists():
            warns.append(f"{tag}: {slot['file']} not rendered yet")
    if edl["mode"] == "composition":
        comp = (edl.get("composition") or {}).get("file")
        if not comp:
            errors.append("composition mode needs composition.file (the HyperFrames render)")
        elif not (edit / comp).exists():
            warns.append(f"composition {comp} not rendered yet (render.py --base-only gives its base)")
    for k, snd in enumerate(edl.get("sounds", [])):
        if not (edit / snd["file"]).exists():
            errors.append(f"sound {k}: {snd['file']} not found")
    if edl.get("music") and not (edit / edl["music"]["file"]).exists():
        errors.append(f"music: {edl['music']['file']} not found")
    if not quiet:
        for e in errors:
            print(f"ERROR {e}")
        for w in warns:
            print(f"warn  {w}")
        for i, field, old, new, why in sugg:
            print(f"snap  range {i} {field}: {old:.3f} -> {new:.3f}  ({why})")
    return errors, warns, sugg


def cmd_check_edl(args) -> int:
    edit = edit_dir_of(args.edit)
    errors, warns, sugg = check_edl(edit)
    if args.snap and sugg and not errors:
        edl = load_edl(edit)
        shutil.copy(edit / EDL, edit / (EDL + ".bak"))
        for i, field, _old, new, _why in sugg:
            edl["ranges"][i][field] = new
        (edit / EDL).write_text(json.dumps(edl, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"applied {len(sugg)} snap(s); previous EDL kept as {EDL}.bak. Re-run check-edl.")
    print(f"check-edl: {len(errors)} error(s), {len(warns)} warning(s), {len(sugg)} snap suggestion(s)")
    return 2 if errors else (1 if warns or (sugg and not args.snap) else 0)


# ---------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new", help="create edit/ next to the sources")
    p.add_argument("videos_dir")
    p.add_argument("--refresh", action="store_true", help="rescan sources of an existing edit folder")
    p.set_defaults(func=cmd_new)
    p = sub.add_parser("status", help="where the montage stands and what comes next")
    p.add_argument("path")
    p.set_defaults(func=cmd_status)
    p = sub.add_parser("approve", help="record the user's explicit `approve` for the waiting gate")
    p.add_argument("edit")
    p.add_argument("gate", choices=GATES)
    p.add_argument("--note")
    p.set_defaults(func=cmd_approve)
    p = sub.add_parser("skip", help="record the user's explicit `skip <gate>`")
    p.add_argument("edit")
    p.add_argument("gate", choices=GATES)
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_skip)
    p = sub.add_parser("reopen", help="clear a gate and every gate after it (a revision)")
    p.add_argument("edit")
    p.add_argument("gate", choices=GATES)
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_reopen)
    p = sub.add_parser("doctor", help="check tools, the Whisper model and the engines in use")
    p.add_argument("edit", nargs="?")
    p.add_argument("--model")
    p.set_defaults(func=cmd_doctor)
    p = sub.add_parser("check-edl", help="validate edl.json; --snap moves edges to measured silence")
    p.add_argument("edit")
    p.add_argument("--snap", action="store_true")
    p.set_defaults(func=cmd_check_edl)
    a = ap.parse_args()
    sys.exit(a.func(a))


if __name__ == "__main__":
    main()
