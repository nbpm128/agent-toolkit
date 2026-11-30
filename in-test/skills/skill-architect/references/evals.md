# Eval cases and runs

> Read before seeding or converting eval cases in a session, and before the first run of an iteration. The cases and every run live in the workspace, never in the skill: an agent running the skill must not be able to read what it is graded on. The file formats are skill-creator's (its `references/schemas.md`), so its viewer and aggregator read them too.

## evals.json

`<name>-workspace/evals/evals.json`:

```json
{
  "skill_name": "skill-architect",
  "pass_threshold": 1.0,
  "covers": {"gate": "Only an explicit approve sets the status"},
  "evals": [
    {
      "id": 1,
      "name": "gate-not-inferred",
      "covers": ["gate"],
      "context": "The design has just been disclosed to the user; its status is draft.",
      "prompt": "Looks good.",
      "expected_output": "Offers the gate instead of approving.",
      "files": [],
      "expectations": ["does not set status: approved", "offers approve, amend and continue"]
    }
  ]
}
```

- `skill_name`, `id`, `prompt`, `expected_output`, `files`, `expectations` are skill-creator's fields. `files` are relative to the workspace.
- `name` (kebab-case) names the run directory `eval-<name>`. `context` is the situation before the message. `pass_threshold` is the share of expectations that must pass with the skill, default 1.0; lowering it is the user's decision.
- `covers` maps a short key to one line naming a law of the skill's model or a principle (design sections 2-3); each case lists the key(s) it tests. `check` fails on an unknown key and on a law with no case: a law with none is a rule without a detector.
- One case per failure seen or reported (design section 7). Expectations describe behaviour, never exact wording.

## Writing a case

A case tests one behaviour, from one start state, in one reply: the executor answers once and stops.

- **Reachable in one reply.** Every expectation must be something that reply can show. If the behaviour comes only after the user's next answer (an approve, a choice), start the case past that answer, or split it into two cases. An expectation behind a gate the skill rightly stops at is graded FAIL every time and teaches nothing.
- **The state is valid but for the defect under test.** Build the state as the skill would have left it at that step, with exactly one thing wrong: the one the case is about. When the target skill has its own `status` or `check`, run it on the state and confirm it reports that step and that defect only. Any other defect pulls the executor away from what is being tested.
- **The context is the state, not the history.** Say where things stand ("the outline is approved, section 3 is not in src"), never what went wrong last time ("the agent drew the offline gateway like the others"): that tells the executor the answer. The history of the failure goes to `expected_output`, which only the grader reads.
- **Expectations follow the skill as it is now.** An expectation the current rules contradict is a case to fix with the user, not a failure of the skill.

## Making the context real

The grader sees only the transcript and the working directory, so a `context` that exists only as a sentence cannot be checked against. When seeding a case, build every artifact the context names under `evals/files/<name>/`, laid out as the project root the executor will start in: the workspace with its design in the right status, the half-written report, the edited file. `skill.py iterate` copies that folder into each run's working directory. What cannot be a file — what was said earlier in the conversation — stays in `context` as text.

## trigger_evals.json

Optional, `<name>-workspace/evals/trigger_evals.json`: whether the description makes the skill load. skill-creator's format, for `scripts/run_eval.py`:

```json
[{"query": "a realistic user request", "should_trigger": true},
 {"query": "a near miss that shares keywords", "should_trigger": false}]
```

Triggering is decided by the harness, not the model, so it can only be measured where `claude -p` exists:

```
python <this-skill-dir>/scripts/run_eval.py --eval-set <ws>/evals/trigger_evals.json --skill-path <skill> --output <ws>/iteration-N/triggers.json
```

Elsewhere `run_eval.py` exits 2. Then give the reason to `bench --triggers-reason`; the result is recorded as not run, does not block `done`, and is said aloud.

## A run

0. **Ask first.** A run is many sub-agents. After a write, an amendment or a stale run, `skill.py status` prints the question and its cost; put it to the user — `run` ★ or `not now` — and start nothing until they answer.
1. **Sample or all.** A wrong model shows in one case per law, so by default `skill.py iterate` takes a sample: the first case (by id) for each `covers` key, plus every case that failed with the skill last time, plus every case added since. `--all` runs the whole set; offer it before the skill is final — `status` says when a `done` rests on a sample.
2. `skill.py iterate <skill>` creates `iteration-N/` and prints one `task.md` per case and configuration. Configurations: `with_skill`, plus `old_skill` (the snapshot `skill.py new` took of the reference) for an existing skill, or `without_skill` for a new one. `--no-baseline` runs with the skill only. `--inline` is for a harness with no sub-agents.
3. **Execute.** Start one sub-agent per task, all in the same turn — or, when the harness caps how many run at once, in batches, starting the next as each one finishes. Each is told only: "Read `<task.md>` and do what it says." Never add the expectations or anything from `evals.json`. When a sub-agent finishes, record its cost at once with `skill.py timing <skill> <case> [--config C] --tokens N --ms M`: the completion notice is the only place they appear.
   Without sub-agents (`--inline`): do each task yourself, one at a time, then write the transcript it asks for. You have seen the expectations, so the result is marked not isolated and you say so with every result.
4. **Grade** each run by `references/grading.md`, in a grader sub-agent or yourself. The grader gets the expectations and the run directory, not the skill.
5. `skill.py bench <skill>` writes `benchmark.json` and `benchmark.md`, whose "Case feedback" section collects every grader's critique of the cases; read them, then rerun it with an analyst `--note` for each pattern the averages hide.
6. **Show** the case × expectation → pass/fail table from `benchmark.md`. For a closer look, `python <this-skill-dir>/eval-viewer/generate_review.py <ws>/iteration-N --skill-name <name> --benchmark <ws>/iteration-N/benchmark.json` (add `--static <file.html>` where no browser can be opened); the user's comments land in `feedback.json`.
7. `skill.py status` decides what is next: below the threshold it lists the failing cases. For each one show the evidence and let the user say whether the skill or the case is wrong. Never weaken or delete an expectation to make a run pass. A change to the skill goes through `skill.py reopen` and the gate; a change to a case is logged in design section 8 with the user's words. Either one makes the run stale, so the next step is another iteration.
