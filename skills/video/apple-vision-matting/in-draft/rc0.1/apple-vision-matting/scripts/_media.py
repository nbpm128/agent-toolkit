"""Shared media layer for the *-matting skills (an identical copy lives in each skill, so each stays self-contained).

It owns everything that does not need a model: reading and writing frames through ffmpeg, the background,
compositing a*F + (1-a)*B, the output path, the trial run and its estimate, the run record (JSON) and the
verification of the written file with a contact sheet. Works on Windows, Linux and macOS; needs ffmpeg/ffprobe.

Not checked here: whether the matte *looks* right. That is the agent's job, from the contact sheet.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

for _stream in (sys.stdout, sys.stderr):  # Cyrillic paths and logs on cp1251 consoles
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

TRIAL_SECONDS = 8.0
CONTACT_POINTS = (0.1, 0.5, 0.9)
CONTACT_ROW_HEIGHT = 360
OUTPUT_DIR = "matting"
EXIT_VERIFY_FAILED = 2
EXIT_SETUP = 3


def log(msg: str) -> None:
    print(f"[matting] {msg}", file=sys.stderr, flush=True)


def die(msg: str, code: int = 1) -> None:
    log(f"ERROR: {msg}")
    sys.exit(code)


def require_ffmpeg() -> None:
    missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    if missing:
        die(f"{', '.join(missing)} not found on PATH (see references/setup.md)", EXIT_SETUP)


# --------------------------------------------------------------------------- device

def pick_device(preference: str = "auto"):
    import torch

    if preference != "auto":
        return torch.device(preference)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def device_report() -> str:
    try:
        import torch
    except ImportError:
        return "torch not installed in this environment"
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        return f"cuda: {p.name}, {p.total_memory / 2**30:.1f} GB"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps (Apple GPU)"
    return "cpu only (slow)"


# --------------------------------------------------------------------------- probing

@dataclass
class VideoInfo:
    width: int
    height: int
    fps: str          # exact rational, e.g. "30000/1001"
    fps_float: float
    duration: float
    has_audio: bool

    @property
    def frames(self) -> int:
        return int(round(self.duration * self.fps_float))


def probe(path: Path) -> VideoInfo:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height,r_frame_rate,avg_frame_rate:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        die(f"ffprobe failed on {path}: {out.stderr.strip()[:300]}")
    data = json.loads(out.stdout)
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v:
        die(f"no video stream in {path}")
    rate = v.get("avg_frame_rate") or "0/0"
    if rate in ("0/0", "0/1"):
        rate = v.get("r_frame_rate") or "30/1"
    num, _, den = rate.partition("/")
    return VideoInfo(int(v["width"]), int(v["height"]), rate, float(num) / float(den or 1),
                     float(data.get("format", {}).get("duration") or 0),
                     any(s.get("codec_type") == "audio" for s in data.get("streams", [])))


def window(info: VideoInfo, start: float, duration: float | None) -> VideoInfo:
    """The part of the source a run covers (same size and rate, shorter)."""
    if start >= info.duration:
        die(f"--start {start}s is past the end of the source ({info.duration:.2f}s)")
    length = info.duration - start if duration is None else min(duration, info.duration - start)
    return VideoInfo(info.width, info.height, info.fps, info.fps_float, length, info.has_audio)


def _seek(start: float, duration: float | None) -> list[str]:
    args = ["-ss", f"{start:.3f}"] if start > 0 else []
    return args + (["-t", f"{duration:.3f}"] if duration is not None else [])


# --------------------------------------------------------------------------- frame IO

class FrameReader:
    """Yields HxWx3 uint8 RGB frames of a time window, optionally scaled, optionally looping."""

    def __init__(self, path: Path, size: tuple[int, int] | None = None, loop: bool = False,
                 start: float = 0.0, duration: float | None = None):
        self.path, self.size, self.loop, self.start, self.duration = path, size, loop, start, duration
        info = probe(path)
        self.w, self.h = size or (info.width, info.height)
        self._proc = self._open()

    def _open(self):
        vf = ["-vf", f"scale={self.w}:{self.h}:flags=bicubic"] if self.size else []
        return subprocess.Popen(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", *_seek(self.start, self.duration),
             "-i", str(self.path), *vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, bufsize=self.w * self.h * 3 * 4)

    def read(self) -> np.ndarray | None:
        n = self.w * self.h * 3
        buf = self._proc.stdout.read(n)
        if len(buf) < n and self.loop:
            self._proc.wait()
            self._proc = self._open()
            buf = self._proc.stdout.read(n)
        if len(buf) < n:
            return None
        return np.frombuffer(buf, np.uint8).reshape(self.h, self.w, 3)

    def __iter__(self):
        while (f := self.read()) is not None:
            yield f

    def close(self) -> None:
        if self._proc.stdout:
            self._proc.stdout.close()
        self._proc.wait()


def read_frame(path: Path, at: float) -> np.ndarray:
    info = probe(path)
    out = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", *_seek(at, None), "-i", str(path),
                          "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    n = info.width * info.height * 3
    if out.returncode != 0 or len(out.stdout) < n:
        die(f"cannot read a frame at {at:.2f}s from {path}")
    return np.frombuffer(out.stdout[:n], np.uint8).reshape(info.height, info.width, 3)


class FrameWriter:
    """Raw frames into ffmpeg. kind 'rgb': H.264 + the source audio of the same window; 'rgba': ProRes 4444
    (.mov) or VP9 alpha (.webm); 'gray': alpha matte, FFV1 (.mkv) lossless or H.264."""

    def __init__(self, out: Path, kind: str, info: VideoInfo, source: Path | None = None,
                 start: float = 0.0, duration: float | None = None):
        w, h = info.width, info.height
        pix_in = {"rgb": "rgb24", "rgba": "rgba", "gray": "gray"}[kind]
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pix_fmt", pix_in, "-s", f"{w}x{h}", "-r", info.fps, "-i", "-"]
        audio = source is not None and info.has_audio and kind != "gray"
        if audio:
            cmd += [*_seek(start, duration), "-i", str(source), "-map", "0:v:0", "-map", "1:a:0?", "-shortest"]
        ext = out.suffix.lower()
        if kind == "rgb":
            cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        elif kind == "rgba":
            if ext == ".webm":
                cmd += ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "20", "-auto-alt-ref", "0"]
            elif ext == ".mov":
                cmd += ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0"]
            else:
                die("transparent output must be .mov (ProRes 4444) or .webm (VP9 alpha)")
        else:
            cmd += ["-c:v", "ffv1", "-pix_fmt", "gray"] if ext == ".mkv" else ["-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p"]
        if audio:
            cmd += ["-c:a", "libopus" if ext == ".webm" else "aac", "-b:a", "192k"]
        cmd.append(str(out))
        out.parent.mkdir(parents=True, exist_ok=True)
        self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, frame: np.ndarray) -> None:
        self._proc.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())

    def close(self) -> None:
        self._proc.stdin.close()
        if self._proc.wait() != 0:
            die("ffmpeg failed while writing the output")


# --------------------------------------------------------------------------- background and compositing

NAMED_COLOURS = {"green": "#00b140", "blue": "#0047bb", "black": "#000000", "white": "#ffffff"}
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")


def parse_color(spec: str) -> np.ndarray:
    s = NAMED_COLOURS.get(spec.lower(), spec).lstrip("#")
    if len(s) != 6:
        die(f"bad colour '{spec}': use #rrggbb or {', '.join(NAMED_COLOURS)}")
    return np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)], np.uint8)


class Background:
    """--bg: a colour name or #rrggbb, 'blur' / 'blur:N' (the source itself, blurred), an image (cover-fit) or a
    video (scaled, looped)."""

    def __init__(self, spec: str, width: int, height: int):
        self.w, self.h = width, height
        self.color = self.image = self.video = None
        self.blur = 0
        low = spec.lower()
        if low == "blur" or low.startswith("blur:"):
            self.blur = int(low.split(":", 1)[1]) if ":" in low else max(15, width // 40)
        elif Path(spec).is_file():
            p = Path(spec)
            if p.suffix.lower() in IMAGE_EXTS:
                self.image = self._cover(p)
            else:
                self.video = FrameReader(p, size=(width, height), loop=True)
        else:
            self.color = np.broadcast_to(parse_color(spec), (height, width, 3))

    def _cover(self, p: Path) -> np.ndarray:
        from PIL import Image

        img = Image.open(p).convert("RGB")
        scale = max(self.w / img.width, self.h / img.height)
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
        x, y = (img.width - self.w) // 2, (img.height - self.h) // 2
        return np.asarray(img.crop((x, y, x + self.w, y + self.h)))

    def frame(self, source_rgb: np.ndarray) -> np.ndarray:
        if self.blur:
            from PIL import Image, ImageFilter

            # Blur a quarter-size copy and scale it back: same look for a background, ~10x cheaper.
            img = Image.fromarray(source_rgb)
            small = img.resize((max(1, self.w // 4), max(1, self.h // 4)), Image.BILINEAR)
            small = small.filter(ImageFilter.GaussianBlur(max(1, self.blur / 4)))
            return np.asarray(small.resize((self.w, self.h), Image.BILINEAR))
        if self.video is not None:
            f = self.video.read()
            return f if f is not None else np.zeros((self.h, self.w, 3), np.uint8)
        return self.image if self.image is not None else self.color


_ACCEL = None  # torch device for compositing; set by set_accelerator() when a GPU is in use


def set_accelerator(device) -> None:
    """Composite on the GPU the model already uses: on CPU this step was the slowest part of a run (~70 ms/frame
    at 1080x1920)."""
    global _ACCEL
    _ACCEL = device if getattr(device, "type", "cpu") in ("cuda", "mps") else None


def composite(fg_rgb: np.ndarray, a8: np.ndarray, bg_rgb: np.ndarray) -> np.ndarray:
    """a*F + (1-a)*B (a8: HxW uint8 alpha)."""
    if _ACCEL is not None:
        import torch

        h, w = a8.shape
        f = torch.from_numpy(np.ascontiguousarray(fg_rgb)).to(_ACCEL, non_blocking=True).float()
        b = torch.from_numpy(np.ascontiguousarray(np.broadcast_to(bg_rgb, (h, w, 3)))).to(_ACCEL, non_blocking=True).float()
        a = torch.from_numpy(np.ascontiguousarray(a8)).to(_ACCEL, non_blocking=True).float().div_(255).unsqueeze_(-1)
        return (b + (f - b) * a).add_(0.5).clamp_(0, 255).to(torch.uint8).cpu().numpy()
    a = a8[..., None].astype(np.uint16)
    out = fg_rgb.astype(np.uint16) * a
    out += np.asarray(bg_rgb, np.uint16) * (255 - a)
    out += 127
    out //= 255
    return out.astype(np.uint8)


def soften_mask(mask: np.ndarray, dilate_px: int = 0, feather_px: int = 0) -> np.ndarray:
    """Binary mask -> float alpha: grow (dilate > 0) or shrink (< 0), then a Gaussian feather."""
    from PIL import Image, ImageFilter

    img = Image.fromarray(mask.astype(np.uint8) * 255)
    if dilate_px:
        size = abs(dilate_px) * 2 + 1
        img = img.filter(ImageFilter.MaxFilter(size) if dilate_px > 0 else ImageFilter.MinFilter(size))
    if feather_px > 0:
        img = img.filter(ImageFilter.GaussianBlur(feather_px))
    return np.asarray(img, np.float32) / 255.0


# --------------------------------------------------------------------------- CLI shared by every matting script

MODES = ("composite", "transparent", "alpha")
MODE_EXT = {"composite": ".mp4", "transparent": ".mov", "alpha": ".mkv"}


def add_common_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("input", type=Path, nargs="?", help="source video")
    ap.add_argument("-o", "--output", type=Path,
                    help=f"default: {OUTPUT_DIR}/<stem>.<skill>-<variant>[-trial].<ext> next to the source, never overwritten")
    ap.add_argument("--mode", choices=MODES, default="composite",
                    help="composite: new background (.mp4); transparent: alpha video (.mov ProRes 4444 or .webm); alpha: matte only (.mkv)")
    ap.add_argument("--bg", default="green",
                    help="composite background: green|blue|black|white|#rrggbb, blur or blur:N, an image path, or a video path (looped)")
    ap.add_argument("--start", type=float, default=0.0, help="start time in seconds")
    ap.add_argument("--duration", type=float, help="seconds to process (default: to the end)")
    ap.add_argument("--trial", action=argparse.BooleanOptionalAction, default=False,
                    help=f"process {TRIAL_SECONDS:g} s from --start, measure speed, estimate the full run")
    ap.add_argument("--from", dest="from_record", type=Path,
                    help="repeat a previous run from its JSON record; flags given here override it (e.g. --from trial.json --no-trial)")
    ap.add_argument("--device", default="auto", help="auto (cuda > mps > cpu) | cuda | mps | cpu")


def parse(ap: argparse.ArgumentParser, argv: list[str] | None = None) -> argparse.Namespace:
    """Parse, letting --from <record.json> supply defaults (output path excluded: a repeat writes a new file)."""
    a = ap.parse_args(argv)
    if a.from_record:
        rec = json.loads(a.from_record.read_text(encoding="utf-8"))
        saved = {k: v for k, v in rec.get("args", {}).items() if k not in ("output", "from_record")}
        for k, v in saved.items():
            if k in ("input",) or (isinstance(v, str) and k.endswith(("_path", "_file"))):
                saved[k] = Path(v) if v is not None else None
        if saved.get("input"):
            saved["input"] = Path(saved["input"])
        ap.set_defaults(**saved)
        a = ap.parse_args(argv)
    return a


def output_path(src: Path, skill: str, variant: str, ext: str, trial: bool) -> Path:
    # Plain string joins: Path.with_suffix() would treat ".rvm-blur-trial" as the extension and cut it off.
    base = str(src.parent / OUTPUT_DIR / f"{src.stem}.{skill}-{variant}{'-trial' if trial else ''}")
    p, n = Path(base + ext), 2
    while p.exists() or Path(str(p) + ".json").exists():
        p, n = Path(f"{base}-{n}{ext}"), n + 1
    return p


def sibling(path: Path, tail: str) -> Path:
    """`clip.rvm-blur.mp4` + `.alpha.mkv` -> `clip.rvm-blur.alpha.mkv` (drops only the real extension)."""
    return path.parent / (path.name[: -len(path.suffix)] + tail if path.suffix else path.name + tail)


def bg_variant(a: argparse.Namespace) -> str:
    if a.mode != "composite":
        return a.mode
    spec = a.bg.lower()
    if spec.startswith("blur"):
        return "blur"
    if Path(a.bg).is_file():
        return "bg-" + Path(a.bg).stem[:20]
    return spec.lstrip("#")


# --------------------------------------------------------------------------- one run: output, progress, record, verification

class Job:
    """A single matting run: writes the result (+ an alpha matte beside it), tracks progress and mask area,
    then verifies the file and writes the contact sheet and the JSON record."""

    def __init__(self, skill: str, variant: str, a: argparse.Namespace, model: str):
        if a.input is None:
            die("no input video given")
        require_ffmpeg()
        self.skill, self.a, self.model = skill, a, model
        self.src = a.input.resolve()
        if not self.src.is_file():
            die(f"input not found: {self.src}")
        self.full = probe(self.src)
        self.duration = TRIAL_SECONDS if a.trial else a.duration
        self.info = window(self.full, a.start, self.duration)
        out = a.output or output_path(self.src, skill, variant, MODE_EXT[a.mode], a.trial)
        if out.exists():
            die(f"{out} exists: outputs are never overwritten; pick another -o")
        self.out = out.resolve()
        self.alpha_path = None if a.mode == "alpha" else sibling(self.out, ".alpha.mkv")
        kind = {"composite": "rgb", "transparent": "rgba", "alpha": "gray"}[a.mode]
        self.main = FrameWriter(self.out, kind, self.info, self.src, a.start, self.duration)
        self.alpha = FrameWriter(self.alpha_path, "gray", self.info) if self.alpha_path else None
        self.bg = Background(a.bg, self.info.width, self.info.height) if a.mode == "composite" else None
        self.n, self.t0, self.areas = 0, time.time(), []
        log(f"{skill} [{model}] {self.src.name}: {self.info.width}x{self.info.height} @ {self.info.fps_float:.2f} fps, "
            f"{self.info.duration:.2f}s from {a.start:.2f}s (~{self.info.frames} frames) -> {self.out}")

    def reader(self) -> FrameReader:
        return FrameReader(self.src, start=self.a.start, duration=self.duration)

    def write(self, src_rgb: np.ndarray, alpha: np.ndarray, fg_rgb: np.ndarray | None = None) -> None:
        fg = src_rgb if fg_rgb is None else fg_rgb
        a8 = alpha if alpha.dtype == np.uint8 else (np.clip(alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
        if self.a.mode == "composite":
            self.main.write(composite(fg, a8, self.bg.frame(src_rgb)))
        elif self.a.mode == "transparent":
            self.main.write(np.dstack([fg, a8]))
        else:
            self.main.write(a8)
        if self.alpha is not None:
            self.alpha.write(a8)
        self.areas.append(float((a8 > 127).mean()))
        self.n += 1
        if self.n % 60 == 0:
            el = time.time() - self.t0
            fps = self.n / max(el, 1e-6)
            left = max(self.info.frames - self.n, 0) / max(fps, 1e-6)
            log(f"{self.n}/{self.info.frames} frames, {fps:.1f} fps, ~{left:.0f}s left")

    def finish(self, extra: dict | None = None) -> None:
        self.main.close()
        if self.alpha is not None:
            self.alpha.close()
        seconds = time.time() - self.t0
        fps = self.n / max(seconds, 1e-6)
        problems = verify(self.out, self.info, self.a.mode)
        sheet = contact_sheet(self.src, self.a.start, self.out, self.alpha_path or self.out, self.info.duration)
        empty = [i for i, x in enumerate(self.areas) if x == 0.0]
        if empty:
            problems.append(f"{len(empty)} frame(s) with an empty matte (first: frame {empty[0]}): "
                            "the subject was lost or never found there")
        rec = {
            "skill": self.skill, "model": self.model, "script": Path(sys.argv[0]).name,
            "args": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(self.a).items()},
            "platform": f"{platform.system()} {platform.release()}", "device": device_report(),
            "source": {"path": str(self.src), **asdict(self.full)},
            "window": {"start": self.a.start, "duration": self.info.duration},
            "output": str(self.out), "alpha": str(self.alpha_path) if self.alpha_path else None,
            "contact_sheet": str(sheet) if sheet else None,
            "frames": self.n, "seconds": round(seconds, 1), "fps_measured": round(fps, 2),
            "mask_area": {"min": round(min(self.areas), 4) if self.areas else None,
                          "mean": round(sum(self.areas) / len(self.areas), 4) if self.areas else None,
                          "empty_frames": len(empty)},
            "verify": {"ok": not problems, "problems": problems},
            **(extra or {}),
        }
        if self.a.trial:
            rest = max(self.full.duration - self.a.start, 0) * self.full.fps_float
            rec["estimate_full_seconds"] = round(rest / max(fps, 1e-6))
        rec_path = Path(str(self.out) + ".json")
        rec_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"done: {self.n} frames in {seconds:.1f}s ({fps:.1f} fps)")
        if self.a.trial:
            log(f"estimate for the full input from {self.a.start:.1f}s: ~{rec['estimate_full_seconds'] // 60} min "
                f"{rec['estimate_full_seconds'] % 60} s")
            log(f"full run: uv run --script \"{Path(sys.argv[0]).resolve()}\" --from \"{rec_path}\" --no-trial")
        log(f"contact sheet: {sheet}")
        log(f"record: {rec_path}")
        if problems:
            for p in problems:
                log(f"VERIFY: {p}")
            sys.exit(EXIT_VERIFY_FAILED)
        log("verify: OK")


def verify(out: Path, expected: VideoInfo, mode: str) -> list[str]:
    """The written file against the window it came from: video present, same size, duration within a frame,
    audio kept when the source has it (composite/transparent)."""
    if not out.is_file() or out.stat().st_size == 0:
        return [f"{out} missing or empty"]
    got = probe(out)
    problems = []
    if (got.width, got.height) != (expected.width, expected.height):
        problems.append(f"size {got.width}x{got.height} != source {expected.width}x{expected.height}")
    tolerance = max(1.5 / expected.fps_float, 0.05)
    if abs(got.duration - expected.duration) > tolerance:
        problems.append(f"duration {got.duration:.3f}s != expected {expected.duration:.3f}s (±{tolerance:.3f})")
    if mode != "alpha" and expected.has_audio and not got.has_audio:
        problems.append("source has audio but the output has none")
    return problems


def contact_sheet(src: Path, start: float, result: Path, alpha: Path, duration: float) -> Path | None:
    """Rows at 10/50/90 % of the run: source | result | alpha. The agent looks at this before calling it done."""
    sheet = Path(str(result) + ".contact.png")
    inputs, filters = [], []
    for row, frac in enumerate(CONTACT_POINTS):
        t = duration * frac
        for col, (path, offset) in enumerate(((src, start), (result, 0.0), (alpha, 0.0))):
            inputs += ["-ss", f"{offset + t:.3f}", "-i", str(path)]
            idx = row * 3 + col
            filters.append(f"[{idx}:v]format=rgb24,scale=-2:{CONTACT_ROW_HEIGHT},setsar=1[c{idx}]")
        filters.append(f"[c{row*3}][c{row*3+1}][c{row*3+2}]hstack=3[r{row}]")
    filters.append("[r0][r1][r2]vstack=3[out]")
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *inputs,
           "-filter_complex", ";".join(filters), "-map", "[out]", "-frames:v", "1", str(sheet)]
    ok = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if ok.returncode != 0:
        log(f"contact sheet failed: {ok.stderr.strip()[:300]}")
        return None
    return sheet


def doctor_common() -> list[tuple[str, str]]:
    rows = [("python", sys.version.split()[0]), ("platform", f"{platform.system()} {platform.release()}")]
    for tool in ("ffmpeg", "ffprobe", "uv"):
        rows.append((tool, shutil.which(tool) or "NOT FOUND"))
    rows.append(("device", device_report()))
    return rows


def print_doctor(rows: list[tuple[str, str]]) -> None:
    width = max(len(k) for k, _ in rows)
    for k, v in rows:
        print(f"{k.ljust(width)}  {v}")


def hf_cached(repo_id: str) -> bool:
    home = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
    return (home / "hub" / f"models--{repo_id.replace('/', '--')}").is_dir()
