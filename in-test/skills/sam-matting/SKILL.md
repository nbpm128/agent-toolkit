---
name: sam-matting
description: Cut out a CHOSEN person or object from a VIDEO and remove, replace or blur everything else, with SAM 3 (finds the target by text, numbered) plus MatAnyone 2 (soft hair-level edges for people), or SAM 3 alone for objects. Windows, Linux, macOS. Use for "оставь только её/его", "убери второго человека", "вырежи продукт/предмет из видео", "фон за девушкой в розовом", keep one specific person or object, cut out an object in a video. For plain background removal with everyone kept, rvm-matting is cheaper. Not for photos, not for real green-screen footage.
---

# SAM matting

## How it works

SAM answers **which pixels are this thing**: from a text prompt and one frame it returns numbered candidates, each
with a mask, and it can track a chosen candidate through a video. MatAnyone 2 answers **how opaque is each pixel of
this thing, frame after frame**: it needs the thing's mask on the first frame only, gives soft hair-level edges,
and was trained on people.

So the target is fixed first, on a numbered image of the first frame, because everything after it is long. Then
one of two routes:
- `--route matanyone`: people. SAM's mask of that frame seeds MatAnyone 2, which mattes the rest (soft edges).
- `--route sam`: any other object, or whenever MatAnyone is not wanted. SAM tracks the mask itself (hard edges,
  softened only by `--dilate` / `--feather`).

The two need incompatible packages, so each has its own script and uv environment; `sam_matte.py` chains them.
SAM 3 weights on Hugging Face are gated: access and a login on this machine are the user's to provide.
Background, audio, file names and verification are done by `scripts/_media.py`, as in any matting job.

A run costs frames / speed; an 8-second trial measures the speed and prints the estimate and the exact command for
the full run. The record of the trial ties the two together.

## Principles

1. **The user decides the look and the spend; the agent finds out the facts.** Background, target and the go-ahead
   for the full run are the user's; resolution, duration, device, access and speed come from the scripts. If no
   background was named, ask for it together with the trial result.
2. **The user picks the target when it is ambiguous.** Pick a candidate id yourself only when exactly one candidate
   on the numbered image matches the description; otherwise show the image and ask.
3. **The source is never touched.** Every run writes a new file in `matting/` next to the source.
4. **Done means verified and seen.** A run is done only when the script ends with `verify: OK` and you have looked
   at the contact sheet and said what you saw (edges, hair, lost target, flicker).
5. **A retry changes something.** After a failure read the error and change an input (`--max-size`, `--duration`,
   `--device cpu`, another `--start`, another prompt) before running again. Model licensing is not the skill's topic.

## Run

Scripts declare their own dependencies; run them with `uv run --script` (if `uv` or `ffmpeg` is missing, read
`references/setup.md`). First use downloads SAM 3 (~3.5 GB), MatAnyone 2 (~140 MB) and PyTorch if absent; say so
before it starts. Check access first:

```
uv run --script <this skill>/scripts/sam_matte.py --doctor
uv run --script <this skill>/scripts/sam_matte.py <video> --detect "<what to keep>" [--start S]
uv run --script <this skill>/scripts/sam_matte.py <video> --ids <n[,m]> --route matanyone|sam --trial [--bg ...]
```

The detection writes `matting/<stem>.sam-detect.png` (numbered) and `.json`; look at the image before choosing ids.
The trial prints the full-run command. If the target is not visible at `--start`, detect at a later `--start`.
Every option and default is in `--help` of `sam_matte.py` and `matanyone_matte.py`. A verification failure exits
with code 2 and lists the problems, including frames where the target was lost.
