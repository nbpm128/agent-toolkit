# HyperFrames engine

> Read before scaffolding or editing a HyperFrames slot or composition.

A slot is a folder `edit/animations/<id>/` made by `hyperframes.py new`: `index.html` from the
template, a local GSAP, the font file, the project files the CLI needs. Edit `index.html`, then
`hyperframes.py render <slot>`; it runs `hyperframes check` first and stops on errors. The CLI
version is pinned in `scripts/engines.json`. Run renders one at a time: parallel renders starve
each other (the CLI waits for a lock by default).

## Rules the template already follows (keep them)

- **Animate the inner wrapper, never the `.clip` host.** The runtime owns the host's visibility;
  a GSAP tween on it is ignored without an error, `check` passes, and the exit becomes a hard cut.
  Found in the prototype of this skill.
- Initial hidden states in CSS (`opacity: 0`), not `tl.set(..., 0)`: a set at time 0 does not
  render on frame 0.
- A later `fromTo` on an element already animated needs `immediateRender: false`, or it stamps
  its start state at load and the element is blank before its turn.
- Transforms and opacity only (`x`, `y`, `scale`, `rotation`, `opacity`). Layout properties
  (`top`, `left`, `width`) snap to whole pixels under frame capture and stutter.
- The font is loaded from the slot folder and asserted (`document.fonts.check`); a font that did
  not load renders in a fallback face with no error.
- Deterministic only: no `Date.now()`, no `Math.random()`, no network at render time.
- One paused root timeline registered on `window.__timelines["main"]`; its length is set with
  `tl.set({}, {}, <duration>)` so the slot render matches its window.

## Traps found elsewhere

- An element placed as a sibling of a full-height container flows past the frame and is clipped:
  position it absolutely against the root.
- Many `<video>` elements playing at once (a wall of clips) break caption gating; pre-composite
  the wall into one video with ffmpeg `xstack`.
- A media element without a unique `id` renders frozen; media with sparse keyframes freezes on
  seek: re-encode inserted clips with `-g 30 -keyint_min 30`.
- A range-replace edit between two comment markers once deleted a third block between them and
  every check still passed. After a patch, search the page for every element id the storyboard
  names.
- Two windows 150 ms apart: key an exit off the next window's start, not a fixed offset.

## What `check` does not prove

It lints markup, runtime errors, layout, contrast. It does not know what should exist or whether
it moved. QC looks at frames of the final render and measures each slot's alpha in its window.
