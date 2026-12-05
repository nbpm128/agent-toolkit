# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["torch>=2.6", "torchvision", "transformers>=5.0", "numpy<2", "pillow"]
# [tool.uv.sources]
# torch = [{ index = "pytorch-cu128", marker = "sys_platform != 'darwin'" }]
# torchvision = [{ index = "pytorch-cu128", marker = "sys_platform != 'darwin'" }]
# [[tool.uv.index]]
# name = "pytorch-cu128"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
# ///
"""SAM 3: cut out a CHOSEN person or object from a video.

1) Find candidates on the frame at --start and number them (writes a numbered PNG + JSON next to the source):
       uv run --script sam_matte.py IN.mp4 --detect "woman in a pink sweater" [--detect "phone"] [--start S]
2) Run with the chosen ids, by one of two routes:
       --route matanyone   SAM mask of that frame -> MatAnyone 2 over the video (soft edges; made for people)
       --route sam         SAM tracks the mask through the video itself (any object; hard edges, --dilate/--feather)
       uv run --script sam_matte.py IN.mp4 --ids 1 --route matanyone --trial --bg blur
3) Full run: the command printed at the end of the trial (it repeats the trial's record with --no-trial).

SAM 3 weights (facebook/sam3) are gated: the user needs access on Hugging Face and a login on this machine.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _media as m  # noqa: E402

SKILL = "sam"
SAM_REPO = "facebook/sam3"
MATANYONE_WEIGHTS = "PeiqingYang/MatAnyone2"
LOGIN_HINT = "uvx --from huggingface_hub hf auth login"
DETECT_THRESHOLD = 0.5
MASK_THRESHOLD = 0.5
SAM_DILATE = 2     # px, SAM-only route: grow the hard mask a little ...
SAM_FEATHER = 3    # px, ... and blur its edge
KEEP_NON_COND = 16  # tracker memory kept per object (frames); older frames are dropped so long videos fit in RAM
PALETTE = [(255, 64, 64), (64, 160, 255), (64, 220, 96), (255, 196, 0), (200, 80, 255), (0, 220, 220),
           (255, 128, 0), (255, 64, 160)]


def torch_dtype(device):
    import torch

    return {"cuda": torch.bfloat16, "mps": torch.float16}.get(device.type, torch.float32)


def detect_paths(src: Path) -> tuple[Path, Path, Path]:
    base = str(src.parent / m.OUTPUT_DIR / f"{src.stem}.sam-detect")
    return Path(base + ".json"), Path(base + ".png"), Path(base + ".masks.npz")


def hf_access(repo: str) -> str:
    try:
        from huggingface_hub import get_hf_file_metadata, hf_hub_url

        get_hf_file_metadata(hf_hub_url(repo, "config.json"))
        return "access OK" + (", cached" if m.hf_cached(repo) else ", downloads on first use (~3.5 GB)")
    except Exception as e:  # noqa: BLE001 - any failure here means "no usable access"
        return f"NO ACCESS ({type(e).__name__}): request access on huggingface.co/{repo}, then run: {LOGIN_HINT}"


def doctor() -> None:
    rows = m.doctor_common()
    rows.append((SAM_REPO, hf_access(SAM_REPO)))
    rows.append((MATANYONE_WEIGHTS, "cached" if m.hf_cached(MATANYONE_WEIGHTS) else "downloads on first use (~140 MB)"))
    m.print_doctor(rows)


def load(cls, device):
    try:
        return cls.from_pretrained(SAM_REPO, dtype=torch_dtype(device)).to(device).eval()
    except OSError as e:
        m.die(f"cannot load {SAM_REPO} ({e}). Request access on huggingface.co/{SAM_REPO} and run: {LOGIN_HINT}",
              m.EXIT_SETUP)


# --------------------------------------------------------------------------- 1) detection

def detect(a) -> None:
    import torch
    from PIL import Image, ImageDraw, ImageFont
    from transformers import Sam3Model, Sam3Processor

    src = a.input.resolve()
    device = m.pick_device(a.device)
    frame = m.read_frame(src, a.start)
    proc = Sam3Processor.from_pretrained(SAM_REPO)
    model = load(Sam3Model, device)
    found = []  # (prompt, score, box, mask), numbered in prompt order, best score first within a prompt
    for prompt in a.detect:
        inputs = proc(images=Image.fromarray(frame), text=prompt, return_tensors="pt").to(device)
        inputs["pixel_values"] = inputs["pixel_values"].to(torch_dtype(device))
        with torch.inference_mode():
            out = model(**inputs)
        res = proc.post_process_instance_segmentation(out, threshold=a.threshold, mask_threshold=MASK_THRESHOLD,
                                                      target_sizes=inputs["original_sizes"].tolist())[0]
        scores = res["scores"].float().cpu().numpy()
        order = np.argsort(-scores)
        found += [(prompt, scores[k], res["boxes"][k].float().cpu().numpy(), res["masks"][k].cpu().numpy().astype(bool))
                  for k in order]
    masks = [f[3] for f in found]

    jpath, ppath, npath = detect_paths(src)
    jpath.parent.mkdir(parents=True, exist_ok=True)
    h, w = frame.shape[:2]
    cands = [{"id": i + 1, "prompt": p, "score": round(float(s), 3), "box": [round(float(v)) for v in b],
              "area": round(float(mk.mean()), 4)} for i, (p, s, b, mk) in enumerate(found)]
    np.savez_compressed(npath, **{str(c["id"]): mk for c, mk in zip(cands, masks)})

    img = Image.fromarray(frame).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = ImageFont.load_default(size=max(24, h // 25))
    for c, mk in zip(cands, masks):
        col = PALETTE[(c["id"] - 1) % len(PALETTE)]
        tint = np.zeros((h, w, 4), np.uint8)
        tint[mk] = (*col, 110)
        overlay = Image.alpha_composite(overlay, Image.fromarray(tint))
        draw = ImageDraw.Draw(overlay)
        x0, y0, x1, y1 = c["box"]
        draw.rectangle([x0, y0, x1, y1], outline=(*col, 255), width=max(3, h // 300))
        draw.text((x0 + 8, y0 + 8), str(c["id"]), fill=(255, 255, 255, 255), font=font,
                  stroke_width=max(2, h // 400), stroke_fill=(0, 0, 0, 255))
    shown = Image.alpha_composite(img, overlay).convert("RGB")
    if max(shown.size) > 1280:
        shown.thumbnail((1280, 1280))
    shown.save(ppath)
    jpath.write_text(json.dumps({"source": str(src), "start": a.start, "prompts": a.detect, "threshold": a.threshold,
                                 "image": str(ppath), "masks": str(npath), "candidates": cands},
                                ensure_ascii=False, indent=2), encoding="utf-8")
    if not cands:
        m.log(f"no candidates for {a.detect} at {a.start:.2f}s (threshold {a.threshold}); "
              "try another wording, a lower --threshold, or a --start where the subject is visible")
    for c in cands:
        m.log(f"  #{c['id']} [{c['prompt']}]: score {c['score']}, box {c['box']}, area {c['area'] * 100:.1f}%")
    m.log(f"numbered image: {ppath}")
    m.log(f"candidates: {jpath}")


# --------------------------------------------------------------------------- 2) runs

def chosen(a) -> tuple[dict, list[int], dict[int, np.ndarray]]:
    jpath, _, npath = detect_paths(a.input.resolve())
    if not jpath.is_file():
        m.die(f"no detection for this video yet: run --detect \"<what to keep>\" first ({jpath} missing)")
    det = json.loads(jpath.read_text(encoding="utf-8"))
    det.setdefault("prompts", [det.get("prompt")])  # records written before multi-prompt detection
    if abs(det["start"] - a.start) > 1e-3:
        m.die(f"the detection was made at {det['start']}s but this run starts at {a.start}s: "
              "detect again with the same --start")
    ids = [int(x) for x in str(a.ids).split(",") if x.strip()]
    known = {c["id"] for c in det["candidates"]}
    if not ids or not set(ids) <= known:
        m.die(f"--ids {a.ids}: choose from {sorted(known)} (see {det['image']})")
    with np.load(npath) as z:
        masks = {i: z[str(i)] for i in ids}
    return det, ids, masks


def run_matanyone(a, det, ids, masks) -> None:
    src = a.input.resolve()
    mask_png = src.parent / m.OUTPUT_DIR / f"{src.stem}.sam-ids-{'-'.join(map(str, ids))}@{a.start:g}s.mask.png"
    from PIL import Image

    Image.fromarray((np.any(np.stack(list(masks.values())), axis=0) * 255).astype(np.uint8)).save(mask_png)
    uv = shutil.which("uv")
    if not uv:
        m.die("uv not found on PATH (see references/setup.md)", m.EXIT_SETUP)
    cmd = [uv, "run", "--script", str(Path(__file__).resolve().parent / "matanyone_matte.py"), str(src),
           "--mask", str(mask_png), "--mode", a.mode, "--bg", a.bg, "--start", str(a.start), "--device", a.device,
           "--label", f"prompts={det['prompts']!r} ids={ids}", "--trial" if a.trial else "--no-trial"]
    if a.duration is not None:
        cmd += ["--duration", str(a.duration)]
    if a.output:
        cmd += ["-o", str(a.output)]
    if a.max_size is not None:
        cmd += ["--max-size", str(a.max_size)]
    m.log(f"MatAnyone 2 route: {' '.join(cmd[3:5])} ...")
    sys.exit(subprocess.run(cmd).returncode)


def run_sam(a, det, ids, masks) -> None:
    import torch
    from transformers import Sam3TrackerVideoModel, Sam3TrackerVideoProcessor

    device = m.pick_device(a.device)
    m.set_accelerator(device)
    job = m.Job(SKILL, "track-" + m.bg_variant(a), a, "SAM 3 tracker")
    proc = Sam3TrackerVideoProcessor.from_pretrained(SAM_REPO)
    model = load(Sam3TrackerVideoModel, device)
    session = proc.init_video_session(inference_device=device, video_storage_device="cpu", dtype=torch_dtype(device))
    reader = job.reader()
    with torch.inference_mode():
        for i, frame in enumerate(reader):
            inputs = proc(images=frame, device=device, return_tensors="pt")
            if i == 0:
                proc.add_inputs_to_inference_session(session, frame_idx=0, obj_ids=ids,
                                                     input_masks=[masks[k] for k in ids],
                                                     original_size=inputs["original_sizes"][0])
            out = model(inference_session=session, frame=inputs["pixel_values"][0].to(torch_dtype(device)))
            pm = proc.post_process_masks([out.pred_masks], original_sizes=inputs["original_sizes"], binarize=True)[0]
            union = pm.reshape(-1, *pm.shape[-2:]).any(dim=0).cpu().numpy()
            job.write(frame, m.soften_mask(union, a.dilate, a.feather))
            forget(session, i)
    reader.close()
    job.finish({"prompts": det["prompts"], "ids": ids, "dilate": a.dilate, "feather": a.feather})


def forget(session, i: int) -> None:
    """Drop what a streaming session no longer needs, so memory does not grow with the video length."""
    frames = getattr(session, "processed_frames", None)
    if isinstance(frames, dict):
        # Blank, never delete: the session numbers a new frame by len(processed_frames), so deleting entries made
        # every later frame reuse an old index and the mask froze on its first-frame shape (seen on a contact sheet).
        for k in [k for k in frames if k < i and frames[k] is not None]:
            frames[k] = None
    for out in getattr(session, "output_dict_per_obj", {}).values():
        non_cond = out.get("non_cond_frame_outputs") if isinstance(out, dict) else None
        if isinstance(non_cond, dict):
            for k in [k for k in non_cond if k < i - KEEP_NON_COND]:
                non_cond.pop(k, None)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    m.add_common_args(ap)
    ap.add_argument("--doctor", action="store_true", help="show installs, caches and Hugging Face access, then exit")
    ap.add_argument("--detect", metavar="TEXT", action="append",
                    help="find and number candidates for TEXT on the frame at --start; repeat for several things (woman, phone)")
    ap.add_argument("--threshold", type=float, default=DETECT_THRESHOLD, help="detection score threshold")
    ap.add_argument("--ids", help="candidate ids from the detection, e.g. 1 or 1,3")
    ap.add_argument("--route", choices=("matanyone", "sam"),
                    help="matanyone: soft edges, for people; sam: SAM tracks the mask (objects, or no MatAnyone)")
    ap.add_argument("--dilate", type=int, default=SAM_DILATE, help="route sam: grow (+) or shrink (-) the mask, px")
    ap.add_argument("--feather", type=int, default=SAM_FEATHER, help="route sam: edge blur, px")
    ap.add_argument("--max-size", type=int, help="route matanyone: short side the model works at (see its --help)")
    a = m.parse(ap)
    if a.doctor:
        return doctor()
    if a.input is None:
        m.die("no input video given")
    m.require_ffmpeg()
    if a.detect:
        return detect(a)
    if not a.ids or not a.route:
        m.die("give --detect \"<what>\" first, then --ids <n> --route matanyone|sam")
    det, ids, masks = chosen(a)
    (run_matanyone if a.route == "matanyone" else run_sam)(a, det, ids, masks)


if __name__ == "__main__":
    main()
