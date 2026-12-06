# Segment extraction, HDR tone mapping and two-pass loudnorm follow video-use helpers/render.py
# (MIT, Copyright (c) 2026 Browser Use; see LICENSE-video-use.txt).
"""Render a version of the montage from edit/edl.json.

    uv run --project <skill> <skill>/scripts/render.py <edit> --kind preview
    uv run --project <skill> <skill>/scripts/render.py <edit> --kind final
    uv run --project <skill> <skill>/scripts/render.py <edit> --base-only     # composition mode: the cut base

Order (the production rules are built in, not optional):
  1. every range is extracted on its own (tone-mapped if HDR, scaled to the output, graded, 30 ms
     audio fades) and the pieces are joined without re-encoding;
  2. overlay mode: alpha slots are overlaid with their first frame shifted to the slot start;
     composition mode: the HyperFrames render replaces the picture, the cut's own audio is kept;
  3. ASS title slots, then captions LAST, so nothing covers them;
  4. sounds and music are mixed under the voice, then two-pass loudnorm (-14 LUFS, -1 dBTP).
The output is always a new file renders/v<N>.mp4. It refuses to run before the storyboard gate is
passed, and a final before the preview gate is passed (or skipped) for the current inputs.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (EDL, MontageError, edit_dir_of, fingerprint, ffprobe, load_edl, load_state,  # noqa: E402
                    log_event, next_version, now, output_duration, output_words, range_offsets, save_state,
                    slot_window)
from engines.ass import captions_ass, title_ass  # noqa: E402
from grade import get_preset  # noqa: E402
from montage import _upstream_hashes, check_edl, compute_status  # noqa: E402

HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
LOUD_I, LOUD_TP, LOUD_LRA = -14.0, -1.0, 11.0
FADE = 0.03


def sh(cmd: list, what: str) -> None:
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise MontageError(f"{what} failed:\n{p.stderr.strip()[-1500:]}")


def esc_filter_path(p: Path) -> str:
    """A path inside an ffmpeg filter argument: forward slashes, escaped drive colon and quotes."""
    return p.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")


def grade_filter(edl: dict) -> str:
    g = (edl.get("grade") or "none").strip()
    if g in ("", "none"):
        return ""
    if re.fullmatch(r"[A-Za-z0-9_\-]+", g):
        try:
            return get_preset(g)
        except KeyError:
            raise MontageError(f"unknown grade preset {g}; grade.py --list-presets") from None
    return g


def fit_filter(w: int, h: int, fit: str) -> str:
    if fit == "contain-blur":
        return (f"split=2[bg][fg];[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=30:3[bgb];"
                f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs];[bgb][fgs]overlay=(W-w)/2:(H-h)/2")
    return f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}"


def extract(src: Path, a: float, b: float, edl: dict, out: Path, crf: int, preset: str) -> None:
    o = edl["output"]
    w, h, fps = o["width"], o["height"], str(o["fps"])
    probe = ffprobe(src)
    v = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    if v is None:
        raise MontageError(f"{src} has no video stream")
    pre = TONEMAP + "," if v.get("color_transfer") in HDR_TRANSFERS else ""
    post = [x for x in (grade_filter(edl), f"fps={fps},format=yuv420p") if x]
    graph = f"[0:v:0]{pre}{fit_filter(w, h, o.get('fit', 'cover'))}[fit];[fit]{','.join(post)}[v]"
    d = b - a
    af = f"afade=t=in:st=0:d={FADE},afade=t=out:st={max(0.0, d - FADE):.3f}:d={FADE}"
    sh(["ffmpeg", "-y", "-ss", f"{a:.3f}", "-i", src, "-t", f"{d:.3f}",
        "-filter_complex", graph, "-map", "[v]", "-map", "0:a:0", "-af", af,
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", out], f"extract {src.name} {a:.2f}-{b:.2f}")


def build_base(edit: Path, edl: dict, work: Path, crf: int, preset: str) -> Path:
    segs = []
    for i, r in enumerate(edl["ranges"]):
        out = work / f"seg_{i:03d}.mp4"
        print(f"  [{i:02d}] {r['source']} {r['start']:.2f}-{r['end']:.2f} {r.get('beat', '')}")
        extract(Path(edl["sources"][r["source"]]), float(r["start"]), float(r["end"]), edl, out, crf, preset)
        segs.append(out)
    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in segs), encoding="utf-8")
    base = work / "base.mp4"
    sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", base], "concat")
    return base


def anchored_time(edl: dict, item: dict) -> float:
    if "anchor" in item:
        return slot_window(edl, {"anchor": item["anchor"], "duration": 0.001, "id": "sound"})[0]
    return float(item.get("start", 0.0))


def loudnorm(src: Path, dst: Path, total: float) -> dict:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(src), "-af",
                        f"loudnorm=I={LOUD_I}:TP={LOUD_TP}:LRA={LOUD_LRA}:print_format=json", "-vn", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S)
    if not m:
        raise MontageError("loudnorm measurement failed")
    meas = json.loads(m.group(0))
    af = (f"loudnorm=I={LOUD_I}:TP={LOUD_TP}:LRA={LOUD_LRA}:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}"
          f":measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true")
    # the re-encode adds AAC padding: trim the audio back to the cut, or the file runs ~0.1 s long
    sh(["ffmpeg", "-y", "-i", src, "-c:v", "copy", "-af", f"{af},atrim=0:{total:.3f}", "-c:a", "aac", "-b:a", "192k",
        "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart", dst], "loudnorm")
    return meas


def composite(edit: Path, edl: dict, base: Path, work: Path, out: Path, crf: int, preset: str) -> list[dict]:
    o = edl["output"]
    w, h = o["width"], o["height"]
    total = output_duration(edl)
    inputs: list = ["-i", base]
    # the concat base carries the AAC priming as a video start offset (~21 ms): rebase it to 0, or
    # `-t total` below drops the last frame
    vlabel = "[b0]"
    parts: list[str] = ["[0:v]setpts=PTS-STARTPTS[b0]"]
    idx = 1
    if edl["mode"] == "composition":
        comp = edit / edl["composition"]["file"]
        if not comp.exists():
            raise MontageError(f"composition render {comp} missing: render it with engines/hyperframes.py")
        cd = float(ffprobe(comp)["format"]["duration"])
        if abs(cd - total) > 0.1:
            raise MontageError(f"composition is {cd:.2f} s but the cut is {total:.2f} s; rebuild it on the current base")
        inputs += ["-i", comp]
        vlabel = f"[{idx}:v]"
        parts.clear()  # the composition replaces the base picture: no [b0]
        idx += 1
    placed = []
    for slot in edl.get("slots", []):
        a, b = slot_window(edl, slot)
        rec = {"id": slot["id"], "engine": slot["engine"], "window": [round(a, 3), round(b, 3)]}
        if slot["engine"] == "ass":
            ass_out = work / f"slot_{slot['id']}.ass"
            fdir = title_ass(edit / slot["spec"], edit, a, b, w, h, ass_out)
            rec["file"] = str(ass_out)
            rec["fontsdir"] = str(fdir)
            placed.append(rec)
            continue
        f = edit / slot["file"]
        if not f.exists():
            raise MontageError(f"slot {slot['id']}: {f} not rendered")
        if f.suffix.lower() == ".webm":
            inputs += ["-c:v", "libvpx-vp9"]  # the native VP9 decoder drops the alpha channel
        inputs += ["-i", f]
        parts.append(f"[{idx}:v]format=rgba,setpts=PTS-STARTPTS+{a:.3f}/TB[s{idx}]")
        parts.append(f"{vlabel}[s{idx}]overlay=0:0:format=auto:eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[v{idx}]")
        vlabel = f"[v{idx}]"
        rec["file"] = str(f)
        placed.append(rec)
        idx += 1
    subs = [(Path(r["file"]), Path(r["fontsdir"])) for r in placed if r["engine"] == "ass"]
    cap = edl.get("captions") or {"style": "none"}
    if cap.get("style", "none") != "none":
        cap_out = work / "captions.ass"
        fdir = captions_ass(output_words(edit, edl), cap, edit, w, h, total, cap_out)
        subs.append((cap_out, fdir))
    for k, (ass, fdir) in enumerate(subs):  # titles first, captions LAST
        fd = f":fontsdir='{esc_filter_path(fdir)}'" if fdir else ""
        parts.append(f"{vlabel}subtitles=filename='{esc_filter_path(ass)}'{fd}[t{k}]")
        vlabel = f"[t{k}]"
    parts.append(f"{vlabel}format=yuv420p[vout]")
    # audio: the cut's own voice, then sounds and music under it
    alabels = ["[0:a]"]
    voice = "[0:a]"
    if edl.get("music", {}).get("duck", True) and edl.get("music"):
        parts.append("[0:a]asplit=2[voice][key]")
        voice, alabels = "[voice]", ["[voice]"]
    for k, snd in enumerate(edl.get("sounds", [])):
        t = max(0.0, anchored_time(edl, snd) - float(snd.get("attack", 0.0)))
        inputs += ["-i", edit / snd["file"]]
        d = int(round(t * 1000))
        parts.append(f"[{idx}:a]aresample=48000,adelay={d}|{d},volume={snd.get('gain_db', -6)}dB[x{k}]")
        alabels.append(f"[x{k}]")
        idx += 1
    if edl.get("music"):
        mu = edl["music"]
        inputs += ["-stream_loop", "-1", "-i", edit / mu["file"]]
        parts.append(f"[{idx}:a]aresample=48000,atrim=0:{total:.3f},volume={mu.get('gain_db', -18)}dB[mraw]")
        if mu.get("duck", True):
            parts.append("[mraw][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[m]")
        else:
            parts.append("[mraw]anull[m]")
        alabels.append("[m]")
        idx += 1
    if len(alabels) > 1:
        parts.append(f"{''.join(alabels)}amix=inputs={len(alabels)}:normalize=0:duration=first[aout]")
    else:
        parts.append(f"{voice}anull[aout]")
    sh(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(parts), "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart", out], "composite")
    return placed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("edit")
    ap.add_argument("--kind", choices=("preview", "final"))
    ap.add_argument("--base-only", action="store_true", help="write the cut base for a HyperFrames composition")
    a = ap.parse_args()
    if not a.kind and not a.base_only:
        ap.error("--kind preview|final or --base-only")
    edit = edit_dir_of(a.edit)
    st = compute_status(edit)
    if "storyboard" not in st["passed"]:
        raise MontageError(f"the storyboard gate is not passed. Current step: {st['step']} — {st['action']}", 3)
    if a.kind == "final" and "preview" not in st["passed"]:
        raise MontageError(f"the preview gate is not passed for the current inputs. Current step: {st['step']} — "
                           f"{st['action']}", 3)
    errors, _w, _s = check_edl(edit, quiet=True)
    if errors:
        raise MontageError(f"{EDL} has errors; run montage.py check-edl:\n  " + "\n  ".join(errors[:5]))
    edl = load_edl(edit)
    for need in ("ffmpeg", "ffprobe"):
        if not shutil.which(need):
            raise MontageError(f"{need} not found")
    crf, preset = (22, "medium") if a.kind == "preview" else (18, "medium")
    t0 = time.time()
    if a.base_only:
        work = edit / "animations" / "_composition"
        work.mkdir(parents=True, exist_ok=True)
        base = build_base(edit, edl, work, 18, "medium")
        print(f"base for the composition: {base} ({output_duration(edl):.2f} s). Build the HyperFrames "
              f"composition on it, then render.py --kind preview.")
        return
    n = next_version(edit)
    work = edit / "renders" / "_work" / f"v{n}"
    work.mkdir(parents=True, exist_ok=True)
    print(f"v{n} ({a.kind}): extracting {len(edl['ranges'])} range(s)")
    base = build_base(edit, edl, work, crf, preset)
    comp = work / "composite.mp4"
    print("compositing" + (f" {len(edl.get('slots', []))} slot(s)" if edl.get("slots") else "")
          + (" + captions" if (edl.get("captions") or {}).get("style", "none") != "none" else ""))
    placed = composite(edit, edl, base, work, comp, crf, preset)
    out = edit / "renders" / f"v{n}.mp4"
    if out.exists():
        raise MontageError(f"{out} exists; versions are never overwritten")
    meas = None
    if edl.get("loudnorm", True):
        print("loudnorm (two pass, -14 LUFS / -1 dBTP)")
        meas = loudnorm(comp, out, output_duration(edl))
    else:
        shutil.copy(comp, out)
    state = load_state(edit)
    rec = {"version": n, "kind": a.kind, "file": f"renders/v{n}.mp4", "fingerprint": fingerprint(out), "at": now(),
           "inputs": _upstream_hashes(edit, "final"), "expected_duration": round(output_duration(edl), 3),
           "seams": [round(x, 3) for x in range_offsets(edl)[1:]], "slots": placed, "base": str(base),
           "seconds": round(time.time() - t0, 1)}
    if meas:
        rec["loudness_in"] = {"I": meas["input_i"], "TP": meas["input_tp"]}
    state.setdefault("renders", []).append(rec)
    log_event(state, "render", version=n, kind=a.kind)
    save_state(edit, state)
    print(f"rendered {out} in {rec['seconds']} s. Next: qc.py {edit} (v{n})")


if __name__ == "__main__":
    main()
