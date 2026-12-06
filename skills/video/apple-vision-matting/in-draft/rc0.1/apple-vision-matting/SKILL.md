---
name: apple-vision-matting
description: macOS only. Remove, replace or blur the background in a VIDEO with Apple's built-in Vision framework, with no model download and no GPU setup. Use on a Mac for "удали фон", "замени фон", "размой фон", "вырежи человека", "сделай прозрачный фон", "через Apple Vision", "без скачивания моделей", or for cutting out the main object (product) on macOS 14+. Does not run on Windows or Linux (use rvm-matting there); cannot pick one person among several (use sam-matting). Not for photos.
---

# Apple Vision matting

> Status: **untested**. Written on Windows; report the first run on a Mac as the first test, with its contact sheet.

## How it works

Removing a background is computing, for every frame, an alpha `a` in [0, 1] and writing `a*F + (1-a)*B`. Only `a`
needs a model; frames, background, container, audio and file name are done by `scripts/_media.py`.

On macOS the Vision framework computes `a` with models built into the OS, on the Neural Engine, so nothing is
downloaded but PyObjC. Two requests cover two subjects:
- `--subject person` (macOS 12+): a soft matte of **all** people, quality `fast` / `balanced` / `accurate`;
- `--subject object` (macOS 14+): masks of the salient foreground objects, for products and things.

Mattes are computed frame by frame, so edges can flicker more than with RVM; `accurate` reduces it. The script
refuses to start off macOS or below the version a subject needs, and says which sibling skill fits instead.

A run costs frames / speed; an 8-second trial measures the speed and prints the estimate for the whole input. The
trial and its full run are tied by the JSON record the trial writes.

## Principles

1. **The user decides the look and the spend; the agent finds out the facts.** Background, subject and the go-ahead
   for the full run are the user's; macOS version, resolution, duration and speed come from the script. If no
   background was named, ask for it together with the trial result.
2. **The source is never touched.** Every run writes a new file in `matting/` next to the source.
3. **Done means verified and seen.** A run is done only when the script ends with `verify: OK` and you have looked
   at the contact sheet and said what you saw (edges, hair, holes, flicker).
4. **A retry changes something.** After a failure read the error and change an input before running again.

## Run

Run the script with `uv run --script` (if `uv` or `ffmpeg` is missing, read `references/setup.md`).

```
uv run --script <this skill>/scripts/vision_matte.py --doctor
uv run --script <this skill>/scripts/vision_matte.py <video> --trial [--subject person|object] [--bg ...]
uv run --script <this skill>/scripts/vision_matte.py --from <trial record .json> --no-trial
```

Every option, its default and the background grammar are in `--help`. A verification failure exits with code 2;
a platform or version refusal exits with code 3.
