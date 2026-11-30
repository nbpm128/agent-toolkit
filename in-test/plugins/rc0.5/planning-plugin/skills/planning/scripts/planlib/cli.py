"""The command line. Exit codes: 0 done, 1 problems found (check), 2 refused or bad arguments.

Every command that changes state ends with a `next:` line: where work continues, computed from
the top plan down, and the command that continues it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import agents, names
from .checks import Checker, branch_problems
from .drafts import Drafts
from .model import Plan, Refused, display
from .prompts import PromptLibrary
from .state import Handoff, Locator, ReadyReport, task_counts
from .stats import Stats
from .transitions import Approvals, Transitions, archive

# --------------------------------------------------------------------------- step help

STEP_HELP = {
    "flow": """\
The route: research -> spec -> design -> conventions -> plan -> tasks. policy.md `steps` may
leave out any step after research, never change the order; design, spec and conventions are in
the route only when policy.md names them.

  research     plan.py new <name> -> fill research.md and policy.md -> disclose -> gate -> plan.py approve <plan-dir> research
  spec         plan.py spec <plan-dir> <capability> -> fill spec/<capability>/spec.md -> disclose -> gate -> plan.py approve <plan-dir> spec/<capability>, one capability at a time
  design       plan.py design <plan-dir> <slug> -> fill design/NNN-<slug>.md -> disclose -> gate -> plan.py approve <plan-dir> design/NNN-<slug>, one decision at a time
  conventions  plan.py conventions <plan-dir> <area> -> fill conventions/<area>.md -> disclose -> gate -> plan.py approve <plan-dir> conventions/<area>, one file at a time
  plan         plan.py plan <plan-dir> -> fill plan.md -> disclose -> gate -> plan.py approve <plan-dir> plan
  tasks        plan.py ready -> elaborate -> plan.py task -> fill task.md -> plan.py handoff
  run          plan.py start -> the work -> proof in the Progress Log -> [plan.py review -> reviewers] -> plan.py done
  accept       plan.py accept <plan-dir> [scope] -> run each proof here -> final review -> write the verdict
A file made from the plan (a report, an export, a summary) goes in <plan-dir>/out/; plan.py check reports any other file beside the plan documents.

