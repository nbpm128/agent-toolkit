# Lottie engine

> Read before writing or importing a Lottie animation for a slot.

`lottie.py render <anim.json> -o render.webm` renders through rlottie (Python, no browser) to a
VP9 WebM with alpha at the composition's own size and frame rate. Make the composition the output
size (e.g. 1080x1920) and as long as the slot.

## rlottie limits (each found by running it)

| Limit | What happens | Do instead |
|---|---|---|
| native text layer (`ty: 5`) | renders 0 pixels | `lottie.py text "WORD" --font F --size N` gives glyph shapes centred on (0, 0); `--per-letter` gives one group per letter with its x for staggers. Or put the text in an ASS slot |
| effects (`ef`: Gaussian blur, glow, drop shadow) | ignored | fake a glow with 2-3 wide strokes of falling opacity under the shape; it reads flatter than a real blur — if the glow matters, use HyperFrames or ASS |
| last keyframe with easing handles (`o`/`i`) | the property renders empty after it | `render` strips them into a fixed copy (`<name>.rlottie.json`) and says how many |
| item order in a shape group | the LAST item is drawn first | list the fill before the stroke when the fill must sit on top |

`render` refuses text layers, warns about effects, and reports frames that come out empty; a
fully empty render is an error.

## Authoring

- Keyframe easing is a cubic bezier per keyframe: `o` (out of this key) and `i` (into the next).
  Entrances decelerate (`o: {x:[0.215], y:[0.61]}`, `i: {x:[0.355], y:[1]}`), exits accelerate.
  Overshoot is an `i.y` above 1.
- Parenting moves children but does not pass opacity: fade every layer that must fade.
- For a ready-made asset (LottieFiles), check its size and frame rate against the output and its
  licence before using it; recolour through its fills, not by re-drawing.
- The diffusion studio `text-to-lottie` skill (MIT) is a good recipe source for typography, lower
  thirds and effects, but it verifies in Skia Skottie, which renders text and effects that
  rlottie does not. Translate its text into glyph shapes before rendering here.
