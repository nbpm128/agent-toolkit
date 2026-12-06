# ASS engine

> Read before writing an ASS title spec or changing the captions block of the EDL.

`render.py` writes the ASS files itself, at render time, from the slot's spec and its window on
the output timeline; the agent writes only the spec (format in `scripts/engines/ass.py`). For a
quick look at one title: `ass.py preview <spec> --edit <edit> -o /tmp/t.ass`, then burn it on a
frame of the base.

## What it does well

- Per-letter entrances (`letters-rise`, `typewriter`), a scale pop with overshoot (`pop`), fades,
  exits (`rise-fade`, `fade`).
- Glow: a copy of the text underneath with a transparent fill and a wide blurred border
  (`glow` in the spec); `breathe` pulses its alpha while it holds.
- Captions: karaoke (the spoken word in the accent colour) or chunks, from the output-timeline
  words, so a changed cut moves them with it.

## Traps

- **Units differ inside one format.** Karaoke tags (`\k`) count centiseconds, animation tags
  (`\t`, `\move`, `\fad`) milliseconds, event times are `h:mm:ss.cc`. The generator converts; a
  hand-edited line is where it goes wrong.
- **Font size is not CSS size.** libass sizes a font by its win ascent + descent, not by the em.
  The spec takes the em size and `ass.py` converts it with the font's own metrics; letters are
  placed by measuring advances with the same font file.
- **Font lookup is by family name.** The family is read from the font file and libass gets its
  folder (`fontsdir`). A font that is not found falls back silently to another face: look at the
  frame.
- **`\pos` and `\move` exclude each other on one line**, and one line has one move: an exit is a
  separate event starting where the entrance's event ends.
- Easing is only the `accel` exponent of `\t` (< 1 decelerates, > 1 accelerates); there is no
  overshoot curve, so overshoot is two `\t` steps (to 115 %, then back to 100 %).
- Some ffmpeg builds have no libass (`ffmpeg -filters` without `subtitles`). `doctor` reports it;
  there is no fallback inside this skill.

## Layout

- Vertical video: platform UI covers about the top 14 % and the bottom 26 % of the frame. Titles
  in the upper third below the top band, captions above the bottom band (default y = 77 % of the
  height). Keep faces clear: look at the frame at the slot's middle.
- Judge legibility at phone width (about 390 px wide): the QC sheet is 360 px wide for that reason.
