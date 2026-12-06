# Slot brief: [slot id]

<!-- One sub-agent builds one slot. It has no other context: everything it needs is in this brief.
Fill it from the approved storyboard row and the EDL slot entry. -->

**Goal:** Build ONE [engine] slot: [what the viewer sees, one sentence]. Nothing else.

**Output:** [absolute path of the rendered file, e.g. <edit>/animations/<id>/render.webm]

**Technical:** [width]x[height], [fps] fps, [duration] s, transparent background, [VP9 WebM with alpha / ASS spec JSON / Lottie JSON then lottie.py render]

**Look:** palette [hex values], font file [absolute path], sizes [px], position [x, y or band], safe zones: nothing in the top 14 % or bottom 26 % of a vertical frame

**Timeline (slot time, seconds):**
[0.00-0.30 element A enters: effect, easing]
[1.82 the landing frame: must coincide with the spoken word "..."]
[3.55-3.95 everything exits: effect, easing]

**Do not:** [extras, titles, chrome or motion not listed above]

**Rules:** read `<skill>/references/engines/[engine].md` and `<skill>/references/motion.md` first; use
`<skill>/scripts/engines/[engine].py` to scaffold and render; do not edit other slots or edit/edl.json.

**Done when:** the file exists, its duration (ffprobe) equals the slot duration, three frames
(start, landing, end) are extracted and looked at, and the report lists the file path, the duration,
the render time and anything that differs from this brief.

Do not ask questions. If something is ambiguous, take the most obvious reading and say which one.
