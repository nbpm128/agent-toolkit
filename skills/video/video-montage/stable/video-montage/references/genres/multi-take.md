# Genre: multi-take demo

> Read when the brief's genre is multi-take: a product demo recorded in several takes, each take a
> screen recording plus a camera video plus a mic track, to be cut into one ad.

## Base cut first, graphics second

1. **Sync.** Line up each take's screen, camera and mic by audio (the mic is the master); record
   the offsets.
2. **Pick lines.** Transcribe the mic tracks, choose the best delivery per line across takes, drop
   retakes; cut every pause so the speaker talks over their own pauses. The EDL is the record of
   every choice (`reason`).
3. **Rotate layouts** per beat: speaker full screen / screen on top with the speaker below /
   product full screen with the speaker in a circle. Layout changes land on sentence boundaries.
4. The base cut goes to the preview gate on its own when the user wants to lock it before graphics.
5. **Graphics pass** on the locked base: full-screen takeovers, the base video moving into splits
   and circles, word-synced captions, effects and music.

## Gates and copy

- On a paid deliverable the script is approved copy: on-screen text is checked against it word by
  word before the final gate.
- Brand safety: no competitor names or logos on screen unless the brief allows them.

## Engines

The layout rotation and the speaker in a circle need composition mode (hyperframes). Captions and
stamps: ass. Screen recordings are inserted as clips in the composition.

## Traps

- Screen recordings carry tiny UI text: crop to the one region that carries the beat and check it at
  phone width.
- Sparse keyframes in screen recordings freeze on seek in HyperFrames: re-encode them with
  `-g 30 -keyint_min 30` before placing them.
