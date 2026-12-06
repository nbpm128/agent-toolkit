# Composition mode

> Read when the brief picks `composition`, before building the composition.

The cut base becomes an element of a HyperFrames page, so the picture itself can move: split
screens, the speaker in a circle over a full-screen card, punch-ins timed to graphics.

## Flow

1. Storyboard approved, EDL written with `"mode": "composition"` and
   `"composition": {"file": "animations/_composition/render.mp4"}`.
2. `render.py <edit> --base-only` writes `animations/_composition/base.mp4` (the cut, graded, at
   output size).
3. `hyperframes.py new <edit>/animations/_composition --composition --font ...` (the length comes from the base)
4. Build the page: move `#frame` (the base) and animate `#gfx`. Leave titles and captions that
   ASS can draw to ASS: they are burned after this render.
5. `hyperframes.py render <edit>/animations/_composition` → `render.mp4` (SDR forced).
6. `render.py --kind preview`: takes the composition picture, keeps the cut's own audio, burns ASS
   slots and captions last, mixes sounds, loudnorm.

Any change to the EDL changes the base: repeat from step 2 (render.py refuses a composition whose
length differs from the cut).

## Traps

- **HDR sources.** HyperFrames switches to an HDR layered composite when it sees an HDR video and
  drops every DOM layer from the render while its snapshot still shows them. `--base-only` already
  tone-maps the base to SDR BT.709 and `hyperframes.py render` forces `--sdr`; keep both.
- **Audio.** The page's video is muted on purpose. HyperFrames' own mixdown has landed about
  2.6 dB under the source; `render.py` takes audio only from the cut.
- **Cost.** Every revision re-renders the whole picture (~4 s of render per second of video on
  the test machine, estimated from the slot timing). Say so when recommending this mode.
- A mode change (split → full) must hide the old layout's containers at the switch frame, or a
  panel flashes over the new shot for one frame. Look at frames at every switch in the QC sheet.
