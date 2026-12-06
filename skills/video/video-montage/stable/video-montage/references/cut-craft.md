# Cut craft

> Read before writing the first EDL of a montage, and before any pacing revision.

## Where cuts go

- Cut candidates come from speech boundaries and silences: silences >= 0.4 s are the cleanest,
  0.15-0.4 s phrase boundaries are usable after a look at `timeline_view`, under 0.15 s is
  mid-phrase. Every cut works on picture and sound at once; never reason them apart.
- Keep the peaks: laughs, punchlines, emphasis. Extend past a punchline to include the reaction —
  the laugh is the beat. Speaker handoffs want 400-600 ms of air (less for fast, more for
  cinematic).
- Padding at an edge is 30-200 ms (`check-edl` warns outside it): ~50 ms before the first kept
  word, ~80 ms after the last is a good start. Tighter for montage energy, looser for documentary.
- Never trim what the speaker said to hit a runtime. Remove dead air, stumbles, aborted takes and
  repeats; if a line is long, ship it long and tell the user — the trim is their call. Approved
  copy on a paid deliverable is never trimmed.

## Word times are not cut points

- Whisper word ends are padded into pauses and starts drift by 50-100 ms; on long files the
  full-file pass drifts further. `check-edl` therefore measures the source's silences
  (`silencedetect` −35 dB, 0.12 s) and suggests snapping each edge to them; `--snap` applies.
  A snap never moves an edge into the first or last kept word, because a soft onset ("th", "f")
  sits under the silence threshold.
- Breath tails and room tone sit at about −28 to −36 dB: above a strict silence threshold yet
  heard as dead air. When a reviewer says a pause drags and silencedetect sees nothing, look at
  the RMS envelope with `timeline_view` and cut the lull.
- Edges from an isolated 10-16 s slice of the source are more exact than edges from the full-file
  transcript: `transcribe.py --windows <source> A:B -o slice.json` when a cut must be surgical.

## Retakes and stumbles

- Whisper smooths a repeated take into one clean line when transcribing continuous audio: a
  doubled phrase can be invisible in the source transcript. `check-edl` warns when a phrase ends
  one range and starts the next; QC transcribes a window around every cut of the render and
  reports a phrase heard twice.
- A take read line by line: transcribe the speech segments in isolation, flag segments slower
  than ~1.6 words/s (probable false start), keep one take per line, and record why in the EDL
  `reason`.
- Very short false starts (~60 ms) transcribe clean on every pass. The tell is a function word
  longer than 0.6 s; the proof is the waveform, not another Whisper pass.

## Picking takes across many clips

For "best take of each beat", start one sub-agent with `takes_packed.md`, the product context,
the speakers, the structure, the slips found in the pre-scan and the target runtime. It returns
ranges as JSON (`source`, `start`, `end`, `beat`, `quote`, `reason`) on word boundaries, prefers
silences >= 400 ms as cut points, and reports its total runtime. Structures to adapt: launch
(hook → problem → solution → benefit → example → CTA), tutorial (intro → setup → steps → gotchas
→ recap), interview (question → answer → follow-up), travel/event (arrival → highlights → quiet
moments → departure), documentary (thesis → evidence → counterpoint → conclusion).

## Joins

Every range is extracted with 30 ms audio fades and joined without re-encoding; captions and
slots are placed through the EDL mapping, so nothing is retimed by hand after a pacing change.
