---
name: video-montage
description: Edits a video from raw footage to a finished, checked file in fixed stages, each passed only on the user's explicit approve — transcript-driven cuts, captions, animated titles and graphics with an engine chosen per element (ASS, HyperFrames, Lottie), sound, and quality control measured on the rendered file. Genres include talking-head ads, creator reel recuts, uncut takes with image overlays, event recaps, multi-take demos and hook batches. Use when the user asks to edit, cut or montage footage ("edit this video", "edit these takes", "make a reel out of this", "cut the pauses and add captions", "add an animated title", "edit it like this reference", "split these hooks"), sends notes on a cut this skill delivered, or asks where a montage stopped in a folder with edit/state.json. Not for background removal or cutouts, a motion graphic with no footage, a one-off ffmpeg conversion or trim, transcription alone, or publishing.
license: MIT (scripts adapted from video-use, see scripts/LICENSE-video-use.txt)
---

# Video Montage

A montage is a chain of artifacts in `<videos_dir>/edit/`, each made from the one before:

sources → transcripts → **brief** → **storyboard** → EDL + slots → render `vN` (preview, then final) → QC `vN`

**The step is the first artifact that is missing, stale or not approved.** An artifact is stale when
an input it was made from changed. Four artifacts carry a gate: `brief` and `storyboard` are
decisions, `preview` and `final` are results to judge. A gate is passed only by an `approve`
recorded in `state.json`, and nothing downstream of an unpassed gate is built. A reviewer's note on
the final opens a revision: a storyboard or EDL change, a new version, the same gates.

**The video is read as text; pictures are taken on demand.** The word-level transcript is the
surface you cut on; filmstrips and waveforms (`timeline_view.py`) are drawn only at decision points.
Cuts fall on word boundaries and measured silences, because audio is where a bad cut is heard first.

**The output timeline is the source timeline mapped through the EDL.** Captions, graphic slots and
sounds are anchored to source words and placed by the mapping, so a changed cut moves them all.

**A graphic is a slot: a window on the output timeline filled by one engine.** In `overlay` mode
ffmpeg renders the base and each engine returns a file with alpha (or ASS events); in `composition`
mode HyperFrames renders the whole picture over the cut. Engines are swapped per slot.

**What the build intended and what the file contains differ silently** — a tween the renderer
ignored while its check passed, a Lottie layer that rendered empty, HDR sources that dropped every
card. So every claim about the output is a measurement of the rendered file: its frames, its
loudness, its duration, the words heard in it.

## Principles

1. **The user decides at the gates; only the word `approve` passes one.** An answer to a question,
   "looks good" or more discussion changes the document, and the gate is offered again. The legal
   fast path: the user names a gate to skip (`skip preview`), and the script records the skip.
2. **You recommend, the user chooses.** Takes, structure, mode, engine per slot, style: each
   recommendation carries its reason and its cost (render time, dependencies, money) on the same
   line. Facts come from tools, never from questions.
3. **Talk to the user in the user's language.** Questions, disclosures, reports and recommendations
   follow the language the user writes in; the content you write into `edit/` documents too. The
   skill's files, the documents' headings and field names, identifiers, commands, file names and the
   gate words (`approve`, `amend`, `skip <gate>`) stay as they are.
4. **Nothing is spent or sent outside without a go-ahead at that moment.** Sound generation states
   its cost and runs only after the user agrees to it; local engines need no go-ahead.
5. **Deterministic goes to a script, taste stays with you.** A check with the same verdict on the
   same input is a script and its exit code; judging a frame, a take or a style is yours, done by
   looking at the rendered evidence.

## Where you are

Do not reason it out. Ask:

```
uv run --project <skill> <skill>/scripts/montage.py status <videos_dir>
```

It prints the step and the next action. Open every message of a montage with its first line
(`Montage: <folder> · <step> · gate <name> waits for the user`) so the state stays in front of both
of you. `<skill>` is the directory holding this file. On a machine that has not run the skill, and
whenever a tool fails, run `montage.py doctor <videos_dir>` first and follow `references/install.md`.

## The pipeline

