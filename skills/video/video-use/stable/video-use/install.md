---
name: video-use-install
description: Install video-use into the current agent (Claude Code, Codex, etc.) with uv, ffmpeg and a local Whisper model the user picks, so the user can start editing immediately. No cloud transcription and no API key by default.
---

# video-use install

Use this file only for first-time install or reconnect. For daily editing, read `SKILL.md`.

You (the agent) do every step yourself. Ask the user only for what you cannot decide alone:

- the Whisper model to download (step 7),
- confirmation before a system package install that needs admin rights or a password,
- an ElevenLabs API key, and only if they choose cloud transcription (step 9).

Run every command, check its output, and do not move to the next step until the current one passed.
Never report success from file-existence checks alone: step 8 runs the real thing.

## What gets installed where

| Part | Location | Installed by |
| --- | --- | --- |
| The skill (SKILL.md, `helpers/`, `scripts/`) | `~/.claude/skills/video-use` (default), linked to `skills/video-use` of an agent-toolkit clone | `git clone` + link |
| Helper environment (librosa, numpy, matplotlib, pillow, requests) | `~/.claude/skills/video-use/.venv` | `uv sync` |
| Whisper environment (faster-whisper, CTranslate2, CUDA libraries) | uv's cache (`uv cache dir`) | `uv run --script`, automatically on first run |
| Whisper models | Hugging Face cache: `~/.cache/huggingface/hub` (or `$HF_HOME/hub`) | `scripts/transcribe_words.py --download` |
| Settings (model, language, optional API key) | `~/.claude/skills/video-use/.env` (git-ignored) | you, in step 7 |
| ffmpeg, ffprobe, uv | system `PATH` | the OS package manager |

`~` means the user's home directory. In PowerShell write `$HOME\.claude\skills\video-use`: PowerShell does not expand `~`
inside arguments to native programs. Below, `SKILL_DIR` stands for the absolute path of the installed skill.

**Use uv for all Python work.** Do not call system `python`, `python3` or `pip`: on Windows `python3` is a Microsoft
Store stub, and system Python has none of the dependencies. uv also downloads a suitable Python by itself.

- `uv sync` builds the skill's own environment from `pyproject.toml`.
- `uv run --project SKILL_DIR SKILL_DIR/helpers/<name>.py` runs a helper in that environment, from any directory.
- `uv run --script SKILL_DIR/scripts/transcribe_words.py` runs the Whisper script. Its dependencies are declared inside
  the file (PEP 723); uv installs them into its cache on first run and reuses them afterwards.
- `uvx <tool>` runs a command-line tool from PyPI without installing it (for example `uvx yt-dlp`).

## Steps

### 1. Find the platform and the agent

- OS: Windows, macOS or Linux (`uname -s`, or `$env:OS` in PowerShell).
- Agent: Claude Code if `~/.claude/` exists, Codex if `$CODEX_HOME` is set or `~/.codex/` exists.
  If you cannot tell, ask the user once.
- Shell: on Windows, use PowerShell syntax for the commands below.

### 2. Install uv

Check first: `uv --version`. If it prints a version, go to step 3.

```powershell
# Windows
winget install --id astral-sh.uv -e
```

```bash
# macOS
brew install uv
# Linux (or macOS without Homebrew)
curl -LsSf https://astral.sh/uv/install.sh | sh
```

A new install updates `PATH` only for new shells. If `uv --version` still fails, open a new shell, or call uv by its full
path for the rest of the install (`%USERPROFILE%\.local\bin\uv.exe` or `~/.local/bin/uv`, or the winget package folder).

### 3. Install ffmpeg and ffprobe

Check first: `ffmpeg -version` and `ffprobe -version`. Any build from 4.x up works. If both print a version, go to step 4.

```powershell
# Windows (either one)
winget install --id Gyan.FFmpeg -e
choco install ffmpeg -y        # needs an elevated shell
```

```bash
# macOS
brew install ffmpeg
# Debian / Ubuntu
sudo apt-get update && sudo apt-get install -y ffmpeg
# Arch
sudo pacman -S ffmpeg
```

If the command needs `sudo` or an elevated shell, show the user the exact command and wait for them to run it.
Never type a password.

### 4. Put the skill into the skills directory

