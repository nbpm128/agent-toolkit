# Genre: hooks

> Read when the brief's genre is hooks: either one long recording holding many hooks to split into
> standalone videos, or one approved body to combine with many hooks (an A/B batch).

## Splitting one long recording

- One EDL per hook. Each hook is its own montage output; keep them in one edit folder and name the
  renders by hook (`hook-07-free-episodes`) at delivery.
- Remove dead air, stumbles, aborted takes and repeats; never shorten what was said to hit a length.
  If a hook runs long because its setup is long, ship it long and say so.
- **Transcribe the render, not only the source.** Whisper smooths a repeated take into one clean
  line in the source transcript; the repeat shows up immediately in a transcript of the cut. QC's
  seam windows do this; read every hook's seams.
- Composite recordings (a prompt typed, an AI video playing, a reaction): find where the played
  video restarts and mute its loop tails; keep the speaker's mic as the voice.

## One body × many hooks

- The approved body must stay bit-identical: join the hook and the body without re-encoding the
  body (encode each hook to the body's exact codec, size, frame rate, pixel format and audio
  layout, then concat with stream copy).
- Match each hook's loudness to the body so the seam does not jump; measure both sides of the seam.
- Verify the joined files in a second, different decoder, not only ffmpeg: a join can play in ffmpeg
  and freeze in another player when codec parameters differ. On Windows and Linux, play the seam
  in a browser (an HTML page with `<video>`) and look at the frames after it.

## Naming

More than two deliverables: name every file by what varies (`<subject>-<hook>-<treatment>.mp4`), and
check a label against the content before baking it into many filenames.
