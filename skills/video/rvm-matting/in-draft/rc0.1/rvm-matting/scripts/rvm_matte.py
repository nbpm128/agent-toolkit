# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["torch>=2.6", "torchvision", "numpy<2", "pillow"]
# [tool.uv.sources]
# torch = [{ index = "pytorch-cu128", marker = "sys_platform != 'darwin'" }]
# torchvision = [{ index = "pytorch-cu128", marker = "sys_platform != 'darwin'" }]
# [[tool.uv.index]]
# name = "pytorch-cu128"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
# ///
"""Robust Video Matting: remove or replace the background behind every person in a video (soft, hair-level edges).

Run with uv (first run installs PyTorch, ~2.5 GB on Windows/Linux with CUDA, and the RVM model, ~15 MB):
    uv run --script rvm_matte.py --doctor
    uv run --script rvm_matte.py IN.mp4 --trial --bg blur          # 8 s trial + estimate for the full input
    uv run --script rvm_matte.py --from <trial record>.json --no-trial
    uv run --script rvm_matte.py IN.mp4 --mode transparent         # ProRes 4444 .mov (or -o out.webm)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _media as m  # noqa: E402

SKILL = "rvm"
HUB_REPO = "PeterL1n/RobustVideoMatting"
VARIANTS = {"mobilenetv3": "~15 MB, fast (default)", "resnet50": "~100 MB, finer edges, ~3x slower"}
# RVM's own guidance: about 0.25 for HD, 0.125 for 4K; smaller frames need less shrinking.
DOWNSAMPLE = ((720, 0.5), (1280, 0.375), (1920, 0.25))
DOWNSAMPLE_LARGE = 0.125


def downsample_for(w: int, h: int) -> float:
    side = max(w, h)
    return next((r for limit, r in DOWNSAMPLE if side <= limit), DOWNSAMPLE_LARGE)


def doctor() -> None:
    import torch

    rows = m.doctor_common()
    hub = Path(torch.hub.get_dir())
    for v in VARIANTS:
        rows.append((f"rvm_{v}", "cached" if (hub / "checkpoints" / f"rvm_{v}.pth").is_file()
                     else f"downloads on first use ({VARIANTS[v].split(',')[0]})"))
    m.print_doctor(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    m.add_common_args(ap)
    ap.add_argument("--variant", choices=tuple(VARIANTS), default="mobilenetv3")
    ap.add_argument("--downsample", type=float, help="RVM downsample_ratio (default: chosen from the resolution)")
    ap.add_argument("--chunk", type=int, default=8, help="frames per forward pass (lower it if the GPU runs out of memory)")
    ap.add_argument("--no-decontaminate", action="store_true",
                    help="composite the original pixels instead of RVM's colour-cleaned foreground")
    ap.add_argument("--doctor", action="store_true", help="show what is installed and cached, then exit")
    a = m.parse(ap)
    if a.doctor:
        return doctor()

    import torch

    device = m.pick_device(a.device)
    m.set_accelerator(device)
    job = m.Job(SKILL, m.bg_variant(a), a, f"RVM {a.variant}")
    ds = a.downsample or downsample_for(job.info.width, job.info.height)
    model = torch.hub.load(HUB_REPO, a.variant, trust_repo=True, verbose=False).eval().to(device)
    m.log(f"device {device}, downsample {ds}, chunk {a.chunk}")
    rec, batch = [None] * 4, []

    def flush() -> None:
        nonlocal rec
        with torch.inference_mode():
            src = torch.from_numpy(np.stack(batch)).to(device).permute(0, 3, 1, 2).float().div_(255).unsqueeze(0)
            fgr, pha, *rec = model(src, *rec, downsample_ratio=ds)
            pha = pha[0, :, 0].clamp_(0, 1).cpu().numpy()
            fgr = fgr[0].clamp_(0, 1).mul_(255).permute(0, 2, 3, 1).byte().cpu().numpy()
        for i, frame in enumerate(batch):
            job.write(frame, pha[i], None if a.no_decontaminate else fgr[i])
        batch.clear()

    reader = job.reader()
    for frame in reader:
        batch.append(frame)
        if len(batch) == a.chunk:
            flush()
    if batch:
        flush()
    reader.close()
    job.finish({"downsample": ds})


if __name__ == "__main__":
    main()
