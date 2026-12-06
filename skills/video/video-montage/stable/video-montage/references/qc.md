# Quality control

> Read before acting on a QC report, and before writing qc-report.md for a gate.

`qc.py` measures the rendered file. The manifest it checks against is the edit's intent (the EDL
and the render record), never something derived from the output, which would inherit the bugs QC
exists to catch. A check that could not run is missing coverage and is never a pass.

## Severity and verdict

| Severity | Examples | Effect |
|---|---|---|
| CRITICAL | no audio or video stream, clipping at 0 dBFS, duration > 1 s off | FAIL, never ships |
| HIGH | black frames, a slot that draws nothing in its window, a slot render shorter than its window, a phrase heard twice that the EDL keeps once, wrong output size, duration more than 2 frames off | FAIL until fixed, or until the user explicitly accepts it |
| MEDIUM | dead air, frozen picture, loudness off target, true peak over −1 dBTP, words missing at a cut, a phrase the EDL itself keeps twice | PASS_WITH_WARNINGS: show it at the gate |
| LOW | informational; a check that could not run | never blocks, never auto-fixed |

Exit codes: 0 PASS, 1 PASS_WITH_WARNINGS, 2 FAIL. A gate is offered only after exit 0 or 1.

## Fix loop

`qc.py` → read the report → open the frames → fix → render a new version → `qc.py` again. At
most 3 rounds; then stop and bring the packet to the user. Never loop on LOW or on taste.

Fixes that need no question (each re-measured on the new render):

| Action | Limit |
|---|---|
| move a cut edge | ≤ 500 ms |
| retime a caption to its spoken window | — |
| change a level | ≤ 3 dB |
| extend or trim a slot | ≤ 500 ms |
| remove an exact duplicate range | exact duplicates only |
| add an edge fade at a click | 25-30 ms |

Anything else — restructuring, dropping content, a creative change — goes to the user with the
evidence (frames, 2-3 s sub-clips, numbers).

## Looking

The numbers do not see faces, legibility or style. Before every gate open `qc/vN/sheet.png`
(frames at every cut, every slot's middle, start and end) and, for each finding, the frames around
it. Check: a graphic over a face, text inside the platform UI bands, text unreadable at phone
width (the sheet is 360 px wide on purpose), a slot that should move but holds, a cut that jumps.
For a closer look at a range: `timeline_view.py renders/vN.mp4 <start> <end>`.

## Write-up

Fill `templates/qc-report.md` into `qc/vN/qc-report.md` in the user's language. Every finding
cites a measurement or a frame path. On a revision, the reviewer-notes table has one row per note
with the frame before (from the previous version) and the evidence after (from this one).
"Fixed" without evidence is not a row.

## Optional: a critic

For anything the user will publish (launch, promo, ad), start one sub-agent with the render, the
EDL and any reference, briefed to find problems, not to praise: a verdict, ranked problems with
timecodes and evidence, the five fixes to do first. Its findings join the report as the agent's
judgement, not as measurements.
