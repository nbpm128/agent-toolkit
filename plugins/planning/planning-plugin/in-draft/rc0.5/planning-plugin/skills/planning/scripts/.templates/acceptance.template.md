---
type: acceptance
plan: {{plan-name}}
scope: {{scope}}
verdict: NOT ACCEPTED   # ACCEPTED | ACCEPTED WITH CONDITIONS | NOT ACCEPTED
updated: {{YYYY-MM-DD}}
drafted: {{YYYY-MM-DD}}   # written by plan.py when it creates this file
---

# Acceptance: {{plan-name}} — {{scope}}

> Whether the requirements in scope are really delivered, judged from commands run in this
> session and nothing else.

## 1. Requirements in scope

| REQ | Delivered by | Proof run here | Verdict |
|---|---|---|---|
| {{REQ-001}} | {{task_001}} | {{command}} | {{PASS/FAIL}} |

[A P3 requirement that no finished task carries may be deferred instead: Delivered by and Proof read —, and Verdict reads DEFERRED — <reason>; user <YYYY-MM-DD> — "<the user's words>".]

## 2. Evidence

[Each command and its literal output, pasted. A summary of an output is not an output. A run
from an earlier session is not evidence for this verdict.]

```
$ {{command}}
{{output}}
```

## 3. Findings

[Everything that did not pass, and what it blocks. `None.` is valid.]

## 4. Verdict

[ACCEPTED only when every requirement in scope has a passing proof run here. ACCEPTED WITH
CONDITIONS names each condition and who owes it. Otherwise NOT ACCEPTED, with the shortest
route to a pass.]

## 5. Final review

[The Review line of the final review, or `Not run — <why>` when it was not required and the user
declined it. Under a required review the verdict waits for a filled `- Review:` line.]

## 6. Decisions confirmed

[Each approved decision of the plan in force and not confirmation: manual, written here by plan.py accept: its Confirmation run in this session — Kind check: the command, its output pasted in section 2; Kind judgement: the user's words — and PASS or FAIL.]

| Decision | Confirmation run here | Kind | Verdict |
|---|---|---|---|

## 7. Deviations and debt

[The - Deviation: and - Debt: lines of the tasks in scope, as - task_NNN: Deviation: <text>, written here by plan.py accept; a line a task gains later is added here.]