The skill is the folder `skills/video-use` of `https://github.com/nbpm128/agent-toolkit`. (Upstream
`https://github.com/browser-use/video-use` still transcribes with ElevenLabs; this file describes the version with
local Whisper.) Default target for Claude Code: `~/.claude/skills/video-use`. For Codex:
`${CODEX_HOME:-~/.codex}/skills/video-use`.

1. Clone the toolkit to a stable path (not a temp or Downloads folder). If it is already cloned, run
   `git -C <toolkit> pull --ff-only` instead.

    ```bash
    git clone https://github.com/nbpm128/agent-toolkit ~/agent-toolkit
    ```

2. Link the skill folder into the skills directory, so a `git pull` updates the skill in place:

    ```bash
    # macOS / Linux
    mkdir -p ~/.claude/skills
    ln -sfn ~/agent-toolkit/skills/video-use ~/.claude/skills/video-use
    ```

    ```powershell
    # Windows: a directory junction needs no admin rights and no Developer Mode (a symlink does)
    New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
    New-Item -ItemType Junction -Path "$HOME\.claude\skills\video-use" -Target "$HOME\agent-toolkit\skills\video-use"
    ```

    Copying the folder instead of linking also works; updates then mean copying it again.

`SKILL_DIR` below is the linked path (`~/.claude/skills/video-use`). Through the link, `.venv` and `.env` land in the
toolkit checkout's `skills/video-use/`, where the skill's own `.gitignore` keeps them out of git. Keep the folder
whole: `SKILL.md`, `helpers/` and `scripts/` must stay siblings.

Claude Code finds the skill at the next session start. A project-only install is also possible: link or copy the
folder to `<project>/.claude/skills/video-use`, and the skill loads only in sessions opened in that project.

### 5. Build the helper environment

```bash
cd SKILL_DIR
uv sync
```

uv downloads Python 3.10+ if the machine has none, creates `SKILL_DIR/.venv` and installs the dependencies.
Check that the helpers start:

```bash
uv run --project SKILL_DIR SKILL_DIR/helpers/timeline_view.py --help
```

### 6. Build the Whisper environment and check the hardware

```bash
uv run --script SKILL_DIR/scripts/transcribe_words.py --doctor
```

The first run installs faster-whisper and, on Windows and Linux, the NVIDIA cuBLAS/cuDNN libraries: about 1.5 GB,
a few minutes. No CUDA Toolkit is needed; an NVIDIA driver is enough. The report shows:

- `ffmpeg` / `ffprobe`: both must be found.
- `nvidia gpu`: GPU name and memory in MiB, or none.
- `cuda devices`: how many GPUs CTranslate2 can use. 0 means Whisper runs on the CPU.
- `cached models`: models already downloaded.

The exit code is 0 when everything needed is there. A missing model is reported, not treated as an error, until step 7.

### 7. Let the user choose the Whisper model

Show the user the model list, with your recommendation for their hardware from step 6:

```bash
uv run --script SKILL_DIR/scripts/transcribe_words.py --list-models
```

| Model | Languages | Download | When to pick it |
| --- | --- | --- | --- |
| `large-v3-turbo` | all | 1.6 GB | **Default.** Near `large-v3` accuracy, several times faster. Any NVIDIA GPU. |
| `large-v3` | all | 2.9 GB | Most accurate, about 2x slower than turbo. Hard audio, accents, noise. |
| `medium` | all | 1.5 GB | Weak GPU, or a fast CPU. Noticeably worse than the large models. |
| `small` | all | 0.5 GB | CPU-only machines, drafts. Misses words and fillers. |
| `distil-large-v3.5` | English only | 1.5 GB | Fast and accurate when all footage is in English. |

Recommend by what step 6 found:

- NVIDIA GPU (`cuda devices` ≥ 1): `large-v3-turbo`. Offer `large-v3` in addition for difficult audio.
  If a model later fails with an out-of-memory error, step down to `medium`.
- No NVIDIA GPU (including every Mac: CTranslate2 has no Apple GPU backend): `small` or `medium`.
  `large-v3-turbo` works on a CPU too, but expect several times real-time.
- All footage in English: `distil-large-v3.5` is also a good choice.

Ask the user which model(s) to download. More than one is fine; the first one becomes the default.
Tell them the download size before you start. Then download each one:

```bash
uv run --script SKILL_DIR/scripts/transcribe_words.py --download large-v3-turbo
```