plan.py help <step> says what to do in that step; plan.py help route, every setting of the
route and when to choose it; <skill-dir>/../planning-research/references/interview.md, how to ask the user
(<skill-dir> is the folder that holds the planning skill's SKILL.md).
Every command that changes state ends with `next:`. Prompts for work outside the flow: plan.py prompt list.""",
    "research": """\
Research — what is true, and the route. Nothing outside plans/ is created, changed or deleted.

1. plan.py new <name> (a plan for a task: plan.py new <name> --in <task-folder>). The name is
   kebab-case, 2-4 words.
2. Follow the planning-research skill, <skill-dir>/../planning-research/SKILL.md (<skill-dir> is the folder
   that holds the planning skill's SKILL.md): read what the request touches,
   interview in rounds in the format of its references/interview.md (question 1 is the goal
   itself, your draft as ★), and weigh two or three approaches, the recommended one first.
   What a conversation earlier in this session already settled is carried over, not asked
   again.
3. Record its result in research.md — the facts with their sources, the decisions, and what
   is open — each in its section: the bracketed text in each section says what goes there.
4. First ask which cost profile the route starts from — economical, balanced or thorough (plan.py
   help route) — and fill the route from it; the user may change any row, and **Why this route:**
   names the profile.
   Propose the route in policy.md — plan.steps, plan.review.mode and plan.review.reviewers
   (plan.py reviewers lists them), plan.cold-read.mode, plan.executor.agent (plan.py executors
   lists them), the model of each kind of subagent (plan.researcher.model, plan.executor.model,
   plan.review.model, plan.cold-read.model; inherit keeps the client's default) when the route
   will dispatch one, and `**Why this route:**` whenever
   the route differs from the template (steps beyond research, or review or cold-read not
   none). A route without tasks keeps cold-read none and review on-request or none.
   Recommend the route that fits this plan, each setting with its reason. plan.executor.agent
   stays main — you carry the tasks out — unless handing them off pays, for example many
   mechanical tasks a cheaper model can carry; then propose planning-executor or another
   executor plan.py executors lists.
   Add `design` when how the thing is built deserves its own review before any task: new
   components, a changed boundary or contract, a data flow that crosses services. Add `conventions`
   when the output must follow agreed rules: its structure, naming, shared patterns, public
   interfaces, formats.
5. Disclose: every open unknown and what it blocks, every call made without asking (`None.`
   for an empty list), and the route exactly as it will be written into policy.md, as one
   table with a reason in each row:
     | Setting | Value | Why |
     |---|---|---|
     | plan.steps | [research, plan, tasks] | <why> |
     | plan.review.mode | <mode> | <why> |
     | plan.review.reviewers | [<ids>] | <why these> |
     | plan.cold-read.mode | <mode> | <why> |
     | plan.test-first.mode | <mode> | <why> |
     | plan.executor.agent | <id> | <why> |
     | plan.researcher.model | <model or inherit> | <why> |
     | plan.executor.model | <model or inherit> | <why> |
     | plan.review.model | <model or inherit> | <why> |
     | plan.cold-read.model | <model or inherit> | <why> |
   The user changes any row with amend. On help: show the output of plan.py help route,
   then offer the gate again. approve settles the route with research.md.
6. Offer the gate (SKILL.md, "The gates"). On the user's word `approve`:
   plan.py approve <plan-dir> research

A route of [research] is finished at the approved research.md.""",
    "route": """\
Route — the settings policy.md holds, every value each can take, and when to choose it. The
route is proposed at the research gate as one table (Setting | Value | Why) and settled by
approve.

policy.md holds the route in a group `plan:`, each setting a block two spaces in (`review:`
with `mode:` below it); the paths below are written from `plan`.

plan.steps — the documents the plan goes through, in this fixed order; any step after research may
be left out:
  research     what is true, and the requirements REQ-NNN; always first
  spec         one folder per capability in spec/: when the behaviour of the output must be agreed
               and proven first — requirements, each with scenarios, in the OpenSpec grammar
  design       one file per decision in design/: when how it is built deserves a review before
               any task — new components, a changed boundary or contract, a data flow across
               services
  conventions  one file per area in conventions/: when the output must follow agreed rules —
               structure, naming, shared patterns, public interfaces, formats
  plan         plan.md, the ordered task list: when there is more than one task
  tasks        task folders, written and run one at a time
  Typical: [research] a discussion that ends in findings; [research, tasks] one or two small
  tasks; [research, plan, tasks] most work; [research, spec, plan, tasks] a change whose
  behaviour is agreed before it is built; [research, design, plan, tasks] a change of
  structure; [research, design, conventions, plan, tasks] a larger build whose output must stay
  consistent.

plan.review.mode — when the reviewers look at a finished task:
  required    every task, before done
  on-request  when the user asks, or the task carries an obvious risk
  none        never
  Without tasks in steps, required is refused; on-request then means that a plan document the
  user names goes to the reviewers before its gate.

plan.review.reviewers — the review agents a review runs, from the list below. One whose id holds `spec`
  needs a spec or conventions step; plan.py check reports it on a route with neither.

plan.cold-read.mode — when the planning-task-cold-reader agent reads a written task as its executor will:
  required    after every write and amend of a task
  on-request  when the user asks, or the task carries an obvious risk
  none        never
  Without tasks in steps, only none is allowed.

plan.executor.agent — who carries a task out: main (the default) — the agent that holds the
  plan, itself; or an executor from the list below, to which the task is handed — propose one
  only where handing off pays, for example many mechanical tasks a cheaper model can carry. A
  task may name its own in executor.agent.

plan.researcher.model, plan.executor.model, plan.review.model, plan.cold-read.model — the model
  each kind of subagent runs on: the researcher; the task's executor; every review agent; both cold readers. plan.executor.model has no effect while the executor is main. inherit (the
  default) keeps the client's own; a name is passed when the client lets you choose one. They are not
  part of the stamped route: change one at any time, with no reopen.

Cost profiles — the route's start at the research gate; every row can be changed:
  setting            economical   balanced    thorough
  review.mode        on-request   required    required
  cold-read.mode     none         on-request  required
  researcher.model   fast         standard    strongest
  executor.model     fast         standard    standard
  review.model       standard     standard    strongest
  cold-read.model    fast         standard    standard
A tier (fast, standard, strongest) is written into policy.md as a model name of the client,
chosen at the gate. Cost is said only relative to the other options — more or fewer agent
runs, a higher or lower tier — never as an amount of money.

plan.test-first.mode — whether a task writes its tests before the change:
  required    every task: each check Proof names a test, the first step writes the tests, and
              done waits for a - Before: entry giving each check criterion as
              fails — <output tail> or guard — <why>
  on-request  the user asks for a task, or you propose it in one line for a risky one; the task
              then gets test-first: / mode: required
  none        never (the default)
  The prompt: plan.py prompt show test-first.

council.roles, council.rounds, council.model — the planning council: its roles (each a
  council-<role> agent, or a stance written into the brief), the rounds before a split goes to
  the user, and the roles' model. Default [architect, skeptic, implementer], 3, inherit. Not part
  of the stamped route. A task's own `council:` group overrides them for that task's council.

council.steps.<step> — research, spec, design, conventions, plan, tasks, review, accept: who
  decides that step's decisions. manual (the default): the user. auto: the council, through the
  planning-council skill; planning alone asks the user at every step. The long form
  {mode: auto, roles: [...], rounds: N} gives that step's council its own roles and rounds.
  auto only for a step the route takes; review and accept need tasks. A task may set
  council.steps.tasks or council.steps.review to manual, and nothing else.

council.stops — where an auto step still stops for the user:
  disagreed        the roles still disagree after the council's last round
  gaps             a gap — something the executor would have to make up — is left open
  change-proposal  a change is proposed
  judgement        a judgement criterion needs its verdict
  blocked          a task is blocked, or fails three times
  critical         a review reports a Critical finding
Default [disagreed, gaps, change-proposal, judgement, blocked]. Two stops hold always and are
never listed: a go-ahead step (plan.py help run lists them), and the plan's goal.
No majority after the last round stops always. Each step's mode and the stops are part of the
stamped route; changing them after the gate needs plan.py reopen <plan-dir> research.

A task overrides a setting for itself at the same path without `plan.` in its frontmatter —
executor.agent, executor.model, review.mode, review.reviewers, review.model, cold-read.mode,
cold-read.model — written as a block (`review:` with `mode: required` below it, two spaces in).

**Why this route:** — one line: why these steps and checks.

A new plan starts from these defaults:
plan.steps [research], plan.review.mode none, plan.review.reviewers [], plan.cold-read.mode none,
plan.executor.agent main, every model inherit. The route proposed at the gate
replaces them.

Changing the route after the gate: plan.py reopen <plan-dir> research --reason "…" (a
Reopened row goes into the Revision Log of research.md), edit policy.md, disclose the new
route as the table with a reason in each row, and approve research again. approve research
stamps the route in policy.md (route-sha256); while research.md is approved, plan.py check
refuses a route that no longer matches it.""",
    "spec": """\
Spec — what the output does, observable from outside: one capability per folder,
spec/<capability>/spec.md, approved before design and the task list. Nothing outside plans/ is
created, changed or deleted.

1. plan.py spec <plan-dir> <capability>, one per capability; a capability may be a path,
   identity/user-auth. Read references/writing-spec-files.md before the first spec file of a plan.
2. Fill spec/<capability>/spec.md in the OpenSpec grammar: ## Purpose (what the capability is
   for), then ## ADDED Requirements, each ### Requirement: <name> with one sentence holding SHALL
   or MUST, a line **Priority**: P1, P2 or P3, and at least one #### Scenario: <name> with
   - **WHEN** and - **THEN** steps. A spec file holds ## ADDED Requirements only: a MODIFIED,
   REMOVED or RENAMED entry is a finding, because a requirement changes in place. To change an
   approved one: plan.py reopen <plan-dir> spec/<capability> --reason "…", edit the requirement
   itself, and approve it again. record.md beside it is written by plan.py: leave it alone.
   plan.py check and approve name each rule of openspec validate --strict 2.2.0 the file breaks,
   and approve refuses it until none is left.
3. Disclose, then offer the gate for that capability (SKILL.md, "The gates"). On the user's word
   `approve`:
   plan.py approve <plan-dir> spec/<capability>
4. A draft spec file holds design, conventions, the task list and every task until it is
   approved.

An approved document that has to change — a fact found later, or the user's change — is reopened
first: plan.py reopen <plan-dir> spec/<capability> --reason "…"; then changed, announced as
`Revising:`, disclosed and put to the gate again.""",
    "design": """\
Design — how it is built, one decision per file, each approved before any task. Nothing outside
plans/ is created, changed or deleted.

1. Read references/writing-design.md before the first design decision of a plan. One decision
   per file: plan.py design <plan-dir> <slug> creates design/NNN-<slug>.md, the
   slug kebab-case, 2-4 words on what the decision is about; the title names the decision
   itself, not its topic. --light makes the light variant, for a choice with one real option:
   context, decision, consequences, confirmation, requirements; the full one also weighs two or
   three options.
2. Read the material research.md points at, and any prompt that applies (plan.py prompt list).
3. Fill every section — in the full variant summary, context, drivers, options weighed,
   decision, assumptions, consequences, confirmation and requirements; in the light one context,
   decision, consequences, confirmation and requirements. The bracketed text in each says what
   goes there; a section the decision does not need holds `None.` and the reason.
4. Name in its Requirements section — section 9 in the full variant, section 5 in the light
   one — the REQ ids of research.md the decision serves; on a route with spec, the spec
   requirement ids <capability>#<requirement name>, one per line. Without spec, the design step
   is passed when every REQ is named in at least one approved decision.
5. Disclose, then offer the gate for that decision (SKILL.md, "The gates"). On the user's word
   `approve`:
   plan.py approve <plan-dir> design/NNN-<slug>
6. A decision added later, after plan.md or tasks exist, sends the plan back to the design step
   until it is approved.

An approved document that has to change — a fact found later, or the user's change — is reopened
first: plan.py reopen <plan-dir> design/NNN-<slug> --reason "…"; then changed, announced as
`Revising:`, disclosed and put to the gate again. A changed choice is not a reopen: it is a new
decision that replaces the old one (supersedes), plan.py design <plan-dir> <slug> --supersedes NNN;
when it is approved the old one is marked superseded and keeps its approved text.
On the user's word, a draft decision turned down is marked rejected: plan.py reject <plan-dir>
design/NNN-<slug> --reason "…"; an approved one no longer in force, with nothing to replace it,
deprecated: plan.py deprecate <plan-dir> design/NNN-<slug> --reason "…". Either keeps its text,
and no task names it any more. The status rejected is not the Rejected row of a reopen that
changed nothing.
A decision's governs: lists the paths and globs of the output it governs, relative to the
repository; an entry covers the path, everything below it, and what it matches as a glob.
plan.py check and start warn when an unfinished task's Files touch such a path of an approved
decision its design: does not name; a Decision log line design/NNN not needed: <reason> lifts it.
A decision's confirmation: is rerun (the default: accept runs its Confirmation again and needs
a PASS in section 6 of the verdict file) or manual (accept lists it as not rerun; the
Confirmation says why it cannot be run again).
design/log.md lists every decision with its status, links, REQs and date; plan.py rewrites it,
it is never edited by hand. A task names the decisions it rests on in its design: field; the
handoff gives the executor their text.""",
    "conventions": """\
