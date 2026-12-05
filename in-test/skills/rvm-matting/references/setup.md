# Setup: uv and ffmpeg

> Read when `uv` or `ffmpeg`/`ffprobe` is not found, or `--doctor` reports either missing.

The scripts need two programs on PATH. Everything else (Python, PyTorch, the model) is installed by
`uv run --script` on first use.

| Program | Windows | macOS | Linux |
|---|---|---|---|
| uv | `winget install --id=astral-sh.uv -e` or `powershell -c "irm https://astral.sh/uv/install.ps1 \| iex"` | `brew install uv` or `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| ffmpeg + ffprobe | `winget install --id=Gyan.FFmpeg -e` | `brew install ffmpeg` | `sudo apt install ffmpeg` (or the distro's package) |

Installing a program changes the user's system: show the command and let the user run it or approve it.

Where things land after the first run: PyTorch in the uv cache (`uv cache dir`), models in
`~/.cache/torch/hub` and `~/.cache/huggingface`. Deleting those folders only means the next run downloads again.