| Step | Do | Read first |
|---|---|---|
| start | `montage.py new <videos_dir>` — creates `edit/` next to the sources (never inside the skill) | — |
| transcribe | `uv run --script <skill>/scripts/transcribe.py <videos_dir>`: cached per source, writes `takes_packed.md`. Read it; sample one or two `timeline_view.py` images; list the verbal slips | `references/install.md` if it fails |
| brief | Ask in rounds, questions shaped by the material; fill `edit/brief.md` (genre, delivery, keep/cut, look, mode, default engine) | `references/engines.md`; `references/style-clone.md` if there is a reference video |
| storyboard | Fill `edit/storyboard.md` (created when the brief passes): one row per beat with take, visual, engine, reason, cost | `references/genres/<genre>.md`, `references/engines.md`, `references/motion.md` |
| edl | Write `edit/edl.json` (schema: `scripts/edl.schema.json`), then `montage.py check-edl <edit>`; `--snap` moves edges to measured silence | `references/cut-craft.md` |
| slots | Build each graphic with its engine script under `edit/animations/<id>/`. Several slots: one sub-agent per slot, all at once, each with a filled `templates/slot-brief.md` | `references/engines/<engine>.md`; `references/composition-mode.md` in composition mode; `references/audio.md` for sound |
| preview | `render.py <edit> --kind preview` → `qc.py <edit>` → open `qc/vN/sheet.png` and the frames of every finding → fix and re-render (at most 3 rounds) → write `qc/vN/qc-report.md` from `templates/qc-report.md` → gate | `references/qc.md` |
| final | `render.py <edit> --kind final` → `qc.py` → report → gate | `references/qc.md` |
| done | Deliver `renders/vN.mp4` with its QC verdict; append a session entry to `edit/project.md` | — |

Genre and engine references, read when the brief names the genre or the storyboard names the engine:

| Genre in the brief | Read | Engine in a slot | Read |
|---|---|---|---|
| talking-head-ad | `references/genres/talking-head-ad.md` | ass | `references/engines/ass.md` |
| reel-recut | `references/genres/reel-recut.md` | hyperframes | `references/engines/hyperframes.md` |
| talking-head-overlays | `references/genres/talking-head-overlays.md` | lottie | `references/engines/lottie.md` |
| recap | `references/genres/recap.md` | clip | `references/engines.md` |
| multi-take | `references/genres/multi-take.md` | | |
| hooks | `references/genres/hooks.md` | | |
| general (anything else) | `references/genres/general.md` | | |

A new genre or engine is a new reference file and a row here; the pipeline does not change.

`render.py` refuses to run before the storyboard gate passes, and refuses a final before the preview
gate passes (or is skipped) for the current inputs. Every render is a new `renders/vN.mp4`; versions
are never overwritten.

**Revisions.** For each reviewer note, first extract the frame it points at from the delivered
version. Change the storyboard (its gate reopens because its hash changed) or only the EDL (preview
and final reopen), render, run QC, and fill the reviewer-notes table of the QC report: note, frame
before, change, evidence measured on the new version. `montage.py reopen <edit> <gate> --reason ...`
clears a gate explicitly when the change is not in a file.

## The gate

Before a gate, disclose in the user's language: what the document or render says (for a render,
its QC verdict, coverage and every finding), every open point, and every decision you made without
asking — `None.` for an empty list. Then offer exactly:

- `approve` ★ — I record the approval and move to the next step
- `amend` — say what to change
- `skip <gate>` — record that this gate is skipped, with the reason you give

Only these words change a gate: on `approve` run `montage.py approve <edit> <gate>`, on
`skip <gate>` run `montage.py skip <edit> <gate> --reason "<the user's reason>"`. Anything else —
an answer, a correction, "ok", "looks good" — goes into the document, which is disclosed and offered
again.

## Commands

All scripts run with `uv run --project <skill> <skill>/scripts/<script>` except `transcribe.py`,
which runs with `uv run --script`.

| When | Run |
|---|---|
| state and next action | `montage.py status <videos_dir>` |
| tools, model, engines in use | `montage.py doctor <videos_dir>` |
| validate cuts, snap to silence | `montage.py check-edl <edit> [--snap]` |
| record a gate | `montage.py approve <edit> <gate>` / `skip` / `reopen` |
| transcripts, isolated windows | `transcribe.py <videos_dir>` / `--windows <media> A:B,C:D -o out.json` |
| look at a range | `timeline_view.py <video> <start> <end>` |
| ASS title preview | `engines/ass.py preview <spec> --edit <edit> -o t.ass` |
| HyperFrames slot or composition | `engines/hyperframes.py new <dir> --duration D --font F [--composition]`, then `render <dir>` |
| Lottie slot | `engines/lottie.py render <anim.json> -o render.webm`; text as shapes: `lottie.py text` |
| sound effects, music, checks | `sound.py sfx|music ... [--confirm-cost]`, `audit`, `normalize`, `attack` |
| render, check | `render.py <edit> --kind preview|final [--base-only]`, `qc.py <edit> [--version N]` |

## When not to use

A one-off conversion, trim or transcode with no editing decision is plain ffmpeg. Background
removal belongs to the matting skills. A motion graphic or explainer with no footage is HyperFrames
or Manim on their own.