Conventions — the agreed rules of the work's output, one file per area, approved before the task
list. Nothing outside plans/ is created, changed or deleted.

1. Read references/writing-conventions.md before the first conventions file of a plan.
   plan.py conventions <plan-dir> <area>, one file per area the work needs: its structure, naming,
   shared patterns, public interfaces, formats, commands (every command the work runs, in full
   with its flags), testing (the framework, where tests live, which level covers what).
2. Fill conventions/<area>.md: scope; rules, one row each with # | Rule | Tier | Example | Why; left to
   the builder; artifacts. Tier is always (followed every time, with no question), ask-first
   (the builder stops before the action and the user decides) or never (not done, whatever a
   task says). The example is taken from the project with its file:line when the project has
   one. Left to the builder lists the choices a builder makes alone, so nobody proposes a spec
   change for them. Schemas, samples and diagrams go in conventions/<area>/ beside it. plan.py check
   and approve report a rule with another tier or no example.
3. Disclose, name the file's path and ask the user to read the file itself, then offer the gate
   for that file (SKILL.md, "The gates"). On the user's word `approve`:
   plan.py approve <plan-dir> conventions/<area>
4. A task names the conventions files it follows in its `conventions:` field: conventions: [conventions/<area>.md]
   (approve and reopen take conventions/<area>, without .md). Once plan.md exists (on a route
   without plan, once the first task folder does), a reopened or new conventions file holds only
   the tasks that name it; before that, the whole plan waits at the conventions gate.

A case no approved conventions file covers is a change proposal: plan.py reopen <plan-dir>
conventions/<area> --reason "what to add, why, which task needs it". It names the tasks that wait
and the finished tasks the change may affect. accept: change the file, then plan.py approve
<plan-dir> conventions/<area> — it logs Accepted and proposes a plan.py add for each affected
finished task. reject: plan.py approve <plan-dir> conventions/<area> without a change — it logs
Rejected.

