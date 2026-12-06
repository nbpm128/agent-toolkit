# Cloning a reference style

> Read when the user gives a reference video to match ("edit it like this"), before the brief gate.

The output is a style section in the brief and directives in the storyboard, not a render. The
build then follows them.

## Collect evidence from the reference

1. `ffprobe` it; download a link with `uvx yt-dlp <url>` into `edit/verify/`.
2. Cuts: `ffmpeg -i ref.mp4 -vf "select='gt(scene,0.3)',showinfo" -f null -` lists hard cuts.
   Count cuts per second, and separately count *builds* per second (caption words, list items,
   zoom punches that pop in within a shot): perceived pace is roughly twice the cut rate.
3. Frames: one contact sheet per 2-3 s and a frame at every cut (`timeline_view.py` on the
   reference). Note positions as fractions of the frame height, colours sampled from frames,
   the font (or its nearest free match).
4. Audio: is there music, how loud under the voice, how many effects and on what.
5. Transcript of the reference (`transcribe.py --windows ref.mp4 0:<len>`) to map graphics to words.

## What makes a clone work

- **Modes, not looks.** Editors run conditional rules: lowercase sans while the face is on
  screen, serif capitals when a graphic replaces it. Capture the condition, not only the two looks.
- **Builds per second**, not only cuts per second (above).
- **The once-per-video trick.** Most references have one spike moment. Name it and use it once.
- **Name the devices** ("screenshot over its own blurred blow-up", "highlight swipe as the voice
  reads"). A device with a name can be rebuilt on new lines.
- **Say what each overlay is for.** "White serif caps on black" is copying; "the authority
  register, used when a claim should be taken as fact" lets the storyboard use it on lines the
  reference never said.

## Into the documents

The brief's Look and sound section names the reference and summarises the measured style; the
storyboard cites the device used on each beat. What the user asks for overrides the reference: a
user can want splits or a better ending the reference does not have, and the reference's runtime
is not a licence to cut required content.
