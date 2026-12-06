# Audio: voice, effects, music

> Read before any sound or mix work: adding effects or music, or a note about levels.

The cut's own voice is the master. Effects and music sit under it; the final mix goes through
two-pass loudnorm to −14 LUFS integrated, −1 dBTP (`render.py`, unless `"loudnorm": false`).
You cannot listen: measure, report the numbers, and say that you cannot hear it.

## Effects

- Fewer effects. Each one is tied to something visible (a cut, a landing, a pop). About 8 in
  18 s reads as designed; 20 reads as stock.
- A strike sound needs a strike visual; a pop needs a pop.
- Hit on the frame: most effects have an attack before the transient. `sound.py attack <file>`
  measures it; put it in the sound's `attack` field and the file starts that much earlier.
- Generated effects: about a third come back near-silent. `sound.py audit` flags duds (mean
  < −45 dB or max < −25 dB); regenerate with a punchier prompt. Normalise the kit to a −3 dB
  peak (`sound.py normalize`) and set the level in the EDL with `gain_db`.
- Starting levels under a −14 LUFS voice: effects −10 to −14 dB, sub-drops and risers −8 dB;
  then measure a window around each hit on the render.

## Music

- Music taste is the user's: offer two contrasting beds. Generated music defaults to "hype".
- The bed sits roughly 18-20 dB under voice peaks; `render.py` sidechain-ducks it under the voice
  (`"duck": true`). Ramp it out before an end card instead of letting its tail decay under the CTA.
- Prompts describe the style (instruments, tempo, mood); artist names are refused by the API.

## Generation providers

`sound.py` holds providers behind one interface (`sfx`, `music`, `cost`). ElevenLabs is the first
(`ELEVENLABS_API_KEY`). Generation prints its cost and exits without calling until
`--confirm-cost` is given — get the user's go-ahead on that cost first. A new provider (an
open-source model, a local server) is a class added to `PROVIDERS`.

## Checks on the render

QC measures integrated loudness, true peak and clipping, and reports dead air. For a mix note,
also measure per section (dialogue, music-only, end card): an end card 15 dB under the dialogue
or an effect louder than speech is a bug.

```bash
ffmpeg -i renders/vN.mp4 -ss 4.0 -t 1.5 -af ebur128=peak=true -f null -    # one section
```
