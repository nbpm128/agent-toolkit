# Choosing an engine

> Read before filling the Engine column of a storyboard, and before recommending a mode in the brief.
> The registry with dependencies and measured times is `scripts/engines.json`; this file is how to choose.

A graphic is a slot: a window on the output timeline filled by one engine. The engine is chosen
per slot. Recommend the cheapest engine that can draw the element well, and put the reason and
the cost on the same storyboard row. The user may change any row; the storyboard gate approves all.

## Decision

| The element is | Recommend | Because |
|---|---|---|
| captions, karaoke | ass | burned in the final pass, no extra render, exact word timing |
| a text title: letters rising, pop, fade, glow, typewriter | ass | ~3 s for the whole clip; `ass.py` lays out letters from the font's metrics |
| a card, a panel, a screenshot in a frame, a list that builds, shadows, masks, gradients | hyperframes | anything a web page can draw, GSAP motion, real `text-shadow` glow |
| a ready-made vector animation (icon, loader, arrow, burst, a LottieFiles asset) | lottie | Python only, fast; the asset already exists |
| full-screen B-roll or a screen recording, no motion design | clip | composited as it is; prepare it at the output size first |
| text inside a Lottie animation | lottie with glyph shapes (`lottie.py text`) — or ass for the text and lottie for the shapes | rlottie draws no native text layer |
| the video itself moving (split screen, picture in a circle, punch-in synced to a card) | composition mode (hyperframes) | the base becomes an element of the page |

Cost of being wrong: an ASS slot that needs a mask cannot be finished; a HyperFrames slot that is
only text costs ~10x the render time on every revision. When torn, start with the cheaper engine
for the preview and say so in the storyboard.

## Modes

- **overlay** (default): ffmpeg cuts and renders the base; slots are composited over it; the
  cut's audio stays the master. HyperFrames never touches the base video or the audio, so its HDR
  and mixdown traps do not apply.
- **composition**: `render.py --base-only` writes the cut; HyperFrames builds the whole picture
  on it (`hyperframes.py new --composition`); `render.py` takes that picture, keeps the cut's own
  audio, burns ASS titles and captions last. Read `composition-mode.md` before choosing it.

Recommend composition only when the picture itself must move with the graphics. Everything else
is overlay.

## Adding an engine

An engine is: an entry in `scripts/engines.json`, a script in `scripts/engines/` that produces a
file with alpha (or ASS events) for a slot window, and a reference in `references/engines/`
with its traps. `render.py` composites any alpha video; nothing else changes.
