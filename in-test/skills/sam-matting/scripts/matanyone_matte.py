# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["torch>=2.6", "torchvision", "numpy<2", "pillow",
#                 "matanyone2 @ git+https://github.com/pq-yang/MatAnyone2"]
# [tool.uv]
# # MatAnyone2's own packaging fails with newer hatchling ("second file at the same path").
# build-constraint-dependencies = ["hatchling<1.26"]
# # Demo/GUI/training-only dependencies; netifaces and cchardet do not build on Windows without Visual Studio.
# override-dependencies = ["netifaces; sys_platform == 'never'", "cchardet; sys_platform == 'never'",
#   "PySide6; sys_platform == 'never'", "pyqtdarktheme; sys_platform == 'never'", "gradio; sys_platform == 'never'",
#   "tensorboard; sys_platform == 'never'", "xlsxwriter; sys_platform == 'never'", "gitpython; sys_platform == 'never'",
#   "thinplate; sys_platform == 'never'", "hickle; sys_platform == 'never'", "gdown; sys_platform == 'never'",
#   "kornia; sys_platform == 'never'", "pycocotools; sys_platform == 'never'", "scipy; sys_platform == 'never'",
#   "cython; sys_platform == 'never'", "easydict; sys_platform == 'never'", "av; sys_platform == 'never'"]
# [tool.uv.sources]
# torch = [{ index = "pytorch-cu128", marker = "sys_platform != 'darwin'" }]
# torchvision = [{ index = "pytorch-cu128", marker = "sys_platform != 'darwin'" }]
# [[tool.uv.index]]
# name = "pytorch-cu128"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
# ///
"""MatAnyone 2: soft-edged matte of ONE chosen subject (usually a person), propagated from a first-frame mask.

Normally started by sam_matte.py --route matanyone, which makes the first-frame mask with SAM. Direct use:
    uv run --script matanyone_matte.py IN.mp4 --mask first_frame_mask.png [--start S] [--trial] [--bg ...]
    uv run --script matanyone_matte.py --from <record>.json --no-trial
The mask must be the frame at --start: white = subject, black = background.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _media as m  # noqa: E402

SKILL = "sam"
WEIGHTS = "PeiqingYang/MatAnyone2"
WARMUP = 10          # first frame repeated this many times before the video (MatAnyone 2's own default)
MASK_DILATE = 10     # first-frame mask is dilated then eroded by this radius (MatAnyone 2's own default)
MASK_ERODE = 10
# Short side the model works at; the matte is scaled back to full size. Measured on a 6 GB RTX 3060 with a
# 1080x1920 clip: 1080 overflows GPU memory and crawls (minutes per second of video), 720 runs at ~4.7 fps.
DEFAULT_MAX_SIZE = 720


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    m.add_common_args(ap)
    ap.add_argument("--mask", type=Path, help="first-frame mask PNG (white = subject)")
    ap.add_argument("--max-size", type=int, default=DEFAULT_MAX_SIZE,
                    help="short side the model works at (lower it if the GPU runs out of memory; -1 = full size)")
    ap.add_argument("--label", default="", help="text kept in the run record (e.g. the SAM prompt and ids)")
    a = m.parse(ap)
    if a.mask is None or not Path(a.mask).is_file():
        m.die("--mask <first-frame mask PNG> is required (sam_matte.py --route matanyone makes it)")

    import torch
    import torch.nn.functional as F
    from PIL import Image
    from matanyone2 import InferenceCore, MatAnyone2
    from matanyone2.utils.inference_utils import gen_dilate, gen_erosion

    device = m.pick_device(a.device)
    m.set_accelerator(device)
    job = m.Job(SKILL, "matanyone-" + m.bg_variant(a), a, "SAM 3 first frame + MatAnyone 2")
    w, h = job.info.width, job.info.height
    scale = 1.0 if a.max_size <= 0 or min(w, h) <= a.max_size else a.max_size / min(w, h)
    mw, mh = int(round(w * scale)), int(round(h * scale))

    mask = np.array(Image.open(a.mask).convert("L").resize((w, h), Image.NEAREST))
    if mask.max() == 0:
        m.die(f"{a.mask} is empty: the subject is not in the first frame")
    mask = gen_erosion(gen_dilate(mask, MASK_DILATE, MASK_DILATE), MASK_ERODE, MASK_ERODE)
    mask_t = torch.from_numpy(mask).float().to(device)
    if scale != 1.0:
        mask_t = F.interpolate(mask_t[None, None], size=(mh, mw), mode="nearest")[0, 0]

    core = InferenceCore(MatAnyone2.from_pretrained(WEIGHTS), device=device)
    m.log(f"device {device}, model size {mw}x{mh} (output {w}x{h})")

    def to_model(frame: np.ndarray):
        t = torch.from_numpy(frame).to(device).permute(2, 0, 1).float()
        if scale != 1.0:
            t = F.interpolate(t[None], size=(mh, mw), mode="area")[0]
        return t / 255.0

    def to_full(pha):
        if scale != 1.0:
            pha = F.interpolate(pha[None, None], size=(h, w), mode="bilinear", align_corners=False)[0, 0]
        return pha.clamp(0, 1).mul(255).add(0.5).to(torch.uint8).cpu().numpy()

    reader = job.reader()
    with torch.inference_mode():
        for ti, frame in enumerate(reader):
            img = to_model(frame)
            if ti == 0:
                core.step(img, mask_t, objects=[1])
                for _ in range(WARMUP):
                    core.step(img, first_frame_pred=True)
                prob = core.step(img, first_frame_pred=True)
            else:
                prob = core.step(img)
            job.write(frame, to_full(core.output_prob_to_mask(prob)))
    reader.close()
    job.finish({"mask": str(Path(a.mask).resolve()), "model_size": [mw, mh], "label": a.label})


if __name__ == "__main__":
    main()
