# Genre: general

> Read when the brief's genre is general: a tutorial, interview, montage, travel or event video, or
> anything the other genres do not describe.

Do not assume what kind of video it is. Look at the material, ask the user, then edit.

## Ask from the material

Questions are shaped by what the takes contain, not a fixed checklist: the content type, target
length and aspect, aesthetic or brand direction, pacing feel, must-keep and must-cut moments,
animation and grade preferences, captions. They go into the brief.

## Structures to adapt

| Type | Structure |
|---|---|
| tutorial | intro → setup → steps → gotchas → recap |
| interview | (question → answer → follow-up) repeated |
| travel / event | arrival → highlights → quiet moments → departure |
| documentary | thesis → evidence → counterpoint → conclusion |
| music / performance | intro → verse → chorus → bridge → outro |
| launch / demo | hook → problem → solution → benefit → example → CTA |

Or invent one; name it in the storyboard's Shape section.

## Freedom with limits

Every specific value in this skill (fonts, colours, durations, styles) is an example from one shipped
video. Choose for this material. Split-screen, picture-in-picture, lower thirds, reaction cuts,
speed ramps, freeze frames, J- and L-cuts: build what the material calls for. The fixed part is the
pipeline, the gates and the production rules built into the scripts.

## Grade

Reason about the image, not a preset: look at a frame, decide what is wrong, change one thing, look
again. ASC CDL thinking: slope for highlights, offset for shadows, power for midtones, then
saturation. Never grade hard without checking skin tones. `grade.py --list-presets` has starting
points; the EDL `grade` field takes a preset or a raw ffmpeg filter and is applied per range.

## Interviews

Speaker handoffs want 400-600 ms of air. Faster-whisper does not separate speakers (every word is
`speaker_0`): mark who speaks when in the storyboard from a look at the frames.
