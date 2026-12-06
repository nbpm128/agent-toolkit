"""Quality control of a rendered version: measurements of the file, never of the log.

    uv run --project <skill> <skill>/scripts/qc.py <edit> [--version N] [--no-seams]

Checks (all on renders/vN.mp4 itself):
  technical  streams, size, duration against the EDL, black frames, frozen frames, long silences
  loudness   integrated loudness, true peak, clipping
  slots      every graphic slot is visible inside its window (alpha coverage, or ASS drawn on black)
  seams      the words heard in an isolated window around every cut against the words the EDL keeps
             there: doubled phrases (a retake left in) and words missing at the cut
Writes qc/vN/report.json and qc/vN/sheet.png (frames at every cut and slot), records the verdict in
state.json, and exits 0 PASS, 1 PASS_WITH_WARNINGS, 2 FAIL. A check that could not run is reported
as missing coverage: it is never counted as a pass.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (SCRIPTS, MontageError, edit_dir_of, ffprobe, load_edl, load_state, log_event, now,  # noqa: E402
                    output_words, repeated_phrase, run, save_state)

SEV = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
TOL_FRAMES = 2
LOUD_TARGET, LOUD_TOL, TP_MAX = -14.0, 1.5, -1.0
BLACK_MIN, FREEZE_MIN, SILENCE_MIN, SILENCE_DB = 0.10, 0.60, 0.70, -40
SEAM_HALF = 2.75           # seconds of render on each side of a cut, transcribed in isolation
EDGE_IGNORE = 0.5          # words this close to a window edge are not judged (Whisper clips them)
ALPHA_MIN_PIXELS = 50


def norm(t: str) -> str:
    return re.sub(r"[^\w']", "", t.lower())


class Report:
    def __init__(self):
        self.issues, self.coverage = [], {}

    def add(self, sev: str, check: str, what: str, t: float | None = None, **ev):
        self.issues.append({"severity": sev, "check": check, "time": None if t is None else round(t, 2),
                            "what": what, "evidence": ev})

    def verdict(self) -> tuple[str, int]:
        sevs = {i["severity"] for i in self.issues}
        missing = [k for k, v in self.coverage.items() if v != "done"]
        if sevs & {"CRITICAL", "HIGH"}:
            return "FAIL", 2
        if "MEDIUM" in sevs or missing:
            return "PASS_WITH_WARNINGS", 1
        return "PASS", 0


def technical(video: Path, rec: dict, edl: dict, rep: Report) -> None:
    pr = ffprobe(video)
    v = [s for s in pr["streams"] if s["codec_type"] == "video"]
    a = [s for s in pr["streams"] if s["codec_type"] == "audio"]
    if not v:
        rep.add("CRITICAL", "streams", "no video stream")
    if not a:
        rep.add("CRITICAL", "streams", "no audio stream")
    if v:
        o = edl["output"]
        if (v[0]["width"], v[0]["height"]) != (o["width"], o["height"]):
            rep.add("HIGH", "streams", f"size {v[0]['width']}x{v[0]['height']}, EDL asks {o['width']}x{o['height']}")
    dur = float(pr["format"]["duration"])
    exp = rec["expected_duration"]
    fps = float(Fraction(str(edl["output"]["fps"])))
    diff = abs(dur - exp)
    if diff > 1.0:
        rep.add("CRITICAL", "duration", f"{dur:.2f} s, EDL expects {exp:.2f} s", measured=dur, expected=exp)
    elif diff > TOL_FRAMES / fps + 0.02:
        rep.add("HIGH", "duration", f"{dur:.3f} s, EDL expects {exp:.3f} s ({diff * 1000:.0f} ms off)", measured=dur)
    p = run(["ffmpeg", "-hide_banner", "-nostats", "-i", video, "-vf",
             f"blackdetect=d={BLACK_MIN}:pix_th=0.10,freezedetect=n=0.003:d={FREEZE_MIN}",
             "-af", f"silencedetect=noise={SILENCE_DB}dB:d={SILENCE_MIN}", "-f", "null", "-"])
    for s, e in re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+)", p.stderr):
        rep.add("HIGH", "black", f"black frames {float(s):.2f}-{float(e):.2f}", float(s))
    for s in re.findall(r"freeze_start: ([0-9.]+)", p.stderr):
        rep.add("MEDIUM", "freeze", f"picture frozen for >= {FREEZE_MIN} s from {float(s):.2f}", float(s))
    sil_s = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", p.stderr)]
    sil_d = [float(x) for x in re.findall(r"silence_duration: ([0-9.]+)", p.stderr)]
    for s, d in zip(sil_s, sil_d):
        rep.add("MEDIUM", "dead-air", f"{d:.2f} s below {SILENCE_DB} dB from {s:.2f}", s, duration=d)
    rep.coverage["technical"] = "done"


def loudness(video: Path, edl: dict, rep: Report) -> dict:
    p = run(["ffmpeg", "-hide_banner", "-nostats", "-i", video, "-map", "0:a:0", "-af",
             "ebur128=peak=true:framelog=quiet,volumedetect", "-f", "null", "-"])
    i = re.findall(r"I:\s+(-?[0-9.]+) LUFS", p.stderr)
    tp = re.findall(r"Peak:\s+(-?[0-9.]+|-inf) dBFS", p.stderr)
    mx = re.findall(r"max_volume: (-?[0-9.]+) dB", p.stderr)
    if not i or not mx:
        rep.coverage["loudness"] = "unavailable"
        return {}
    m = {"integrated": float(i[-1]), "true_peak": float(tp[-1]) if tp and tp[-1] != "-inf" else None,
         "sample_peak": float(mx[-1])}
    if m["sample_peak"] >= -0.1:
        rep.add("CRITICAL", "clipping", f"sample peak {m['sample_peak']:.1f} dBFS (clipped)", **m)
    if m["true_peak"] is not None and m["true_peak"] > TP_MAX + 0.1:
        rep.add("MEDIUM", "true-peak", f"true peak {m['true_peak']:.1f} dBTP > {TP_MAX}", **m)
    if edl.get("loudnorm", True) and abs(m["integrated"] - LOUD_TARGET) > LOUD_TOL:
        rep.add("MEDIUM", "loudness", f"{m['integrated']:.1f} LUFS, target {LOUD_TARGET} ± {LOUD_TOL}", **m)
    rep.coverage["loudness"] = "done"
    return m


def alpha_pixels(media: Path, t: float, w: int, h: int, decoder: list[str]) -> int:
    p = subprocess.run(["ffmpeg", "-v", "error", *decoder, "-ss", f"{max(0.0, t):.3f}", "-i", str(media), "-frames:v", "1",
                        "-vf", "format=rgba,alphaextract,scale=270:-1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                       capture_output=True)
    return sum(1 for b in p.stdout if b > 16) * (w // 270) ** 2


def ass_pixels(ass: Path, fontsdir: str, t: float, w: int, h: int) -> int:
    esc = lambda p: Path(p).resolve().as_posix().replace(":", r"\:").replace("'", r"\'")  # noqa: E731
    fd = f":fontsdir='{esc(fontsdir)}'" if fontsdir else ""
    p = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=black:s={w}x{h}:r=30:d={t + 0.2:.3f}",
                        "-vf", f"subtitles=filename='{esc(ass)}'{fd},trim=start={t:.3f},setpts=PTS-STARTPTS,scale=270:-1",
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    return sum(1 for b in p.stdout if b > 24) * (w // 270) ** 2


def slots(rec: dict, edl: dict, rep: Report) -> None:
    w, h = edl["output"]["width"], edl["output"]["height"]
    if not rec.get("slots"):
        rep.coverage["slots"] = "done"
        return
    for s in rec["slots"]:
        a, b = s["window"]
        span = b - a
        probes = [a + span * f for f in (0.15, 0.5, 0.85)]
        if s["engine"] == "ass":
            counts = [ass_pixels(Path(s["file"]), s.get("fontsdir", ""), t, w, h) for t in probes]
        else:
            f = Path(s["file"])
            dec = ["-c:v", "libvpx-vp9"] if f.suffix.lower() == ".webm" else []
            fd = float(ffprobe(f)["format"].get("duration", 0))
            if fd + 0.05 < span:
                rep.add("HIGH", "slot", f"slot {s['id']}: render is {fd:.2f} s, its window is {span:.2f} s", a,
                        file=str(f))
            counts = [alpha_pixels(f, t - a, w, h, dec) for t in probes]
        if not any(c >= ALPHA_MIN_PIXELS for c in counts):
            rep.add("HIGH", "slot", f"slot {s['id']} ({s['engine']}) draws nothing inside its window", a,
                    probes=[round(t, 2) for t in probes], pixels=counts)
        elif counts[1] < ALPHA_MIN_PIXELS:
            rep.add("MEDIUM", "slot", f"slot {s['id']} is empty at the middle of its window", (a + b) / 2, pixels=counts)
    rep.coverage["slots"] = "done"


def seams(edit: Path, video: Path, rec: dict, edl: dict, rep: Report, work: Path) -> None:
    cuts = rec.get("seams", [])
    if not cuts:
        rep.coverage["seams"] = "done"
        return
    total = rec["expected_duration"]
    wins = [(max(0.0, c - SEAM_HALF), min(total, c + SEAM_HALF)) for c in cuts]
    spec = ",".join(f"{a:.3f}:{b:.3f}" for a, b in wins)
    out = work / "seams.json"
    p = subprocess.run(["uv", "run", "--script", str(SCRIPTS / "transcribe.py"), "--windows", str(video), spec, "-o", str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 or not out.exists():
        rep.coverage["seams"] = "unavailable"
        rep.add("LOW", "seams", "seam transcription did not run: " + (p.stderr.strip().splitlines() or ["?"])[-1][:200])
        return
    heard_all = json.loads(out.read_text(encoding="utf-8"))
    expected_all = output_words(edit, edl)
    for c, (a, b), heard in zip(cuts, wins, heard_all):
        exp = [w for w in expected_all if w["start"] >= a - 0.05 and w["end"] <= b + 0.05]
        hw = [norm(w["text"]) for w in heard["words"] if norm(w["text"])]
        ew = [norm(w["text"]) for w in exp if norm(w["text"])]
        # A phrase said twice in a row around a cut is a retake left in. Heard twice but kept once by
        # the EDL: the source transcript hid a doubled take (HIGH). Kept twice by the EDL itself: the
        # cut chose both takes; repetition is rarely meant, so ask (MEDIUM).
        rep_heard = repeated_phrase(hw)
        if rep_heard:
            meant = " ".join(rep_heard * 2) in " ".join(ew)
            rep.add("MEDIUM" if meant else "HIGH", "seam-doubled",
                    f"'{' '.join(rep_heard)}' is heard twice around the cut at {c:.2f}"
                    + (" — the EDL keeps both takes: meant?" if meant else " — the EDL keeps it once"),
                    c, heard=" ".join(hw), expected=" ".join(ew))
        judged = [w for w in exp if w["start"] >= a + EDGE_IGNORE and w["end"] <= b - EDGE_IGNORE]
        sm = difflib.SequenceMatcher(a=ew, b=hw, autojunk=False)
        matched = {i + k for i, _j, n in sm.get_matching_blocks() for k in range(n)}
        missing = [w["text"] for k, w in enumerate(exp) if w in judged and k not in matched]
        if missing:
            rep.add("MEDIUM", "seam-words", f"around the cut at {c:.2f} the render does not say: {' '.join(missing)}",
                    c, heard=" ".join(hw), expected=" ".join(ew))
    rep.coverage["seams"] = "done"


def sheet(video: Path, rec: dict, out_dir: Path) -> Path | None:
    times = sorted({round(t, 2) for t in rec.get("seams", [])}
                   | {round((s["window"][0] + s["window"][1]) / 2, 2) for s in rec.get("slots", [])}
                   | {0.5, round(rec["expected_duration"] - 0.5, 2)})
    frames = out_dir / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    for t in times:
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, t):.2f}", "-i", video, "-frames:v", "1",
             "-vf", "scale=360:-1", frames / f"t{t:07.2f}.png"])
    pngs = sorted(frames.glob("t*.png"))
    if not pngs:
        return None
    from PIL import Image, ImageDraw

    cols = min(6, len(pngs))
    rows = (len(pngs) + cols - 1) // cols
    ims = [Image.open(p).convert("RGB") for p in pngs]
    cw, ch = ims[0].size
    board = Image.new("RGB", (cw * cols, ch * rows), "black")
    for k, (im, p) in enumerate(zip(ims, pngs)):
        x, y = (k % cols) * cw, (k // cols) * ch
        board.paste(im.resize((cw, ch)), (x, y))
        d = ImageDraw.Draw(board)
        label = f"{float(p.stem[1:]):.2f}s"
        d.rectangle([x, y, x + 9 * len(label) + 10, y + 22], fill="black")
        d.text((x + 5, y + 5), label, fill="white")
    out = out_dir / "sheet.png"
    board.save(out)
    return out if out.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("edit")
    ap.add_argument("--version", type=int)
    ap.add_argument("--no-seams", action="store_true", help="skip the seam transcription (reported as missing coverage)")
    a = ap.parse_args()
    edit = edit_dir_of(a.edit)
    state = load_state(edit)
    renders = state.get("renders", [])
    if not renders:
        raise MontageError("nothing rendered yet")
    rec = next((r for r in renders if r["version"] == a.version), None) if a.version else renders[-1]
    if rec is None:
        raise MontageError(f"no render v{a.version}")
    video = edit / rec["file"]
    edl = load_edl(edit)
    out_dir = edit / "qc" / f"v{rec['version']}"
    out_dir.mkdir(parents=True, exist_ok=True)
    rep = Report()
    technical(video, rec, edl, rep)
    loud = loudness(video, edl, rep)
    slots(rec, edl, rep)
    if a.no_seams:
        rep.coverage["seams"] = "skipped"
    else:
        seams(edit, video, rec, edl, rep, out_dir)
    sh = sheet(video, rec, out_dir)
    verdict, code = rep.verdict()
    rep.issues.sort(key=lambda i: (SEV.index(i["severity"]), i["time"] or 0))
    report = {"version": rec["version"], "file": rec["file"], "verdict": verdict, "exit": code, "at": now(),
              "coverage": rep.coverage, "loudness": loud, "issues": rep.issues, "sheet": str(sh) if sh else None,
              "frames": str(out_dir / "frames")}
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    state = load_state(edit)
    state.setdefault("qc", {})[f"v{rec['version']}"] = {"exit": code, "verdict": verdict,
                                                          "report": f"qc/v{rec['version']}/report.json", "at": now()}
    log_event(state, "qc", version=rec["version"], verdict=verdict)
    save_state(edit, state)
    print(f"QC v{rec['version']}: {verdict} (exit {code})  coverage: "
          + ", ".join(f"{k}={v}" for k, v in rep.coverage.items()))
    if loud:
        print(f"  loudness {loud['integrated']:.1f} LUFS, true peak {loud['true_peak']} dBTP, sample peak {loud['sample_peak']:.1f} dBFS")
    for i in rep.issues:
        t = f"{i['time']:7.2f}" if i["time"] is not None else "      -"
        print(f"  {i['severity']:<8} {t}  {i['check']:<13} {i['what']}")
    if not rep.issues:
        print("  no issues")
    print(f"  report {out_dir / 'report.json'}" + (f"\n  sheet  {sh}  (look at it before offering a gate)" if sh else ""))
    sys.exit(code)


if __name__ == "__main__":
    main()
