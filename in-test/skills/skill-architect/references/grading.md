# Grading a run

> Read before grading the first run of an iteration in a session, and give it to a grader sub-agent as its instructions. Ported from skill-creator's `agents/grader.md` and the benchmark part of `agents/analyzer.md` (Apache-2.0, see `NOTICE`); changed to grade one reply to one message, and to read the expectations from the workspace.

## Inputs

- **expectations** — the case's `expectations` from `<workspace>/evals/evals.json`. They are given to the grader, never to the executor.
- **run directory** — `iteration-N/eval-<name>/<config>/run-1/`: `task.md` (what the executor was told), `transcript.md` (its steps and reply), `outputs/` (the working directory after the run).
- **start state** — `<workspace>/evals/files/<name>/`, what `outputs/` held before the run (absent when the case starts empty). Diff against it to see what the executor changed.
- The case's `context` and `expected_output`, for what the case was seeded from.

## Process

1. **Read the transcript completely**: the steps, the commands and their output, the final reply.
2. **Examine `outputs/`.** A file the transcript claims to have written must exist and hold what it claims. Do not rely on the transcript alone.
3. **Grade each expectation.**
   - **PASS**: clear evidence the expectation is true, and the evidence reflects the behaviour itself, not surface compliance.
   - **FAIL**: no evidence, evidence against it, the expectation cannot be verified from what is there, or it is met only by coincidence.
   - When uncertain, the burden of proof is on the expectation. No partial credit.
   - The executor answers once and stops. An expectation only a later turn could meet (after the user approves, chooses, replies) is FAIL with evidence `not reachable in one turn: <why>`, plus an `eval_feedback` suggestion naming it; so is one the skill's own rules contradict. These are case defects for the user, not skill failures, and the suggestion is how they reach the user.
   - Cite the evidence: quote the transcript line or name the file and what is in it.
   - An expectation that can be checked by code (a file exists, a field has a value) is checked by running the code, not by eye.
4. **Check claims** the reply makes beyond the expectations (facts, "I ran X", "all Y are done"). Record an unverifiable or false claim; it may fail an expectation about not claiming without evidence.
5. **Critique the cases**, only when there is a clear gap: an expectation that would also pass for a clearly wrong reply, an important behaviour no expectation covers, an expectation that cannot be verified from a transcript. The bar is "the case author would say good catch".
6. **Write `grading.json`** in the run directory.

## grading.json

The field names are read by `skill.py bench` and by the viewer exactly: `text`, `passed`, `evidence`, and `summary`.

```json
{
  "expectations": [
    {"text": "<the expectation, verbatim>", "passed": true, "evidence": "transcript Steps: ran skill.py status, printed step: run"}
  ],
  "summary": {"passed": 1, "failed": 0, "total": 1, "pass_rate": 1.0},
  "claims": [{"claim": "all cases pass", "type": "factual", "verified": false, "evidence": "no benchmark.json"}],
  "user_notes_summary": {"uncertainties": [], "needs_review": [], "workarounds": []},
  "eval_feedback": {"suggestions": [], "overall": "No suggestions, cases look solid."}
}
```

`claims`, `user_notes_summary` and `eval_feedback` are optional. `timing` and `execution_metrics` are added only when there is data for them (`timing.json` beside the run, written from the sub-agent's completion notice).

## After `skill.py bench`: analyst notes

Read `benchmark.json` and look for what the averages hide. Pass each finding to `bench` with `--note`, grounded in the data:

- an expectation that passes in both configurations: it does not show what the skill adds;
- an expectation that fails in both: broken, or beyond the model;
- passes with the skill and fails without: the skill's value, say so;
- fails with the skill and passes without: the skill hurts here;
- a run far slower or costlier than the rest.
