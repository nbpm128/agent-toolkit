# Genre: reel recut

> Read when the brief's genre is reel-recut: a creator's own vertical talking-head reel recut into
> their signature look ("make it match my other videos", "add my captions and banner", "tighten it").

## The look (four elements)

1. A persistent title banner at the top: a rounded box in the creator's accent colour, heavy
   weight, upper case, one or two short lines parallel to the hook.
2. Karaoke captions in the lower third: bold white with a thick dark outline, short phrases
   (~2 s, up to ~6 words), cleaned: fillers dropped, brand names fixed. Captions here are
   paraphrase-clean, not verbatim.
3. A callout box mid-screen for an aside or the comment-keyword CTA ("comment GUIDE"), in the
   banner's style; suppress the captions it overlaps so the words do not show twice.
4. Tight "talking over myself" pacing: inter-phrase pauses cut so phrases butt together.

Capture the creator's values (accent colour sampled from a frame, font, positions as fractions of
the height) once and keep them in the brief; reuse them on every recut.

## Raw-cut mode

For a first cut on a brand deal, where the brand's editor finishes the video: pacing only, no
graphics, captions `none`, and keep the source frame rate (60 fps masters are not downsampled to 30
on the way to their editor).

## Cuts

- Silence cutting by energy fails on a noisy source (car, cafe, fan): it finds a handful of pauses
  and misses the rest. Check how many silences `check-edl` measures; if few, plan the cuts from
  words and look at the waveform.
- Many cuts (100+) on a long take: every join gets a 30 ms fade; a hard butt-join clicks, and a
  reviewer hears it as "glitchy" long before any transcript does.
- A censor bleep cannot be placed from a transcript (it lands 100-350 ms early); place it from the
  waveform and prove it on the render.

## Engines

Banner, captions and callouts: ass (all text). Nothing here needs HyperFrames.
