---
name: rvm-matting
description: Remove, replace or blur the background behind people in a VIDEO with Robust Video Matting, the cheapest local option (small model, soft hair-level edges, Windows/Linux/macOS). Use for "удали фон", "замени фон на ...", "размой фон", "вырежи человека", "сделай прозрачный фон", "зелёный фон без хромакея", remove/replace/blur background behind a person. It keeps EVERY person in frame and only people; to keep one chosen person or cut out an object use sam-matting. Not for photos, and not for footage shot on a real green screen (chroma key it instead).
---

# RVM matting

## How it works

Removing a background is computing, for every frame, an alpha `a` in [0, 1] and writing `a*F + (1-a)*B`. Only `a`
needs a model; reading frames, the background `B`, the container, the audio and the file name are fixed by the
request and done by `scripts/_media.py`.

RVM computes `a` for **every person in the frame at once**, with soft hair-level edges, and it is recurrent: each
frame's matte uses the earlier frames, so the video goes through once, in order. It does not know *which* person is
wanted and does not handle non-human subjects: a request for one chosen person or an object belongs to sam-matting.
On a Mac where the user wants nothing downloaded, apple-vision-matting is the alternative.

A run costs frames x pixels / speed, and the speed depends on the machine, so an 8-second trial measures it and
prints the estimate for the whole input before anyone waits for it. A trial and its full run are tied by the JSON
record the trial writes.

## Principles

1. **The user decides the look and the spend; the agent finds out the facts.** Background and the go-ahead for the
   full run are the user's; resolution, fps, duration, device and speed come from the script, never from questions.
   If no background was named, ask for it together with the trial result.
2. **The source is never touched.** Every run writes a new file in `matting/` next to the source.
3. **Done means verified and seen.** A run is done only when the script ends with `verify: OK` and you have looked
   at the contact sheet and said what you saw (edges, hair, holes, flicker).
4. **A retry changes something.** After a failure read the error and change an input (`--chunk`, `--duration`,
   `--device cpu`, a smaller `--downsample`) before running again.

## Run

Scripts declare their own dependencies; run them with `uv run --script` (if `uv` is missing, read
`references/setup.md`). The first run installs PyTorch (about 2.5 GB with CUDA on Windows/Linux) and the model
(about 15 MB); say so before it starts.

```
uv run --script <this skill>/scripts/rvm_matte.py --doctor
uv run --script <this skill>/scripts/rvm_matte.py <video> --trial [--start S] [--bg ...]
uv run --script <this skill>/scripts/rvm_matte.py --from <trial record .json> --no-trial
```

Every option, its default and the background grammar are in `--help`. Each run prints its output, the contact
sheet and the record path; a verification failure exits with code 2 and lists the problems.
