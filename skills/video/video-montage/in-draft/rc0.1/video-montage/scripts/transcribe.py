# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "faster-whisper>=1.2.1",
#     "numpy",
#     "nvidia-cublas-cu12>=12,<13; sys_platform != 'darwin'",
#     "nvidia-cudnn-cu12>=9,<10; sys_platform != 'darwin'",
# ]
# ///
# Transcription core adapted from video-use scripts/transcribe_words.py (MIT, Copyright (c) 2026
# Browser Use; see LICENSE-video-use.txt). No lockfile on purpose: some cuBLAS releases ship Linux
# wheels only, so a cross-platform lock picks a version Windows cannot install.
"""Local word-level transcription with faster-whisper, cached per source.

    uv run --script <skill>/scripts/transcribe.py <edit_dir>                 # every source, cached
    uv run --script <skill>/scripts/transcribe.py <edit_dir> --source NAME   # one source
    uv run --script <skill>/scripts/transcribe.py --windows <media> 3.1:8.6,12:17.5 -o out.json
    uv run --script <skill>/scripts/transcribe.py --doctor [--model NAME]
    uv run --script <skill>/scripts/transcribe.py --list-models
    uv run --script <skill>/scripts/transcribe.py --download NAME

Model names come from whisper-models.json (faster-whisper / CTranslate2 only). Settings: WHISPER_MODEL,
WHISPER_LANGUAGE, WHISPER_DEVICE (auto: cuda, then mps on Apple Silicon, then cpu; or name one, which
falls back to cpu) in the environment or <skill>/.env.
A transcript is reused while the source fingerprint, backend and model are unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
SCRIPTS = Path(__file__).resolve().parent
SKILL = SCRIPTS.parent
BACKEND = "faster-whisper"
GGML_MAGIC = b"lmgg"  # first bytes of a whisper.cpp model file


def _dotenv() -> dict[str, str]:
    p = SKILL / ".env"
    out = {}
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.lstrip().startswith("#"):
                k, v = ln.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def setting(name: str, default: str = "") -> str:
    return os.environ.get(name) or _dotenv().get(name) or default


REGISTRY = json.loads((SCRIPTS / "whisper-models.json").read_text(encoding="utf-8"))
FILLER_PROMPT = {k: v for k, v in json.loads((SCRIPTS / "filler-prompts.json").read_text(encoding="utf-8")).items()
                 if not k.startswith("_")}


def fingerprint(path: Path, chunk: int = 8 << 20) -> str:
    """Same function as common.fingerprint (this script runs in its own environment)."""
    size = path.stat().st_size
    h = hashlib.sha256(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(chunk))
        if size > chunk:
            f.seek(max(chunk, size - chunk))
            h.update(f.read(chunk))
    return h.hexdigest()


# ---------------------------------------------------------------- model registry


def resolve_model(name: str) -> tuple[str, str]:
    """(registry name, repo id or local dir). Refuses a ggml file and anything not CTranslate2."""
    if name in REGISTRY["models"]:
        return name, REGISTRY["models"][name]["repo"]
    p = Path(name)
    if p.is_file():
        with open(p, "rb") as f:
            if f.read(4) == GGML_MAGIC:
                sys.exit(f"{p}: this is a whisper.cpp ggml file, not CTranslate2. Use a faster-whisper model from "
                         "whisper-models.json (`--download NAME`).")
    if p.exists():
        check_ct2_dir(p if p.is_dir() else p.parent, origin=str(p))
        return p.name, str(p if p.is_dir() else p.parent)
    sys.exit(f"model '{name}' is not in whisper-models.json ({', '.join(REGISTRY['models'])}) and is not a local "
             "CTranslate2 folder. A whisper.cpp ggml .bin is a different format and does not load here.")


def check_ct2_dir(d: Path, origin: str = "") -> None:
    mb = d / "model.bin"
    if not mb.exists() or not (d / "config.json").exists():
        sys.exit(f"{origin or d}: not a CTranslate2 Whisper model (needs model.bin + config.json in one folder)")
    with open(mb, "rb") as f:
        if f.read(4) == GGML_MAGIC:
            sys.exit(f"{mb}: this is a whisper.cpp ggml file, not CTranslate2. Use a faster-whisper model from "
                     "whisper-models.json (`--download NAME`).")


def cached_dir(repo: str) -> Path | None:
    from faster_whisper.utils import download_model

    try:
        return Path(download_model(repo, local_files_only=True))
    except Exception:  # noqa: BLE001
        return None


def add_cuda_libs() -> None:
    """Make the pip-installed cuBLAS / cuDNN libraries visible to CTranslate2."""
    import importlib.util

    for pkg in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            spec = importlib.util.find_spec(pkg)
        except ModuleNotFoundError:  # no nvidia wheels (macOS): the parent package is absent
            continue
        if not spec or not spec.submodule_search_locations:
            continue
        for root in spec.submodule_search_locations:
            if os.name == "nt":
                bin_dir = Path(root) / "bin"
                if bin_dir.is_dir():
                    os.add_dll_directory(str(bin_dir))
                    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            else:
                import ctypes

                lib_dir = Path(root) / "lib"
                for lib in sorted(lib_dir.glob("lib*.so*")) if lib_dir.is_dir() else []:
                    try:
                        ctypes.CDLL(str(lib), mode=ctypes.RTLD_GLOBAL)
                    except OSError:
                        pass


# Compute type per device. MPS (Apple GPU; experimental in CTranslate2 4.9) measured on an M4 Max, 67 s Russian
# speech, large-v3-turbo: cpu int8 34 s, mps float16 20 s, mps int8_float16 18.5 s, same words,
# times within 0.02 s. large-v3 on the same clip: mps 59 s, cpu 165 s (wall time, with model load).
COMPUTE_TYPE = {"cuda": "int8_float16", "mps": "int8_float16", "cpu": "int8"}


def device_counts() -> dict[str, int]:
    """GPUs CTranslate2 can see. get_mps_device_count exists only in CTranslate2 builds with MPS."""
    import ctranslate2

    counts = {}
    for dev in ("cuda", "mps"):
        fn = getattr(ctranslate2, f"get_{dev}_device_count", None)
        try:
            counts[dev] = int(fn()) if fn else 0
        except Exception:  # noqa: BLE001
            counts[dev] = 0
    return counts


def device_order(device: str) -> list[str]:
    """Devices to try in order. `auto` takes the first GPU present; a named device falls back to cpu."""
    if device == "auto":
        counts = device_counts()
        return [d for d in ("cuda", "mps") if counts[d]] + ["cpu"]
    return [device] if device == "cpu" else [device, "cpu"]


def load_model(name: str, device: str):
    from faster_whisper import WhisperModel

    _reg, repo = resolve_model(name)
    d = cached_dir(repo) if not Path(repo).exists() else Path(repo)
    if d is None:
        sys.exit(f"model {name} ({repo}) is not downloaded: run `transcribe.py --download {name}`")
    check_ct2_dir(d)
    for dev in device_order(device):
        if dev == "cpu":
            break
        try:
            if dev == "cuda":
                add_cuda_libs()
            return WhisperModel(str(d), device=dev, compute_type=COMPUTE_TYPE[dev]), dev, d
        except Exception as exc:  # noqa: BLE001
            print(f"[whisper] {dev.upper()} unavailable ({exc}); trying the next device", file=sys.stderr)
    return WhisperModel(str(d), device="cpu", compute_type=COMPUTE_TYPE["cpu"]), "cpu", d


# ---------------------------------------------------------------- audio


def extract_audio(media: Path, out: Path, start: float | None = None, length: float | None = None) -> Path:
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(media)]
    if length is not None:
        cmd += ["-t", f"{length:.3f}"]
    cmd += ["-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        sys.exit(f"ffmpeg could not extract audio from {media}: {p.stderr.strip()[:400]}")
    return out


def read_wav(path: Path):
    import wave

    import numpy as np

    with wave.open(str(path), "rb") as w:
        pcm = w.readframes(w.getnframes())
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


def span_rms(audio, start: float, end: float, sr: int = 16000) -> float:
    import numpy as np

    chunk = audio[max(0, int(start * sr)):max(int(start * sr) + 1, int(end * sr))]
    if chunk.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
    return 20 * np.log10(rms) if rms > 0 else -120.0


def silence_floor(audio, sr: int = 16000) -> float:
    """35 dB under the loud speech windows, never below -60 dBFS."""
    import numpy as np

    win = sr // 10
    n = audio.size // win
    if n == 0:
        return -60.0
    frames = audio[: n * win].astype(np.float64).reshape(n, win)
    db = 20 * np.log10(np.maximum(np.sqrt(np.mean(frames ** 2, axis=1)), 1e-6))
    return max(-60.0, float(np.percentile(db, 95)) - 35.0)


def words_of(model, audio, language: str | None, verbatim: bool = True) -> tuple[list[dict], str]:
    if verbatim and not language:
        language, _p, _all = model.detect_language(audio)
    prompt = FILLER_PROMPT.get(language or "") if verbatim else None
    segments, info = model.transcribe(audio, language=language, word_timestamps=True, vad_filter=False,
                                      condition_on_previous_text=False, initial_prompt=prompt, beam_size=5)
    floor = silence_floor(audio)
    out, dropped = [], []
    for s in segments:
        ws = [{"text": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3),
               "probability": round(w.probability, 3)} for w in (s.words or []) if w.word.strip()]
        silent = sum(span_rms(audio, w["start"], w["end"]) < floor for w in ws)
        if ws and silent * 2 > len(ws):  # stock phrases "heard" in silence
            dropped += [w["text"] for w in ws]
            continue
        out += ws
    if dropped:
        print(f"[whisper] dropped {len(dropped)} word(s) over silence: {' '.join(dropped)[:160]}", file=sys.stderr)
    return out, info.language


def scribe_words(words: list[dict]) -> list[dict]:
    out, prev = [], None
    for w in words:
        if prev is not None:
            out.append({"text": " ", "start": prev, "end": w["start"], "type": "spacing", "speaker_id": "speaker_0"})
        out.append({"text": w["text"], "start": w["start"], "end": w["end"], "type": "word",
                    "speaker_id": "speaker_0", "probability": w["probability"]})
        prev = w["end"]
    return out


# ---------------------------------------------------------------- commands


def transcribe_edit(edit: Path, only: str | None, model_name: str, device: str, language: str | None) -> int:
    edit = edit.resolve()
    if not (edit / "state.json").exists() and (edit / "edit" / "state.json").exists():
        edit = edit / "edit"
    state = json.loads((edit / "state.json").read_text(encoding="utf-8"))
    reg_name, repo = resolve_model(model_name)
    model = used = mdir = None
    done = 0
    for name, src in state["sources"].items():
        if only and name != only:
            continue
        media = Path(src["path"])
        out = edit / "transcripts" / f"{name}.json"
        fp = fingerprint(media)
        if out.exists():
            meta = json.loads(out.read_text(encoding="utf-8")).get("meta", {})
            if (meta.get("source_fingerprint"), meta.get("backend"), meta.get("model")) == (fp, BACKEND, reg_name):
                print(f"{name}: cached ({reg_name})")
                continue
        if model is None:
            model, used, mdir = load_model(model_name, device)
        with tempfile.TemporaryDirectory() as tmp:
            audio = read_wav(extract_audio(media, Path(tmp) / "a.wav"))
        words, lang = words_of(model, audio, language)
        data = {"meta": {"source": str(media), "source_fingerprint": fp, "backend": BACKEND, "model": reg_name,
                         "model_repo": repo, "model_revision": mdir.name, "device": used, "language": lang},
                "language_code": lang, "text": " ".join(w["text"] for w in words), "words": scribe_words(words)}
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{name}: {len(words)} words, language {lang}, {reg_name} on {used} -> {out}")
        done += 1
    subprocess.run([sys.executable, str(SCRIPTS / "pack_transcripts.py"), "--edit-dir", str(edit)], check=False)
    print(f"transcribed {done}, packed {edit / 'takes_packed.md'}")
    return 0


def transcribe_windows(media: Path, spec: str, out: Path, model_name: str, device: str, language: str | None) -> int:
    wins = []
    for part in spec.split(","):
        a, b = part.split(":")
        wins.append((float(a), float(b)))
    model, used, _d = load_model(model_name, device)
    res = []
    with tempfile.TemporaryDirectory() as tmp:
        for k, (a, b) in enumerate(wins):
            audio = read_wav(extract_audio(media, Path(tmp) / f"w{k}.wav", a, b - a))
            words, lang = words_of(model, audio, language)
            res.append({"start": a, "end": b, "language": lang,
                        "words": [{"text": w["text"], "start": round(a + w["start"], 3), "end": round(a + w["end"], 3)}
                                  for w in words]})
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(res)} window(s) on {used} -> {out}")
    return 0


def doctor(model_name: str, device: str) -> int:
    import ctranslate2
    import faster_whisper
    import numpy as np

    ok = True
    print(f"backend         {BACKEND} {faster_whisper.__version__}, ctranslate2 {ctranslate2.__version__}")
    for tool in ("ffmpeg", "ffprobe"):
        found = shutil.which(tool)
        ok &= bool(found)
        print(f"{tool:<15} {found or 'MISSING'}")
    counts = device_counts()
    print(f"cuda devices    {counts['cuda']}")
    print(f"mps devices     {counts['mps']}")
    print(f"device setting  {device} -> tries {', '.join(device_order(device))}")
    reg_name, repo = resolve_model(model_name)
    d = cached_dir(repo) if not Path(repo).exists() else Path(repo)
    if d is None:
        print(f"model           {reg_name} ({repo}) NOT downloaded: run --download {reg_name}")
        return 1
    check_ct2_dir(d)
    print(f"model           {reg_name} = {repo} @ {d.name} (CTranslate2, ok)")
    try:
        m, used, _ = load_model(model_name, device)
        list(m.transcribe(np.zeros(16000, dtype=np.float32), language="en")[0])
        print(f"warm-up         ok on {used} ({COMPUTE_TYPE[used]})")
    except Exception as exc:  # noqa: BLE001
        ok = False
        print(f"warm-up         FAILED: {exc}")
    return 0 if ok else 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("edit", type=Path, nargs="?", help="edit folder (or the videos folder holding edit/)")
    ap.add_argument("--source", help="only this source name")
    ap.add_argument("--windows", nargs=2, metavar=("MEDIA", "S:E,S:E"), help="transcribe windows of any media")
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--model", default=setting("WHISPER_MODEL", REGISTRY["default"]))
    ap.add_argument("--device", choices=("auto", "cuda", "mps", "cpu"), default=setting("WHISPER_DEVICE", "auto"))
    ap.add_argument("--language", default=setting("WHISPER_LANGUAGE") or None)
    ap.add_argument("--doctor", action="store_true")
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--download", metavar="NAME")
    a = ap.parse_args()
    if a.doctor:
        sys.exit(doctor(a.model, a.device))
    if a.list_models:
        for n, m in REGISTRY["models"].items():
            print(f"{n:<20} {m['languages']:<6} {m['size']:<8} {'cached' if cached_dir(m['repo']) else '-':<7} {m['note']}")
        return
    if a.download:
        from faster_whisper.utils import download_model

        _n, repo = resolve_model(a.download)
        print(download_model(repo))
        return
    if a.windows:
        if not a.output:
            ap.error("--windows needs -o")
        sys.exit(transcribe_windows(Path(a.windows[0]), a.windows[1], a.output, a.model, a.device, a.language))
    if not a.edit:
        ap.error("give the edit folder")
    sys.exit(transcribe_edit(a.edit, a.source, a.model, a.device, a.language))


if __name__ == "__main__":
    main()
