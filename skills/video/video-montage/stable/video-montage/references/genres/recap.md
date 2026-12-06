# Genre: event recap

> Read when the brief's genre is recap: an event, conference, trip or behind-the-scenes video from
> spoken takes plus supplied B-roll.

## Material first

- Probe every file (rotation, frame rate, audio, colour transfer: phones shoot HDR).
- Catalogue the B-roll with a contact sheet per clip: subject, whether the speaker is visible,
  readable slide text, useful intervals, crop focus, restrictions. For a big library, split the
  cataloguing between sub-agents by disjoint batches and check every clip was covered.
- Separate what a reference measured from what the user asks: they can want splits or a better
  ending the reference does not have. The reference's runtime does not license cutting required
  content.

## The spoken base

- Transcribe each take; choose the best complete delivery per line (mic, articulation, performance,
  completeness) and record the reason and the alternates in the EDL `reason`.
- Listen for restarts and partial words with a verbatim pass; ordinary ASR cleans them away.
- Check the base (every restart, quiet ending, take change) before any decoration. If the user asked
  for a finished first cut, keep going once the base passes; if they asked to approve the base,
  that is the preview gate.

## Composing around the story

- An intentional visual per sentence: match each claim to the slide, demo or footage that supports
  it; full-screen B-roll over uninterrupted voice for proof and immersion; brief splits (B-roll top,
  speaker bottom) for presence; spend the fast montage on the hook phrase.
- The voice is the continuous master; B-roll is muted unless a natural-sound beat is intended.
- Restrained phrase captions, a few emphasis stamps, a takeaways list that builds, a quote
  treatment only where the narration earns it.

## Revisions

Reordered or reused takes break any "removed ranges" arithmetic: always revise through the EDL and
let `render.py` remap. B-roll inserts are slots anchored to source words, so they move with the cut.

## Engines

Full-screen B-roll: a `clip` slot, the clip prepared at the output size and frame rate (its audio is
ignored; a slot file is composited full-frame at 0,0). B-roll that needs framing or motion: a
`hyperframes` slot that places it.
Splits: composition mode. Stamps, quotes, takeaways: ass or hyperframes.
