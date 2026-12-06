# Install and repair

> Read when `montage.py doctor` reports a NO line, or on a machine that has never run this skill.

Everything runs through `uv`. The skill folder is the uv project for every script except
`transcribe.py`, which declares its own dependencies inline (faster-whisper and the CUDA wheels)
and runs with `uv run --script`, so the two environments never fight over versions.

## Every OS

| Need | Check | Install |
|---|---|---|
| uv | `uv --version` | https://docs.astral.sh/uv/ (Windows: `winget install astral-sh.uv`) |
| ffmpeg + ffprobe with libass | `ffmpeg -filters` lists `subtitles` | Windows: `winget install Gyan.FFmpeg` (full build); macOS: `brew install ffmpeg`; Linux: the distro package |
| Whisper model | `uv run --script scripts/transcribe.py --list-models` | `uv run --script scripts/transcribe.py --download large-v3-turbo` |
| Node.js >= 22 (HyperFrames only) | `node --version` | https://nodejs.org; Chrome is downloaded by HyperFrames on its first render |

The first `uv run --project <skill>` creates `<skill>/.venv`; the first `transcribe.py` run fills
uv's cache. Neither needs a separate step.

## Whisper

- The backend is faster-whisper (CTranslate2). Models come from `scripts/whisper-models.json`;
  `--download NAME` puts them in the Hugging Face cache (`HF_HOME` moves it).
- A whisper.cpp model (`ggml-*.bin`, first bytes `lmgg`) is a different format with the same
  names. `transcribe.py` refuses it with a message; do not rename or convert files by hand.
- GPU: NVIDIA + CUDA 12 runtime from pip wheels (declared in `transcribe.py`); no system CUDA
  install is needed. Without a GPU it falls back to the CPU and says so.
- macOS on Apple Silicon: CTranslate2 4.9 ships an experimental MPS (Apple GPU) backend, and the
  default `WHISPER_DEVICE=auto` picks it (cuda, then mps, then cpu). On an M4 Max, 67 s of speech
  with `large-v3-turbo`: 18.5 s on MPS against 34 s on the CPU, with the same words and times
  within 0.02 s (`large-v3`: 59 s against 165 s). If the warm-up in `doctor` fails on MPS, set
  `WHISPER_DEVICE=cpu`. Intel Macs run on the CPU; `small` is the draft option there.
- Settings in `<skill>/.env` (copy `.env.example`): `WHISPER_MODEL`, `WHISPER_LANGUAGE`,
  `WHISPER_DEVICE`. The environment wins over the file.
- `doctor` loads the model and runs one second of silence through it: a pass means the GPU
  libraries actually load, not only that files exist.

## Sound generation (optional)

`ELEVENLABS_API_KEY` in the environment or `<skill>/.env`. `sound.py providers` shows which
providers have a key. Generation never runs without `--confirm-cost`.

## Measured on the test machine (Windows 11, RTX 3060 laptop, 70 s source)

| Step | Time |
|---|---|
| transcription, large-v3-turbo on CUDA | 12 s including model load |
| render, 2 ranges + ASS title + captions + loudnorm | ~10 s |
| QC with seam transcription | ~10 s |
| HyperFrames slot, 3 s | ~29 s |