When the plan is finished, its conventions files can be promoted: merge them into one project
conventions file at a path the user picks (for example docs/conventions.md). A later plan's
conventions step starts from that file — look for it in the project or ask the user where it is; in a
project without one, from the researcher agent's conventions mode: rules by concern, each with
its number of places and file:line, and Divergent patterns, each a required question with ★ on
the approach found in more places, the approach not chosen written as a never rule; with no
output yet, from the language's or framework's standard per area, proposed as ★. plan.py runs
neither step.

An approved document that has to change — a fact found later, or the user's change — is reopened
first: plan.py reopen <plan-dir> conventions/<area> --reason "…"; then changed, announced as `Revising:`,
disclosed and put to the gate again.""",
    "plan": """\
Plan — the ordered task list. Nothing outside plans/ is created, changed or deleted.

1. plan.py plan <plan-dir>
2. Fill plan.md: the bracketed text in each section says what goes there. Every REQ in
   research.md is carried by at least one row of the Task List. With design in the route, the
   rows follow its decisions. When tests should come before the work and the work is large, you
   may propose a pair of rows — one task writes the tests, the next makes them pass and depends
   on it; only on the user's yes, the test task gets tests-for: <the implementation task's id>,
   and the test task's proofs show each test failing for the reason it names.
3. Disclose, with a REQ coverage table — | REQ | plan rows | the part each carries | gap | — one
   row per REQ of research.md, then offer the gate (SKILL.md, "The gates"). On the user's word
   `approve`:
   plan.py approve <plan-dir> plan

Approving the plan authorises the task list, not the tasks.""",
    "tasks": """\
Tasks — elaborated and written one at a time, before they run.

1. plan.py ready <plan-dir>: what can run now, what waits and on what, what is not written. Say
   which go first by their dependencies; where none constrain the order, the user picks.
2. Read references/writing-tasks.md before the first task of a session.
3. Elaborate: interview what is open, then give the entry of references/writing-tasks.md in its
   order — the implementation preview, the review, the acceptance criteria with their proving
   commands — and offer the task decision (SKILL.md, "Tasks").
   When the task's test-first.mode (else the policy's) is required, each check Proof names the
   test that proves it and Instructions step 1 writes those tests; under on-request, propose it
   in one line for a risky task, and on the user's yes write test-first: / mode: required.
4. write: plan.py task <plan-dir> <slug> --row task_NNN
   (a route without plan: --satisfies <requirement> [--depends-on task_NNN]; a requirement is
   REQ-NNN, or <capability>#<name> on a route with spec, quoted when it holds a space)
   Fill task.md. Name in its frontmatter the conventions files it follows
   (conventions: [conventions/<area>.md], or [] for none; a conventions route writes conventions: pending until you do)
   and the design decisions it rests on (design: [NNN-<slug>]); plan.py handoff gives their
   text to the executor.
   When the task's cold-read.mode (else the policy's) is required, or under
   on-request the user asks or the task carries an obvious risk, give the plan.py handoff
   <plan-dir> task_NNN output, and nothing else, to the planning-task-cold-reader agent:
   sort everything it lists — already answered, my call (a default: row in the Decision log),
   yours (one round of questions) — and give the counts in one line (references/reader-findings.md).
5. split -> tasks: plan.py split <plan-dir> task_N <slug>=REQ-NNN[,REQ-NNN] <slug>=...; the
   task stays as a meta task over its parts task_N.1, task_N.2…, done when they are; a task naming
   task_N waits for every part. The parts are elaborated and run as ordinary tasks; elaborate
   the first part. split writes the first part's folder only; each other part stays a row until
   its turn, plan.py task <plan-dir> <slug> --row task_N.2. split -> plan: write the task, then
   plan.py new <name> --in <task-folder>, and research starts in that plan.
