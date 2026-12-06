# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "faster-whisper>=1.2.1",
#     "numpy",
#     # CUDA 12 runtime libraries for CTranslate2 (GPU). macOS has no CUDA: Whisper runs on the CPU there.
#     "nvidia-cublas-cu12>=12,<13; sys_platform != 'darwin'",
#     "nvidia-cudnn-cu12>=9,<10; sys_platform != 'darwin'",
# ]
# ///
# No lockfile on purpose: some cuBLAS releases ship Linux wheels only, so a cross-platform lock picks a
# version Windows cannot install. Unlocked, `uv run --script` resolves for the machine it runs on.
"""Local word-level transcription with faster-whisper. Replaces ElevenLabs Scribe: audio never leaves the machine.

Run it with uv. The dependencies above are installed into uv's cache on first run; there is no venv to manage:

    uv run --script scripts/transcribe_words.py <media> -o <out> [--format scribe|herk|srt] [--language ru]
                                                [--model large-v3-turbo] [--device cuda|cpu]
    uv run --script scripts/transcribe_words.py --doctor            # check GPU / CUDA / ffmpeg / cached models
    uv run --script scripts/transcribe_words.py --list-models       # models you can choose, and which are cached
    uv run --script scripts/transcribe_words.py --download <model>  # fetch a model into the Hugging Face cache

Formats:
    scribe  ElevenLabs Scribe-compatible JSON: {"language_code", "text", "words": [{"text","start","end",
            "type": "word"|"spacing", "speaker_id"}]}  (video-use reads this)
    herk    {"text", "audio_duration_secs", "words": [{"text","start","end"}]}
    srt     one cue per segment

Defaults come from the environment: WHISPER_MODEL (large-v3-turbo), WHISPER_DEVICE (cuda, falls back to cpu),
WHISPER_LANGUAGE (auto-detect). Models are cached by Hugging Face Hub (~/.cache/huggingface/hub, or HF_HOME).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")  # Windows without developer mode

# large-v3-turbo: fast default. large-v3: full model, slower, a little more accurate on hard speech.
DEFAULT_MODEL = os.environ.get("WHISPER_MODEL") or "large-v3-turbo"
DEFAULT_DEVICE = os.environ.get("WHISPER_DEVICE") or "cuda"

# Models offered at install time. Sizes are the download size of the CTranslate2 weights.
# "multi" = all Whisper languages (Russian included); "en" = English only.
MODEL_CHOICES = [
    ("large-v3-turbo", "multi", "1.6 GB", "Default. Near large-v3 accuracy, several times faster. Best pick for a GPU."),
    ("large-v3", "multi", "2.9 GB", "Most accurate, about 2x slower than turbo. Hard audio, accents, noise."),
    ("medium", "multi", "1.5 GB", "Middle ground for a weak GPU or a fast CPU. Noticeably worse than large."),
    ("small", "multi", "0.5 GB", "CPU-only machines and drafts. Misses words and fillers."),
    ("base", "multi", "0.15 GB", "Smoke tests only."),
    ("tiny", "multi", "0.08 GB", "Smoke tests only."),
    ("distil-large-v3.5", "en", "1.5 GB", "English only. Fast and accurate for English speech."),
    ("medium.en", "en", "1.5 GB", "English only."),
]

# Whisper tends to "clean up" disfluencies. A prompt written with fillers nudges it to keep them verbatim,
# which is what the editing skills use to find stumbles and false starts.
FILLER_PROMPT = {
    "ru": "Эээ, ну, как бы, это самое... Ммм, короче, вот. Я, я хотел сказать...",
    "uk": "Еее, ну, як би, це саме... Ммм, коротше, от. Я, я хотів сказати...",
    "en": "Umm, uh, like, you know... Hmm, so, I mean, I- I wanted to say...",
}


def add_cuda_libs() -> None:
    """Make the pip-installed cuBLAS / cuDNN libraries visible to CTranslate2."""
    import importlib.util

    for pkg in ("nvidia.cublas", "nvidia.cudnn"):
        spec = importlib.util.find_spec(pkg)
        if not spec or not spec.submodule_search_locations:
            continue
        for root in spec.submodule_search_locations:
            if os.name == "nt":
                bin_dir = Path(root) / "bin"
                if bin_dir.is_dir():
                    os.add_dll_directory(str(bin_dir))
                    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            else:
                # Linux: LD_LIBRARY_PATH is read only at process start, so preload the libraries instead.
                import ctypes

                lib_dir = Path(root) / "lib"
                for lib in sorted(lib_dir.glob("lib*.so*")) if lib_dir.is_dir() else []:
                    try:
                        ctypes.CDLL(str(lib), mode=ctypes.RTLD_GLOBAL)
                    except OSError:
                        pass


def extract_audio(media: Path, tmpdir: str, audio_track: int) -> Path:
    wav = Path(tmpdir) / "audio.wav"
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(media),
           "-map", f"0:a:{audio_track}", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        sys.exit(f"ffmpeg failed to extract audio track {audio_track}: {proc.stderr.strip()[:500]}")
    return wav


def read_wav(path: Path):
    """16 kHz mono PCM16 WAV -> float32 array. Avoids faster-whisper's PyAV decoder, whose
    `metadata_errors` argument newer PyAV releases no longer accept."""
    import wave

    import numpy as np

    with wave.open(str(path), "rb") as w:
        pcm = w.readframes(w.getnframes())
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


def span_rms(audio, start: float, end: float, sr: int = 16000) -> float:
    """RMS level (dBFS) of the audio under [start, end]."""
    import numpy as np

    chunk = audio[max(0, int(start * sr)):max(int(start * sr) + 1, int(end * sr))]
    if chunk.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
    return 20 * np.log10(rms) if rms > 0 else -120.0


def silence_floor(audio, sr: int = 16000) -> float:
    """Level below which a word's span counts as silence: 35 dB under the loud (95th pct) speech
    windows, never below -60 dBFS. Relative, so quiet recordings are not wiped out."""
    import numpy as np

    win = sr // 10
    n = audio.size // win
    if n == 0:
        return -60.0
    frames = audio[: n * win].astype(np.float64).reshape(n, win)
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    db = 20 * np.log10(np.maximum(rms, 1e-6))
    return max(-60.0, float(np.percentile(db, 95)) - 35.0)


def media_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def load_model(name: str, device: str):
    from faster_whisper import WhisperModel

    if device == "cuda":
        add_cuda_libs()
        try:
            return WhisperModel(name, device="cuda", compute_type="int8_float16"), "cuda"
        except Exception as exc:  # no GPU / driver / library problem: still produce a transcript
            print(f"[whisper] CUDA unavailable ({exc}); falling back to CPU", file=sys.stderr)
    return WhisperModel(name, device="cpu", compute_type="int8"), "cpu"


def transcribe(media: Path, model_name: str, device: str, language: str | None, audio_track: int,
               verbatim: bool) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        wav = extract_audio(media, tmp, audio_track)
        model, used = load_model(model_name, device)
        audio = read_wav(wav)
        if verbatim and not language:
            # pick the filler prompt for the spoken language (detected from the first 30 s)
            language, _prob, _all = model.detect_language(audio)
        prompt = FILLER_PROMPT.get(language or "", None) if verbatim else None
        segments, info = model.transcribe(
            audio,
            language=language,
            word_timestamps=True,
            vad_filter=False,          # keep pauses measurable; the editors decide what is dead air
            condition_on_previous_text=False,
            initial_prompt=prompt,
            beam_size=5,
        )
        segs = []
        dropped = []
        floor = silence_floor(audio)
        for s in segments:
            words = [{"text": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3),
                      "probability": round(w.probability, 3)} for w in (s.words or []) if w.word.strip()]
            silent = sum(span_rms(audio, w["start"], w["end"]) < floor for w in words)
            if words and silent * 2 > len(words):
                # Whisper "hears" stock phrases in silence ("Продолжение следует...", "Thanks for
                # watching"). Drop a segment only when most of its words have no sound under them:
                # a single real word whose timing slid into a pause stays.
                dropped.extend(w["text"] for w in words)
                continue
            if words:
                segs.append({"start": words[0]["start"], "end": words[-1]["end"],
                             "text": " ".join(x["text"] for x in words), "words": words})
        if dropped:
            print(f"[whisper] dropped {len(dropped)} word(s) over silence: {' '.join(dropped)[:200]}", file=sys.stderr)
        print(f"[whisper] {media.name}: {len(segs)} segments, language {info.language} "
              f"({info.language_probability:.2f}), model {model_name} on {used}", file=sys.stderr)
        return {"language": info.language, "segments": segs, "duration": media_duration(media)}


def to_scribe(r: dict) -> dict:
    words = []
    prev_end = None
    for seg in r["segments"]:
        for w in seg["words"]:
            if prev_end is not None:
                words.append({"text": " ", "start": prev_end, "end": w["start"], "type": "spacing",
                              "speaker_id": "speaker_0"})
            words.append({"text": w["text"], "start": w["start"], "end": w["end"], "type": "word",
                          "speaker_id": "speaker_0", "logprob": w["probability"]})
            prev_end = w["end"]
    return {"language_code": r["language"], "language_probability": 1.0,
            "text": " ".join(s["text"] for s in r["segments"]).strip(), "words": words,
            "transcription_engine": "faster-whisper (local)"}


def to_herk(r: dict) -> dict:
    words = [{"text": w["text"], "start": w["start"], "end": w["end"]} for s in r["segments"] for w in s["words"]]
    return {"text": " ".join(s["text"] for s in r["segments"]).strip(),
            "audio_duration_secs": round(r["duration"], 3), "language_code": r["language"], "words": words}


def to_srt(r: dict) -> str:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    blocks = [f"{i}\n{ts(s['start'])} --> {ts(s['end'])}\n{s['text']}\n"
              for i, s in enumerate((s for s in r["segments"] if s["text"]), 1)]
    return "\n".join(blocks)


# ---------------------------------------------------------------- install-time helpers


def is_cached(model: str) -> bool:
    from faster_whisper.utils import download_model

    try:
        download_model(model, local_files_only=True)
        return True
    except Exception:
        return False


def gpu_info() -> list[str]:
    """`name, total MiB` per NVIDIA GPU, from nvidia-smi (empty without an NVIDIA driver)."""
    if not shutil.which("nvidia-smi"):
        return []
    out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [ln.strip() for ln in out.stdout.splitlines() if ln.strip()] if out.returncode == 0 else []


def list_models() -> None:
    print(f"{'model':<20} {'lang':<6} {'download':<9} {'cached':<7} note")
    for name, lang, size, note in MODEL_CHOICES:
        print(f"{name:<20} {lang:<6} {size:<9} {'yes' if is_cached(name) else 'no':<7} {note}")
    print("\nAny other faster-whisper name or a Hugging Face repo id of a CTranslate2 Whisper model also works.")


def download(model: str) -> None:
    from faster_whisper.utils import download_model

    print(f"downloading {model} (Hugging Face cache)...", file=sys.stderr)
    path = download_model(model)
    print(path)


def doctor(model: str, device: str) -> int:
    """Report what transcription will run on. Exit code 0 = ready (GPU or CPU), 1 = something is missing."""
    import ctranslate2
    import faster_whisper
    import numpy as np

    ok = True
    print(f"python          {sys.version.split()[0]} ({sys.executable})")
    print(f"faster-whisper  {faster_whisper.__version__}, ctranslate2 {ctranslate2.__version__}")
    for tool in ("ffmpeg", "ffprobe"):
        found = shutil.which(tool)
        ok &= bool(found)
        print(f"{tool:<15} {found or 'MISSING: install it and put it on PATH'}")
    gpus = gpu_info()
    print(f"nvidia gpu      {'; '.join(gpus) if gpus else 'none found (no nvidia-smi): Whisper will run on the CPU'}")
    try:
        n_cuda = ctranslate2.get_cuda_device_count()
    except Exception:
        n_cuda = 0
    print(f"cuda devices    {n_cuda} visible to CTranslate2")
    cached = [name for name, *_ in MODEL_CHOICES if is_cached(name)]
    print(f"cached models   {', '.join(cached) or 'none'}")
    print(f"default model   {model} ({'cached' if is_cached(model) else 'NOT cached: run --download ' + model})")
    if is_cached(model):
        # A second of silence through the real model proves the GPU libraries load.
        try:
            m, used = load_model(model, device if n_cuda else "cpu")
            list(m.transcribe(np.zeros(16000, dtype=np.float32), language="en")[0])
            print(f"warm-up         ok on {used}")
        except Exception as exc:
            ok = False
            print(f"warm-up         FAILED: {exc}")
    return 0 if ok else 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media", type=Path, nargs="?")
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--format", choices=("scribe", "herk", "srt"), default="scribe")
    ap.add_argument("--language", default=os.environ.get("WHISPER_LANGUAGE") or None,
                    help="ISO code (ru, uk, en...); auto-detect when omitted")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--device", choices=("cuda", "cpu"), default=DEFAULT_DEVICE)
    ap.add_argument("--audio-track", type=int, default=0)
    ap.add_argument("--no-verbatim", action="store_true", help="do not prompt Whisper to keep filler words")
    ap.add_argument("--doctor", action="store_true", help="check GPU, CUDA libraries, ffmpeg and cached models")
    ap.add_argument("--list-models", action="store_true", help="models to choose from, and which are cached")
    ap.add_argument("--download", metavar="MODEL", help="download a model into the Hugging Face cache")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):  # Cyrillic in logs on a cp1251 console
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if a.doctor:
        sys.exit(doctor(a.model, a.device))
    if a.list_models:
        return list_models()
    if a.download:
        return download(a.download)

    if not a.media or not a.output:
        ap.error("media and -o/--output are required for transcription")
    if not a.media.is_file():
        sys.exit(f"not a file: {a.media}")
    r = transcribe(a.media, a.model, a.device, a.language, a.audio_track, not a.no_verbatim)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    if a.format == "srt":
        a.output.write_text(to_srt(r), encoding="utf-8")
    else:
        data = to_scribe(r) if a.format == "scribe" else to_herk(r)
        a.output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(str(a.output))


if __name__ == "__main__":
    main()
