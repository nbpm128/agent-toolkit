# Reviewing a change

> Read before the first review of a session. Fresh eyes on the change before the task closes, at the depth the route asks for. The reviewer's question is not "does this work" — the evidence answers that — but what the change will cost, how it could be abused, and whether it is what the task asked for.

When `review: none` is the route, none of this is owed — the user took that job. When it is `on-request`, do it when the user asks, and when the change touches anything the plan's constraints called out.

## The lenses

The review is split by concern, and each concern gets eyes that did not write the code. Run `plan.py prompt list`: every prompt named `review-*` is a lens. Give each lens to its own sub-agent, with:

- the path of the lens prompt, to read first;
- the changed files, and the task file;
- for `review-conformance`, also the plan's Global Constraints and, when the route has design, `design.md`.

A lens sub-agent reports and does not edit. When sub-agents are not available, read each lens prompt and review once per lens, one after another, and say so in the Review line.

## Fixing and recording

The lenses rank their findings Critical, Important or Minor. Fix Critical and Important before `done`. Minor is fixed or deferred, and deferring one means naming it in the log, not dropping it silently. Record the result as one line in the Progress Log:

```
- Review: <files>; lenses <names>; Critical <n>, Important <n>, Minor <n>; fixed: <what>; deferred: <what>
```

Zero findings is a real result and is written the same way. A review that always finds something is performing, not reading.