Write the choice to `SKILL_DIR/.env` (create the file if needed, keep any other lines it has):

```
WHISPER_MODEL=large-v3-turbo
# Optional: fix the language instead of auto-detecting it per file (ru, uk, en, ...)
# WHISPER_LANGUAGE=ru
# Optional: force the CPU
# WHISPER_DEVICE=cpu
```

Environment variables with the same names override `.env`. `.env` is git-ignored; never commit it.
Any other faster-whisper model name, or the Hugging Face id of a CTranslate2 Whisper model, also works as `WHISPER_MODEL`.

### 8. Verify end-to-end

```bash
uv run --script SKILL_DIR/scripts/transcribe_words.py --doctor --model <chosen model>
```

The last line must read `warm-up ok on cuda` (or `ok on cpu` on a machine without an NVIDIA GPU). The warm-up loads the
model and runs it on one second of silence, which proves the model, the CUDA libraries and the device all work.

If the user has a short clip at hand, a real transcription is the final proof (it writes into the clip's folder, `edit/`):

```bash
uv run --project SKILL_DIR SKILL_DIR/helpers/transcribe.py <clip.mp4>
```

It prints `saved: <clip>.json` with a word count.

### 9. Optional extras (only when the user asks for them)

- **ElevenLabs Scribe instead of local Whisper** (cloud, paid; adds speaker diarization and audio-event tags): put
  `VIDEO_USE_ASR=scribe` and `ELEVENLABS_API_KEY=<key>` in `SKILL_DIR/.env`. Ask the user to paste the key themselves
  into the file, or to export it as an environment variable; do not echo it back.
- **Downloading sources from URLs:** `uvx yt-dlp <url>`. Nothing to install.
- **Manim animations:** `uv sync --extra animations` in `SKILL_DIR`. Manim also needs a LaTeX install for formulas.
- **HyperFrames / Remotion animations:** Node.js 22+ and npm. They are installed per animation slot on first use, never
  globally (see `SKILL.md`).

### 10. Hand off

Tell the user, in one short message:

- where the skill is installed, and which Whisper model is the default;
- that they should open their agent in (or point it at) the folder with their footage;
- that a good first message is *"edit these into a launch video"* or *"inventory these takes and propose a strategy"*;
- that all outputs land in `<videos_dir>/edit/` and the skill directory stays clean.

## Keeping it current

```bash
git -C ~/agent-toolkit pull --ff-only     # the toolkit clone from step 4
uv sync --project SKILL_DIR
```

If the skill was copied instead of linked, copy the updated folder over it again (keep `.env`).

The Whisper script needs no update command: when its dependency header changes, `uv run --script` rebuilds its
environment on the next run. To add or switch models later, repeat step 7.

## Disk space and removal

- Models: `~/.cache/huggingface/hub/models--*` (about 1.6 GB for turbo, 2.9 GB for large-v3). Delete a folder to remove
  a model, or manage them with `uvx --from huggingface_hub hf cache ls` and
  `uvx --from huggingface_hub hf cache rm model/<repo-id>`.
- Whisper environment: in uv's cache (`uv cache dir`); `uv cache clean` removes it, and the next run rebuilds it.
- The skill: remove the link `SKILL_DIR` (the toolkit clone stays), or the copied folder.

## Troubleshooting

- **`[whisper] CUDA unavailable ...; falling back to CPU`**: run `nvidia-smi`. If it fails, the NVIDIA driver is missing
  or broken; transcription still works on the CPU, only slower. No CUDA Toolkit install is needed.
- **Linux: GPU warm-up fails** although `nvidia-smi` works: the script preloads the pip CUDA libraries, but some
  distributions still need system CUDA 12 + cuDNN 9 libraries. Install them, or set `WHISPER_DEVICE=cpu`.
- **Out-of-memory on the GPU**: choose a smaller model (step 7), or `WHISPER_DEVICE=cpu`.
- **No internet after install**: set `HF_HUB_OFFLINE=1`; cached models load without network access.
- **`uv: command not found`** right after installing uv: open a new shell (step 2).
- **Garbled Cyrillic or `UnicodeEncodeError` on Windows**: the helpers switch the console to UTF-8 themselves
  (`helpers/_utf8_console.py`); make sure they run through `uv run`, not an old copy.