6. drop: plan.py drop <plan-dir> task_NNN
7. When the task's executor.agent (else the policy's) is main, you carry it out yourself.
   Otherwise, handing a task to another agent: give the executor plan.py handoff names (the task's
   executor.agent, else the policy's; plan.py executors lists them) the plan.py handoff output and
   the path of each prompt that applies to the work, if any (plan.py prompt list).""",
    "run": """\
Run — the only step that touches the repository.

1. plan.py start <plan-dir> task_NNN — it refuses while a dependency is unfinished, a conventions file
   the task names is not approved, or the check fails.
2. Do what the task file says, yourself when its executor is main, else through the executor
   plan.py handoff names; its report is not evidence, step 5 runs here. Go-ahead steps get the user's go-ahead at the moment they happen, never from a plan:
   {go-ahead steps}
   A run ends in one outcome, each with its next step:
     done                the proofs, the review when it is required, plan.py done
     done-with-concerns  the concerns go to the user in the report and the Outcome; then as done
     needs-input         sort the list as in references/reader-findings.md; the user's items go to
                         the user; hand off again with the answers in the file
     change-proposal     Change proposals: plan.py block, then plan.py reopen <plan-dir> <doc>
     go-ahead            a go-ahead step waits for the user's go-ahead at that moment
     blocked             plan.py block; it starts again only after it changed
   Report the run in the chat in at most 15 lines: the outcome, what changed, and each proof as
   its command, exit code and the last lines of its output. Add to the Progress Log
   - Outcome: <outcome> — <summary>; by <executor-id | main>. done waits for an Outcome of done
   or done-with-concerns since the last start; a task back from review needs a new one, as its
   Verified starts over.
3. Before writing anything outside plans/, see plan.py prompt list for a prompt that applies.
4. Read references/verify.md before the first done of a session.
5. Run every acceptance proof here; paste each command and its literal output under
   `- Verified:` in the Progress Log. For a judgement criterion, add under it
   judgement <#>: <reviewer-id> — "<verdict>"; user <YYYY-MM-DD> — "<the user's words>"
   A proof that fails: - Failed: <#> — <output tail>; cause: <one sentence>; evidence: <file:line>,
   written before any change, one change per attempt (references/verify.md). Do not change the
   Acceptance section once the task has started: done refuses it.
6. When the task's review is required (`review.mode` in task.md, else in policy.md): plan.py review
   <plan-dir> task_NNN — it writes `- Review set:` with the reviewers of the task. Run each of them
   (references/review.md before the first review of a session) and add the `- Review:` line that
   names each one in `agents …`. When they have reported, show the findings and offer fix or record
   (references/review.md): fix — plan.py start; whoever ran the task fixes (an executor gets the
   handoff and the findings word for word); Verified again; a new review only on the user's word,
   covering only the fix unless the user says full; from the third round plan.py review says the
   loop is not converging — offer record ★, split or reopen; record — the findings not fixed go
   into the Review line as deferred by the user.
7. plan.py done <plan-dir> task_NNN — from in-review, or from in-progress when no review is
   required. It refuses until Verified (and Review) are filled, the dependencies are finished, the
   conventions files the task names are approved, the task's Files hold on the disk and the check passes,
   and then writes the status line itself. It sees that the lines are filled, not that the commands
   ran in this session: that part is yours.
   Stuck on something outside the task: plan.py block <plan-dir> task_NNN --reason "...".
   A blocked task starts again only after it changed: the task file, its executor.model, or a split.
   When you raise its executor.model, add - Model: <old> -> <new> — <why>; plan.py stats counts them.
A part of the result that departs from the task goes into the Progress Log as
- Deviation: <what and why>; work left to pay back later as - Debt: <what>. status and accept
collect both.
A fact found here that changes an approved document: plan.py block the task, then plan.py reopen that document.""",
    "accept": """\
Accept — whether the requirements in scope are really delivered. Asked for, never required.

1. Read references/verify.md before the first accept of a session.
   plan.py accept <plan-dir> [all | task_001 | task_001-task_003]
2. Run each requirement's proof in this session, against the output as it stands, and paste each
   command with its output in section 2. A P3 requirement no finished task carries may be
   deferred instead, on the user's word: its row reads DEFERRED — <reason>; user <YYYY-MM-DD> —
   "<the user's words>". Then section 6: run here the Confirmation of each decision accept
   listed and paste it in section 2 — Kind check, the command and its output; Kind judgement,
   the user's words. Section 7 holds the Deviation and Debt lines of the tasks in scope; add any
   written since.
3. Offer the final review in one line; it runs on the user's word, and always when review.mode
   is required. plan.py final-review <plan-dir> <scope> prints what the reviewers read and who
   they are; run each on the model it names. Show the findings and offer fix or record
   (references/review.md): fix — each picked finding becomes a row, plan.py add <plan-dir>
   fix-<slug> --satisfies REQ-NNN, run as a task; record — deferred by the user. Write the Review
   line into ## 5. Final review:
   - Review: final; agents <ids>; Critical <n>, Important <n>, Minor <n>; fixed: <task ids>; deferred: <what>
4. Write the verdict. It stays NOT ACCEPTED until every row of sections 1 and 6 passes with its
   output beside it, and plan.py check exits 0 — under a required review, also a filled Review
   line in section 5.
5. When the whole plan is ACCEPTED or ACCEPTED WITH CONDITIONS and plan.py check passes, offer
   the archive in one line; on the user's word: plan.py archive <plan-dir> — it moves the plan to
   plans/archive/YYYY-MM-DD-<name>/.""",
}
STEP_HELP["run"] = STEP_HELP["run"].replace("{go-ahead steps}", names.go_ahead_text(indent="   ", width=97))


# --------------------------------------------------------------------------- output


def emit(lines: list[str]) -> None:
    for line in lines:
        print(line)


def emit_next(plan_dir: Path) -> None:
    print(Locator.next_line(plan_dir))


# --------------------------------------------------------------------------- commands


def cmd_new(args) -> int:
    plan_dir, lines = Drafts().new_plan(args.name, args.root, args.in_task, args.title)
    emit(lines)
    emit_next(plan_dir)
    return 0


def cmd_design(args) -> int:
    emit(Drafts().design_doc(Plan(args.plan_dir), args.slug, args.title, args.supersedes, args.light))
    emit_next(args.plan_dir)
    return 0


def cmd_spec(args) -> int:
    emit(Drafts().spec_doc(Plan(args.plan_dir), args.capability, args.title))
    emit_next(args.plan_dir)
    return 0


def cmd_conventions(args) -> int:
    emit(Drafts().conventions_doc(Plan(args.plan_dir), args.area, args.title))
    emit_next(args.plan_dir)
    return 0


def cmd_plan(args) -> int:
    emit(Drafts().plan_doc(Plan(args.plan_dir), args.title))
    emit_next(args.plan_dir)
    return 0


def cmd_task(args) -> int:
    emit(Drafts().task(Plan(args.plan_dir), args.slug, args.row, args.satisfies, args.depends_on))
    emit_next(args.plan_dir)
    return 0


def cmd_split(args) -> int:
    emit(Drafts().split(Plan(args.plan_dir), args.task, args.parts))
    emit_next(args.plan_dir)
    return 0


def cmd_add(args) -> int:
    emit(Drafts().add(Plan(args.plan_dir), args.slug, args.satisfies or [], args.depends_on or [], args.reason))
    emit_next(args.plan_dir)
    return 0


def cmd_accept(args) -> int:
    emit(Drafts().acceptance(Plan(args.plan_dir), args.scope))
    emit_next(args.plan_dir)
    return 0


def cmd_archive(args) -> int:
    emit(archive(Plan(args.plan_dir)))
    return 0


def cmd_final_review(args) -> int:
    """What the final review of an accept scope reads: the finished tasks, the union of their
    Files, their IF criteria and their Review lines; and who reviews, on which model."""
    if not names.ACCEPT_SCOPE_RE.match(args.scope):
        raise Refused(f"scope must be `all`, `task_001` or `task_001-task_003`: {args.scope!r}")
    plan = Plan(args.plan_dir)
    tasks = plan.scope_tasks(args.scope)
    done = [t for t in tasks if t.status == "done"]
    out = [f"final review: {args.scope} — {len(done)} finished task(s)"]
    out += [f"left out: {t.short} ({t.status}) — the final review reads finished tasks only" for t in tasks if t.status != "done"]
    files: dict[str, tuple[str, list[str]]] = {}
    for t in done:
        for f in t.files():
            path = Path(f.path).as_posix()
            _, owners = files.get(path, ("", []))
            files[path] = (f.action, owners + [t.short])
    out.append("files:")
    out += [f"  {path} — {action} ({', '.join(owners)})" for path, (action, owners) in files.items()] or ["  None."]
    out.append("IF criteria:")
    out += [f"  {t.short} #{n}: {text}" for t in done for n, text in t.failure_rows()] or ["  None."]
    out.append("reviews:")
    for t in done:
        reviews = t.entries("Review")
        out.append(f"  {t.short}: {reviews[-1] if reviews else 'none'}")
    model = plan.models.get("review", names.DEFAULT_MODEL)
    on = "" if model == names.DEFAULT_MODEL else f" on model {model}"
    who = ", ".join(plan.final_reviewers()) or "no review agent found — review by the concerns in references/review.md"
    out.append(f"run: {who}{on}, each with this output; the Review line goes into ## {names.ACCEPT_REVIEW_SECTION} of acceptance-{args.scope}.md")
    emit(out)
    return 0


def cmd_stats(args) -> int:
    emit(Stats(Plan(args.plan_dir)).lines())
    return 0


def cmd_approve(args) -> int:
    emit(Approvals(Plan(args.plan_dir)).approve(args.document))
    emit_next(args.plan_dir)
    return 0


def cmd_reopen(args) -> int:
    emit(Approvals(Plan(args.plan_dir)).reopen(args.document, args.reason))
    return 0


def cmd_reject(args) -> int:
    emit(Approvals(Plan(args.plan_dir)).reject(args.document, args.reason))
    emit_next(args.plan_dir)
    return 0


def cmd_deprecate(args) -> int:
    emit(Approvals(Plan(args.plan_dir)).deprecate(args.document, args.reason))
    emit_next(args.plan_dir)
    return 0


def cmd_start(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).start(args.task))
    emit_next(args.plan_dir)
    return 0


def cmd_block(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).block(args.task, args.reason))
    emit_next(args.plan_dir)
    return 0


def cmd_done(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).done(args.task))
    emit_next(args.plan_dir)
    return 0


def cmd_review(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).review(args.task))
    emit_next(args.plan_dir)
    return 0


def cmd_drop(args) -> int:
    emit(Transitions(Plan(args.plan_dir)).drop(args.task))
    emit_next(args.plan_dir)
    return 0


def cmd_status(args) -> int:
    trail, plan, where = Locator.locate(Plan(args.plan_dir))
    emit(Locator.header(plan, trail, where))
    # The header is computed from statuses, which can be edited by hand; say so when the check
    # disagrees. stderr keeps the two header lines on stdout pasteable.
    problems = branch_problems(args.plan_dir)
    problems = [f for f in problems if f.kind != "reopened"]  # a reopened document is not a status set by hand
    if problems:
        print(
            f"warning: plan.py check finds {len(problems)} problem(s) — the header may rest on a status "
            f"set by hand; run plan.py check {display(args.plan_dir)} before going on",
            file=sys.stderr,
        )
    debt = plan.debt_lines(plan.scope_tasks("all"))
    if debt:
        counts = [sum(1 for line in debt if line.split(": ", 2)[1] == kind) for kind in names.DEBT_KINDS]
        print(f"note: {counts[0]} Deviation, {counts[1]} Debt — plan.py status --verbose lists them", file=sys.stderr)
    if not args.verbose:
        return 0
    print()
    print(f"plan    : {display(plan.dir)}")
    print(f"route   : steps [{', '.join(plan.steps)}], review {plan.review}, reviewers [{', '.join(plan.reviewers)}], cold-read {plan.cold_read}, executor {plan.executor}")
    print(f"research: {plan.research_meta.get('status', 'missing')}, confidence {plan.research_meta.get('confidence', '—')}")
    for f in plan.folders:
        if f.name not in plan.steps:
            continue
        line = f"{f.name:<8}: {len(f.docs)} {f.noun}(s), {f.approved_count} approved"
        if f is plan.design and (uncovered := plan.design_uncovered):
            line += f", not named: {', '.join(uncovered)}"
        print(line)
    if "plan" in plan.steps:
        print(f"plan.md : {plan.plan_meta.get('status', 'missing')}, {len(plan.rows)} row(s), {len(plan.unwritten())} not written")
    if plan.tasks:
        print(f"tasks   : {task_counts(plan.tasks)}")
        for t in plan.tasks:
            if t.status in ("blocked", "in-progress", "in-review"):
                last = [ln for ln in t.progress.split("\n") if ln.strip().startswith("-")]
                note = last[-1].strip()[2:] if last else "no Progress Log entry"
                print(f"          {t.name}: {t.status} — {note}")
        for line in debt:
            print(f"debt    : {line[2:]}")
    for path in plan.acceptances():
        from .markdown import parse_frontmatter, read

        print(f"accept  : {path.name} — {parse_frontmatter(read(path))[0].get('verdict')}")
    print(f"prompts : {len(PromptLibrary().files())} available — plan.py prompt list")
    print(f"step    : {where.step}")
    print(f"          {where.why}")
    return 0


def cmd_ready(args) -> int:
    plan = Plan(args.plan_dir)
    from .drafts import task_gate

    if (reason := task_gate(plan)) is not None:
        print(f"no task can run yet: {reason}")
        return 0
    emit(ReadyReport(plan).render())
    return 0


def cmd_handoff(args) -> int:
    plan = Plan(args.plan_dir)
    task = plan.task(args.task)
    if task is None or not task.path.is_file():
        known = ", ".join(t.name for t in plan.tasks) or "(none)"
        raise Refused(f"no written task {args.task}. Known: {known}")
    print(Handoff.render(plan, task))
    # Addressed to the handing agent, not part of the package: stderr keeps stdout pasteable.
    print(Handoff.reminder(len(PromptLibrary().files())), file=sys.stderr)
    print(cold_read_note(plan.cold_read_mode(task), plan.setting("plan.cold-read.model", task)), file=sys.stderr)
    if plan.test_first(task):
        print(
            "note for the handing agent: test-first — pass prompts/test-first.md; the executor runs the Before "
            "proofs after writing the tests and before the change; record them as - Before: … ; by <executor-id>",
            file=sys.stderr,
        )
    print(executor_note(plan.executor_for(task), agents.executor_ids(), plan.setting("plan.executor.model", task)), file=sys.stderr)
    return 0


def cold_read_note(mode: str, model: str) -> str:
    """For the handing agent: whether this task's handoff goes to the planning-task-cold-reader agent."""
    when = {
        "required": "give this output to the planning-task-cold-reader agent after write and after an amend",
        "on-request": "the planning-task-cold-reader agent reads it when the user asks or the task carries an obvious risk",
        "none": "no cold read for this task",
    }.get(mode, "plan.py check names the problem")
    suffix = "" if mode == "none" else f"; model: {model}"
    return f"note for the handing agent: cold-read {mode} — {when}{suffix}"


def executor_note(name: str, found: list[str], model: str) -> str:
    """For the handing agent: which agent carries this task out, as far as the plugin holds it."""
    if name == names.MAIN_EXECUTOR:
        return "note for the handing agent: executor main — carry this task out yourself; no handoff to another agent"
    if not found:
        when = agents.NONE_FOUND_EXECUTORS
    elif name not in found:
        when = "not an executor in the plugin's agents/ (plan.py check, plan.py executors)"
    else:
        when = "give this output to that agent"
    return f"note for the handing agent: executor {name} — {when}; model: {model}"


def cmd_check(args) -> int:
    plan = Plan(args.plan_dir)
    problems, warnings = Checker(plan).run()
    warnings += PromptLibrary().validate()
    for w in warnings:
        print(f"warning: {w}")
    if problems:
        print(f"\n{len(problems)} problem(s) in {display(plan.dir)}:")
        for p in problems:
            print(f"  - {p}")
        return 1
    tail = f" — {task_counts(plan.tasks)}" if plan.tasks else ""
    print(f"OK: {display(plan.dir)} is consistent ({len(plan.tasks)} task(s)){tail}")
    return 0


def route_help(folder: Path | None = None) -> str:
    """The route help followed by the reviewers and executors found in `folder` (the plugin's
    agents/ folder by default), so an agent file added to the plugin shows without a code change."""
    lines = [STEP_HELP["route"], "", "Reviewers found now:"]
    lines += [f"  {line}" for line in agents.render_reviewers(folder)]
    lines += ["", "Executors found now:"]
    lines += [f"  {line}" for line in agents.render_executors(folder)]
    return "\n".join(lines)


def cmd_help(args) -> int:
    print(route_help() if args.step == "route" else STEP_HELP[args.step or "flow"])
    return 0


def cmd_prompt(args) -> int:
    library = PromptLibrary()
    if args.action == "list":
        emit(library.render_list())
        for w in library.validate():
            print(f"warning: {w}", file=sys.stderr)
        return 0
    if not args.name:
        raise Refused("prompt show needs a name — see plan.py prompt list")
    print(library.get(args.name).text.rstrip())
    return 0


def cmd_reviewers(args) -> int:
    emit(agents.render_reviewers())
    return 0


def cmd_executors(args) -> int:
    emit(agents.render_executors())
    return 0


# --------------------------------------------------------------------------- parser


NEEDS_PLAN_DIR = {"spec", "design", "conventions", "plan", "task", "split", "add", "accept", "approve", "reopen", "reject", "deprecate", "start", "review", "block", "done", "drop", "status", "ready", "handoff", "check", "final-review", "archive", "stats"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plan.py",
        description="Create, move and check a plan folder; a plan nested in a task is checked on its own.",
        epilog="plan.py help [step] says what to do in each step of the flow.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add(name: str, help_text: str, func, plan_dir: bool = True):
        p = sub.add_parser(name, help=help_text, description=help_text)
        if plan_dir:
            p.add_argument("plan_dir", type=Path, help="plans/plan-<name>, or a nested plan folder")
        p.set_defaults(func=func)
        return p

    p = add("new", "create policy.md and research.md for a new plan", cmd_new, plan_dir=False)
    p.add_argument("name", help="kebab-case plan name, 2-4 words")
    p.add_argument("--root", default=names.DEFAULT_PLANS_DIR, help="where top-level plans live (default: plans); Files paths resolve from the folder above it")
    p.add_argument("--in", dest="in_task", metavar="TASK_DIR", help="create the plan inside this task folder")
    p.add_argument("--title", help="human title for the H1 (default: from the name)")

    p = add("spec", "create spec/<capability>/spec.md and its record.md, one capability (after the research gate, when the route has spec)", cmd_spec)
    p.add_argument("capability", help="a kebab-case path: the capability it describes, e.g. identity/user-auth")
    p.add_argument("--title")

    p = add("design", "create design/NNN-<slug>.md, one design decision (after research is approved, when the route has design)", cmd_design)
    p.add_argument("slug", help="kebab-case, 2-4 words: what the decision is about")
    p.add_argument("--title")
    p.add_argument("--supersedes", metavar="NNN", help="the number of the approved decision this one replaces")
    p.add_argument("--light", action="store_true", help="the light variant: context, decision, consequences, confirmation, requirements — for a choice with one real option")

    p = add("conventions", "create conventions/<area>.md, one conventions file (after the design gate, when the route has conventions)", cmd_conventions)
    p.add_argument("area", help="kebab-case: the area of the output it governs")
    p.add_argument("--title")

    p = add("plan", "create plan.md (after research, and design and conventions when the route has them, are approved)", cmd_plan)
    p.add_argument("--title")

    p = add("task", "create tasks/task_NNN_<slug>/task.md from a plan.md row", cmd_task)
    p.add_argument("slug", help="kebab-case, 2-4 words")
    p.add_argument("--row", metavar="TASK", help="the plan.md row, e.g. task_3 (required when the route has `plan`)")
    p.add_argument("--satisfies", nargs="+", metavar="REQ", help="REQ-NNN, or <capability>#<name> on a route with spec (required when the route has no `plan`)")
    p.add_argument("--depends-on", nargs="+", metavar="TASK", help="task ids, when the route has no `plan`")

    p = add("split", "keep one task as a meta task over its parts task_N.1, task_N.2…", cmd_split)
    p.add_argument("task", help="task_3, task_1.2 or the full folder name")
    p.add_argument("parts", nargs="+", help="slug=<requirement>[,<requirement>] per part, two or more")

    p = add("add", "append a row to the approved plan.md's Task List, with the reason in its Revision Log — for a row the user accepted", cmd_add)
    p.add_argument("slug", help="kebab-case, 2-4 words")
    p.add_argument("--satisfies", nargs="+", metavar="REQ", required=True, help="REQ-NNN, or <capability>#<name> on a route with spec")
    p.add_argument("--depends-on", nargs="+", metavar="TASK")
    p.add_argument("--reason", required=True)

    p = add("accept", "create acceptance-<scope>.md for an accept verdict", cmd_accept)
    p.add_argument("scope", nargs="?", default="all", help="all (default), task_001 or task_001-task_003")
    p = add("final-review", "print what the final review of an accept scope reads", cmd_final_review)
    p.add_argument("scope", nargs="?", default="all", help="all (default), task_001 or task_001-task_003")

    add("archive", "move an accepted top plan to <plans>/archive/YYYY-MM-DD-<name>/ — on the user's word", cmd_archive)

    p = add("approve", "approve research.md (and date the route), a design decision, a conventions file or plan.md — only on the user's word", cmd_approve)
    p.add_argument("document", help=names.APPROVABLE_TEXT)

    p = add("reopen", "put an approved research.md, design decision, conventions file or plan.md back to draft, with the reason in its Revision Log — when it has to change", cmd_reopen)
    p.add_argument("document", help=names.APPROVABLE_TEXT)
    p.add_argument("--reason", required=True, help="what has to change and why; it goes into the document's Revision Log")

    p = add("reject", "mark a draft design decision rejected, with the reason in its Revision Log — on the user's word", cmd_reject)
    p.add_argument("document", help="design/NNN-<slug>")
    p.add_argument("--reason", required=True, help="why the user turned it down; it goes into the decision's Revision Log")

    p = add("deprecate", "mark an approved design decision deprecated: no longer in force, and nothing replaces it — on the user's word", cmd_deprecate)
    p.add_argument("document", help="design/NNN-<slug>")
    p.add_argument("--reason", required=True, help="why it is no longer in force; it goes into the decision's Revision Log")

    for name, text in (
        ("start", "not-started, blocked or in-review -> in-progress, when its dependencies are finished, the conventions files it names are approved and the check passes"),
        ("review", "in-progress -> in-review, when the task's review is required, Verified is filled and the conventions files it names are approved; writes the - Review set: line"),
        ("done", "in-progress or in-review -> done, when Verified (and, for a required review, a Review line naming the Review set) is filled, Files hold, the conventions files it names are approved and the check passes"),
        ("drop", "mark a task (or its unwritten row) dropped"),
    ):
        p = add(name, text, globals()[f"cmd_{name}"])
        p.add_argument("task", help="task_003 or the full folder name")

    p = add("block", "in-progress -> blocked, with the reason in the Progress Log", cmd_block)
    p.add_argument("task")
    p.add_argument("--reason", required=True)

    p = add("status", "where work continues, as the two header lines", cmd_status)
    p.add_argument("--verbose", action="store_true", help="also the route, counts, running, in-review and blocked tasks, verdicts")
    add("ready", "what can run now, across this plan and every nested plan", cmd_ready)
    add("stats", "read-only: review rounds, failed proofs, blocks, re-handoffs and model raises per task; reopens and default: decisions per plan", cmd_stats)
    p = add("handoff", "print exactly what an agent carrying out this task is given", cmd_handoff)
    p.add_argument("task", help="task_003 or the full folder name")
    add("check", "read-only; exit 1 if anything is wrong, across the whole tree", cmd_check)

    p = add("help", "what to do in one step of the flow, or the whole flow", cmd_help, plan_dir=False)
    p.add_argument("step", nargs="?", choices=[k for k in STEP_HELP if k != "flow"])

    add("reviewers", "the review agents found in the plugin's agents/ folder", cmd_reviewers, plan_dir=False)
    add("executors", "the executors found in the plugin's agents/ folder", cmd_executors, plan_dir=False)

    p = add("prompt", "the prompt library: list it, or show one prompt", cmd_prompt, plan_dir=False)
    p.add_argument("action", choices=["list", "show"])
    p.add_argument("name", nargs="?")
    return parser


def main(argv: list[str] | None = None) -> int:
    # Messages carry `—` and `›`; a console on a legacy code page would mangle them.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    if args.cmd in NEEDS_PLAN_DIR and not args.plan_dir.is_dir():
        print(f"not a directory: {args.plan_dir}", file=sys.stderr)
        return 2
    try:
        return args.func(args)
    except Refused as exc:
        print(str(exc), file=sys.stderr)
        return 2
