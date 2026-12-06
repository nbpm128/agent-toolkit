# Verifying a task

> Read before the first `done` of a session. It says what counts as evidence; `plan.py done` refuses until it is in the Progress Log.

## What counts as evidence

Run the proof command of every acceptance row, in this session, against the code as it now stands. Paste the command and its literal output into the Progress Log, then run `plan.py done`; it writes the status line:

```
#### 2026-09-22
- Did: added `--format` to the shared parser and the JSON writer in `cli/export.py`.
- Review: cli/parser.py, cli/export.py; Critical 0, Important 0, Minor 1; fixed: 1; deferred: none
- Verified:
  - Run: `python -m cli export --format json --out /tmp/out.json`
    Result: exit 0; the file parses as JSON, 12 rows
- Status: in-progress -> done
```

A reader six weeks later can rerun the line and see the same thing.

Not evidence: a summary of an output, a run from an earlier session, a command that would have proved it, a sub-agent's report, a test that was not executed here, and a passing run against code that has changed since. When a proof cannot be run — it needs a machine, a credential or a service you do not have — say so, say what would prove it, and leave the task `in-progress`.

## Before an accept verdict

The same standard, one level up: every requirement in scope needs a proof run here, now, against the current state. A task that was verified three days ago is evidence that it passed three days ago. Rerun it. `plan.py check` must exit 0, and a verdict is NOT ACCEPTED until every row of the scope table says PASS with an output beside it.
