"""Facts the code reads: names, formats, option lists.

Every literal that prose and code share is named once here. Renaming a heading in a template
without renaming it here makes the reader of that heading fail loudly, never find nothing.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

# --------------------------------------------------------------------------- where things live

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
TEMPLATES_DIR = SKILL_DIR / "scripts" / ".templates"
PROMPTS_DIR = SKILL_DIR / "prompts"
AGENTS_DIR = SKILL_DIR.parent.parent / "agents"  # the plugin's agents; used only beside PLUGIN_MANIFEST
PLUGIN_MANIFEST = "plugin.json"  # the plugin root holds it, two levels above the skill
DEFAULT_PLANS_DIR = "plans"
ARCHIVE_DIR = "archive"  # beside the plans: the archived ones, YYYY-MM-DD-<name>/ each (research Q15)

# --------------------------------------------------------------------------- the route

STEPS = ["research", "spec", "design", "conventions", "plan", "tasks"]  # the order is fixed; any step after research may be left out
# The route policy.template.md holds, which plan.py new writes; the agent proposes the rest at the
# research gate. test_policy_template_defaults keeps these equal to the template.
DEFAULT_STEPS = ["research"]
DEFAULT_REVIEW = "none"
DEFAULT_COLD_READ = "none"
MAIN_EXECUTOR = "main"  # executor.agent: the agent that holds the plan carries the task out itself
DEFAULT_EXECUTOR = MAIN_EXECUTOR
DEFAULT_MODEL = "inherit"  # the client's own default
DEFAULT_TEST_FIRST = "none"
DEFAULT_COUNCIL_ROLES = ["architect", "skeptic", "implementer"]
DEFAULT_COUNCIL_ROUNDS = 3
COUNCIL_STEPS = ["research", "spec", "design", "conventions", "plan", "tasks", "review", "accept"]  # the steps council.steps may make auto
# The plan.steps entry an auto step needs: a step runs without the user only on a route that takes it.
COUNCIL_STEP_NEEDS = {"research": "research", "spec": "spec", "design": "design", "conventions": "conventions", "plan": "plan", "tasks": "tasks", "review": "tasks", "accept": "tasks"}
COUNCIL_MODES = ("auto", "manual")  # a step's mode: decided by the council, or put to the user
TASK_COUNCIL_STEPS = ("tasks", "review")  # the steps a task may set, and only to manual
STOPS = ["disagreed", "gaps", "change-proposal", "judgement", "blocked", "critical"]  # where an auto step hands back to the user
DEFAULT_STOPS = ["disagreed", "gaps", "change-proposal", "judgement", "blocked"]  # council.stops when the policy leaves it out
REVIEWS = ["required", "on-request", "none"]  # the values of every `mode`: review, cold-read, test-first alike

# policy.md is grouped: the fields the script writes at the top, the route under `plan`, the council's
# settings under `council`. Each field is named by its dotted path. A task overrides a field of `plan`
# at the same path without `plan.`, and a field of `council` at the same path.
POLICY_SCRIPT_FIELDS = ("type", "decided", "drafted", "route-sha256")
POLICY_REQUIRED = ("plan.steps", "plan.review.mode", "plan.cold-read.mode", "plan.executor.agent")
POLICY_DEFAULTS = {  # every optional field, and what a policy without it means
    "plan.researcher.model": DEFAULT_MODEL,
    "plan.executor.model": DEFAULT_MODEL,
    "plan.review.reviewers": [],
    "plan.review.model": DEFAULT_MODEL,
    "plan.cold-read.model": DEFAULT_MODEL,
    "plan.test-first.mode": DEFAULT_TEST_FIRST,
    "council.roles": DEFAULT_COUNCIL_ROLES,
    "council.rounds": DEFAULT_COUNCIL_ROUNDS,
    "council.model": DEFAULT_MODEL,
    **{f"council.steps.{step}": "manual" for step in COUNCIL_STEPS},
    "council.stops": DEFAULT_STOPS,
}
POLICY_FIELDS = (*POLICY_SCRIPT_FIELDS, "plan.name", *POLICY_REQUIRED, *POLICY_DEFAULTS)
# The blocks a task may hold, and their keys: the policy's paths without `plan.`, and `council.` as is.
# The researcher works before any task, so a task has no `researcher` block. A task's `council.steps`
# is not an override: it may only set tasks and review to manual, and checks.py judges it on its own.
# `council.stops` is the route's alone: where an auto step hands back to the user is not a task's.
TASK_BLOCKS = ("executor", "review", "cold-read", "test-first", "council")
TASK_OVERRIDES = tuple(
    p.removeprefix("plan.")
    for p in POLICY_FIELDS
    if p.removeprefix("plan.").split(".")[0] in TASK_BLOCKS and p.count(".") >= 1 and not p.startswith("council.steps.") and p != "council.stops"
)
# The model each kind of subagent runs on, by role: the researcher; the task's executor; every review
# agent; both cold readers. A name is the client's own; only its form is checked.
MODEL_PATHS = {
    "researcher": "plan.researcher.model",
    "executor": "plan.executor.model",
    "review": "plan.review.model",
    "cold-read": "plan.cold-read.model",
}
MODE_PATHS = ("plan.review.mode", "plan.cold-read.mode", "plan.test-first.mode")


def in_route_stamp(path: str) -> bool:
    """Whether a dotted policy path is part of the route that `approve research` stamps: not the
    fields the script writes, not the plan's name, not a model (a cost choice the user may change at
    any time without reopening research). Of the council, the roles, rounds and model are how
    decisions are argued, not the route; which steps run without the user (`council.steps.<step>`,
    or the `mode` of a step's map) and where they stop (`council.stops`) are the route. Any step
    name is stamped here; one outside COUNCIL_STEPS is a finding of `plan.py check`."""
    if path.startswith("council."):
        parts = path.split(".")
        return path == "council.stops" or (parts[1] == "steps" and (len(parts) == 3 or (len(parts) == 4 and parts[3] == "mode")))
    return path not in POLICY_SCRIPT_FIELDS and path != "plan.name" and not path.endswith(".model")
REVIEWER_PREFIX = "planning-review-"  # a review agent is agents/<prefix><concern>.agent.md; same as READ_ONLY_PREFIX in tools/build_adapters.py


def needs_spec_or_conventions(reviewer_id: str) -> bool:
    """A reviewer that needs a spec or conventions step: `spec` is one of the dash-separated words of its id."""
    return "spec" in reviewer_id.split("-")


# An executor is agents/<prefix>.agent.md or agents/<prefix>-<kind>.agent.md. No trailing dash, unlike
# REVIEWER_PREFIX: the prefix is also the exact id, and agents.executors adds the dash for <kind>.
EXECUTOR_PREFIX = "planning-executor"
PENDING = "pending"  # policy.md `decided:` until `approve research`
ROUTE_REASON = "**Why this route:**"

# --------------------------------------------------------------------------- documents

DOC_STATUSES = ["draft", "approved"]
SUPERSEDED = "superseded"  # a design decision replaced by a later approved one; its text stays as approved
REJECTED = "rejected"  # a draft decision the user turned down; never approved, its text stays
DEPRECATED = "deprecated"  # an approved decision no longer in force that nothing replaced; its text stays as approved
DESIGN_STATUSES = [*DOC_STATUSES, SUPERSEDED, REJECTED, DEPRECATED]  # a design decision's statuses; a conventions file keeps DOC_STATUSES
# A decision settled but not in force: the design gate passes it; coverage and tasks do not count it.
OUT_OF_FORCE = (SUPERSEDED, REJECTED, DEPRECATED)
APPROVABLE = ["research", "plan"]  # documents `plan.py approve` and `reopen` take by name; a folder document goes by Plan.folder_for
# What `approve` and `reopen` take, for refusals and help. Its wording keeps the substring
# "research, plan or design/NNN-<slug>", which test_design.py asserts.
APPROVABLE_TEXT = "research, plan or design/NNN-<slug>, spec/<capability> or conventions/<area>"
CONFIDENCE = ["High", "Medium", "Low"]
DRAFT_FIELD = "drafted"  # written by drafts.py into every file it creates
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

POLICY_FILE = "policy.md"
RESEARCH_FILE = "research.md"
DESIGN_DIR = "design"  # one file per design decision: design/NNN-<slug>.md
DESIGN_LOG = "log.md"  # design/log.md: the list of all decisions, written by plan.py
SPEC_DIR = "spec"  # one folder per capability: spec/<capability>/spec.md, the capability a kebab-case path
SPEC_FILE = "spec.md"
# What the plan keeps of a spec file — status, approval hash, Revision Log — so spec.md stays a plain OpenSpec file.
SPEC_RECORD = "record.md"
CAPABILITY_RE = re.compile(r"^[a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)*$")
# A spec requirement's id, <capability>#<requirement name>: group 1 the capability, group 2 the name (research Q11, Q81).
SPEC_REQ_RE = re.compile(r"^([a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)*)#(.+)$")
CONVENTIONS_DIR = "conventions"  # one file per area of the output: conventions/<area>.md, its stem matching SLUG_RE
CONVENTIONS_RULES_SECTION = "2. Rules"  # the section of a conventions file that holds its rules table
CONVENTIONS_TIERS = ("always", "ask-first", "never")  # what a rule asks of the builder, column Tier
PLAN_FILE = "plan.md"
TASK_FILE = "task.md"
TASKS_DIR = "tasks"
COUNCIL_DIR = "council"
OUT_DIR = "out"  # files made from the plan; never checked

REQ_SECTION = "5. Decision & Requirements"
# The sections of research.md its approval hash covers: what the plan rests on. The others are a
# living record, written without reopen (research Q9, Q88).
RESEARCH_GATED_SECTIONS = ("1. Goal & Scope", "4. Approaches Considered", REQ_SECTION)
# The section of a decision that names what it serves, by variant.
DESIGN_REQ_SECTIONS = {"full": "9. Requirements", "light": "5. Requirements"}
VARIANT_FIELD = "variant"  # a decision's frontmatter; a decision without the field is full
DESIGN_VARIANTS = ("full", "light")
# A decision's frontmatter: `manual` leaves its Confirmation out of the rerun at accept; a decision
# without the field is rerun (research Q19).
CONFIRMATION_FIELD = "confirmation"
CONFIRMATION_MODES = ("rerun", "manual")
GOVERNS_FIELD = "governs"  # a decision's frontmatter: the paths of the work's output it governs (research Q20)
# A task's Decision log line that lifts the governs warning for one decision.
NOT_NEEDED_RE = re.compile(r"design/(?P<nnn>\d{3})(?:-[a-z0-9][a-z0-9-]*)? not needed: \S")
DESIGN_OPTIONS_SECTION = "4. Options weighed"  # the section whose table holds a decision's options, two at least
SUPERSEDES_FIELD = "supersedes"  # a decision's frontmatter: the numbers of the decisions it replaces
SUPERSEDED_BY_FIELD = "superseded-by"  # the number of the decision that replaced this one
RELATED_FIELD = "related"  # the numbers of the decisions this one depends on or affects
DESIGN_LINK_FIELDS = (SUPERSEDES_FIELD, SUPERSEDED_BY_FIELD, RELATED_FIELD)  # every field that names other decisions
TASK_LIST_SECTION = "3. Task List"
CONSTRAINTS_SECTION = "2. Global Constraints"
REVISION_HEADING_RE = r"\d+\. Revision Log"  # research.md 7, a design decision 6, a conventions file 4, plan.md 4
FILES_SECTION = "Files"
ACCEPTANCE_SECTION = "Acceptance / Verification"
PROGRESS_SECTION = "Progress Log"

REOPENED_FIELD = "reopened"  # the date `plan.py reopen` put an approved document back to draft; `none` after approve
APPROVED_HASH_FIELD = "approved-sha256"  # SHA256 of the body at approval
ROUTE_HASH_FIELD = "route-sha256"  # policy.md: hash of the route, written by approve research; what it covers is in_route_stamp
REOPENED_HASH_FIELD = "reopened-sha256"  # body digest right after reopen wrote its row; none after approve
PLAN_CHANGED_SINCE_APPROVAL = (
    "plan.md changed after it was approved — that edit has not been through the user's gate, "
    "so this command will not stamp it as approved"
)  # split and drop refuse to re-stamp a hand edit
PLACEHOLDER = "{{"  # an unfilled template slot
STRIKE = "~~"  # a struck-through row id in plan.md section 3 marks the row dropped

# --------------------------------------------------------------------------- tasks

STATUSES = ["not-started", "in-progress", "in-review", "blocked", "done", "dropped"]
# A dropped task is finished: the plan decided it is not needed, so a task that depends on it
# may be done while it is dropped.
FINISHED = {"done", "dropped"}
SHOWN_WHEN_PRESENT = ["in-review", "dropped"]  # a count that appears only while a task holds it, in this order
COUNTS_ORDER = ["done", "in-progress", "not-started", "blocked"]
LABEL = {
    "not-started": "Not Started",
    "in-progress": "In Progress",
    "in-review": "In Review",
    "blocked": "Blocked",
    "done": "Done",
    "dropped": "Dropped",
}

# command -> (statuses it may start from, status it sets)
TRANSITIONS = {
    "start": ({"not-started", "blocked", "in-review"}, "in-progress"),  # from in-review: back for a fix
    "review": ({"in-progress"}, "in-review"),  # only when the task's review is required
    "block": ({"in-progress", "in-review"}, "blocked"),
    "done": ({"in-progress", "in-review"}, "done"),
    "drop": ({"not-started", "in-progress", "in-review", "blocked"}, "dropped"),
}
REVIEW_SET_LINE = "Review set"  # `- Review set: <ids>`, written by `plan.py review`
REVIEW_COUNTS_RE = re.compile(r"Critical (\d+), Important (\d+), Minor (\d+)")  # the counts of a `- Review:` line
REVIEW_ROUNDS_NOTE = 3  # from this review round on, plan.py review says the loop is not converging
BACK_FROM_REVIEW = "- Status: in-review -> in-progress"  # a new round: Verified and Review start over

# Files table action -> whether the path exists once the task is done
FILE_ACTIONS = {"create": True, "modify": True, "touch": True, "delete": False}

# The Kind column of the Acceptance table: `check` is proved by a command and its literal output,
# `judgement` by a reviewer's verdict and the user's own words, one line under `- Verified:`.
# How a run ends, the same for an executor agent and for the main agent; `plan.py help run` gives
# each one's next step. A run leaves `- Outcome: <outcome> — <summary>; by <executor-id | main>`.
OUTCOMES = ["done", "done-with-concerns", "needs-input", "change-proposal", "go-ahead", "blocked"]
DONE_OUTCOMES = ("done", "done-with-concerns")  # the outcomes `done` accepts since the last start
OUTCOME_RE = re.compile(r"^(?P<outcome>[a-z-]+) — (?P<summary>.+); by (?P<by>[a-z0-9][a-z0-9-]*)$")
START_RE = re.compile(r"^- Status: \S+ -> in-progress$")  # every start writes one
# Steps that wait for the user's go-ahead at the moment they happen, never from a plan or a task's
# text. The one list: `plan.py help run` and every handoff print it; every other text points here.
GO_AHEAD_STEPS = ("deploy", "publish", "delete", "spend", "send", "commit", "push", "install", "rewrite history",
                  "write outside the repository", "reach the network", "use a credential", "reach a remote")


def go_ahead_text(indent: str = "", width: int = 100) -> str:
    """GO_AHEAD_STEPS as one sentence, wrapped at `width` columns, each line after the first indented."""
    return textwrap.fill(", ".join(GO_AHEAD_STEPS) + ".", width=width, subsequent_indent=indent)


# `- Blocked: <reason> (task-sha256 <12 hex>)`: the task as it was when blocked; `start` wants a change.
TASK_HASH_RE = re.compile(r"\(task-sha256 (?P<hash>[0-9a-f]{12})\)$")

# A task's failure criteria: `IF <condition>, THEN THE SYSTEM SHALL <reaction>`, or the line
# `Failure modes: None — <why>` under the Acceptance table. Stub words are capitals, whole words.
IF_THEN = ", THEN THE SYSTEM SHALL"
# A task's Context opens with `From earlier tasks: <task_NNN and what it uses, with file:line> | None.`
EARLIER_LABEL = "From earlier tasks"
FAILURE_NONE_RE = re.compile(r"^Failure modes: None\s+[—-]\s+(?P<why>.+)$", re.M)
STUB_WORDS = ("TBD", "TODO", "FIXME")
STUB_RE = re.compile(r"\b(TBD|TODO|FIXME)\b")

# A proof that fails during a run: `- Failed: <#> — <output tail>; cause: <one sentence>; evidence: <file:line>`.
FAILED_RE = re.compile(r"^(?P<n>\d+) — (?P<tail>.+); cause: (?P<cause>.+); evidence: (?P<evidence>\S.*)$")
# A raised model: `- Model: <old> -> <new> — <why>`, written when a task's executor.model goes up.
MODEL_RAISE_RE = re.compile(r"^(?P<old>\S+) -> (?P<new>\S+) — (?P<why>\S.*)$")
MAX_ATTEMPTS = 3  # failed attempts since the last start before `done` warns
ACCEPTANCE_HASH = "Acceptance-sha256"  # the Progress Log label `start` writes; `done` compares it

# A test-first task's `- Before:` entry: each check criterion as `<#>: fails — <tail>` or `<#>: guard — <why>`.
BEFORE_RE = re.compile(r"\b(?P<n>\d+): (?P<state>fails|guard) — ")

KINDS = ["check", "judgement"]
KIND_COLUMN = "Kind"  # the header cell; found by name, so the column may sit anywhere in the table
# `judgement <#>: <reviewer-id> — "<verdict>"; user <YYYY-MM-DD> — "<words>"`, with `—` or `-`.
# Groups: the criterion number, the reviewer id, the date. The script sees the line's form, not
# whether the user said those words.
JUDGEMENT_RE = re.compile(r'judgement\s+(\d+):\s+(\S+)\s+[—-]\s+"[^"]+";\s+user\s+(\d{4}-\d{2}-\d{2})\s+[—-]\s+"[^"]+"')

# --------------------------------------------------------------------------- ids and names

# A task id: `task_<n>`, and a part of a split task `task_<n>.<k>`, to any depth. Old plans write
# `task_001`; new ids have no leading zeros. Both spellings name one task (canonical_id).
TASK_NUM = r"\d+(?:\.\d+)*"
TASK_DIR_RE = re.compile(rf"^task_({TASK_NUM})_[a-z0-9][a-z0-9-]*$")
TASK_ID_RE = re.compile(rf"^task_({TASK_NUM})$")
TASK_REF_RE = re.compile(rf"\btask_{TASK_NUM}\b(?!\.\d)")  # an id inside a sentence
NESTED_RE = re.compile(r"^plan-(\d{3})-[a-z0-9][a-z0-9-]*$")
PLAN_DIR_PREFIX = "plan-"
REQ_RE = re.compile(r"\*\*(REQ-[0-9]+)\*\*")
REQ_ID_RE = re.compile(r"^REQ-[0-9]+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DESIGN_STEM_RE = re.compile(r"^(\d{3})-([a-z0-9][a-z0-9-]*)$")  # a design decision's file name without .md
CONVENTIONS_FILE_RE = re.compile(r"^conventions/[a-z0-9][a-z0-9-]*\.md$")  # an entry of a task's `conventions:`
CONVENTIONS_PENDING = "pending"  # a task's `conventions:` before its author named the conventions files it follows
CONVENTIONS_NOT_A_FILE = "not a conventions file — name it conventions/<area>.md"  # why an entry of `conventions:` is refused
DEPTH_WARN = 3  # nested plans deeper than this get a warning, never a failure

# --------------------------------------------------------------------------- acceptance

VERDICTS = ["ACCEPTED", "ACCEPTED WITH CONDITIONS", "NOT ACCEPTED"]
# The verdict cell of a P3 requirement deferred at accept (REQ-009, Q84 A, Q87 A).
DEFERRED_RE = re.compile(r'^DEFERRED — (?P<reason>\S.*?); user (?P<date>\d{4}-\d{2}-\d{2}) — "(?P<words>[^"]+)"$')
ACCEPT_GLOB = "acceptance-*.md"
ACCEPT_SECTION = "1. Requirements in scope"
ACCEPT_REVIEW_SECTION = "5. Final review"  # the Review line of the final review; required under review.mode: required
ACCEPT_DECISIONS_SECTION = "6. Decisions confirmed"  # each decision's Confirmation, rerun at accept (REQ-016)
ACCEPT_DEBT_SECTION = "7. Deviations and debt"  # the Deviation and Debt lines of the tasks in scope (REQ-019)
DEBT_KINDS = ("Deviation", "Debt")  # the Progress Log entries accept and status collect (research Q14)
ACCEPT_SCOPE_RE = re.compile(rf"^(all|task_{TASK_NUM}(-task_{TASK_NUM})?)$")

# --------------------------------------------------------------------------- decided lines

# A decision taken at a decision point: in a task's Progress Log, in a document's Revision Log as
# a row (Change `Decided: <point> — <option>`, Why the rest), or in an acceptance file's Final
# review. The council writes it after a session, the user's answer at a stop. council.py keeps the
# same pattern as its DECIDED_PATTERN.
DECIDED_PATTERN = (
    r'^- Decided: (?P<point>[a-z-]+(?: [a-z0-9_.-]+)?) — (?P<option>[a-z-]+); by '
    r'(?:user (?P<date>\d{4}-\d{2}-\d{2}) — "(?P<words>[^"]+)"'
    r'|(?P<agents>[a-z0-9-]+(?:, [a-z0-9-]+)*); (?P<session>council/\d{2}-[^ ]+)(?: \(majority, round (?P<round>\d+)\))?)$'
)
DECIDED_RE = re.compile(DECIDED_PATTERN)
DECIDED_LINE = "Decided"  # `- Decided: …`
DECIDED_CHANGE = "Decided: "  # how a Revision Log row's Change cell holding a decision starts
# point's first word -> (its options, the suffix of its session's stage, whether it takes an
# argument: a reviewer id for review and final-review, a number from 1 for findings). council.py's
# point_questions writes the same options.
DECISION_POINTS = {
    "gate": (("approve", "amend", "continue"), "gate", False),
    "menu": (("run", "amend", "drop", "split"), "menu", False),
    "split": (("tasks", "plan"), "split", False),
    "cold-read": (("read", "skip"), "cold-read", False),
    "review": (("review", "skip"), "review", True),
    "findings": (("fix", "record", "split", "reopen"), "findings", True),
    "final-review": (("review", "skip"), "review", True),
}
# where a Decided line is written -> the points written there, and the place in messages
DECISION_PLACES = {"task": ("menu", "split", "cold-read", "review", "findings"), "document": ("gate",), "accept": ("final-review",)}
DECISION_PLACE_TEXT = {"task": "a task's Progress Log", "document": "a document's Revision Log", "accept": "section 5 of an acceptance file"}
# point's first word -> the council step whose mode decides it; a gate is the document's own step
DECISION_STEP = {"menu": "tasks", "split": "tasks", "cold-read": "tasks", "review": "review", "findings": "review", "final-review": "accept"}

# --------------------------------------------------------------------------- cold reading

# Phrases that point at a conversation the executing agent never had. Kept short and
# unambiguous: a check that fires on innocent prose gets ignored. English only — a task file in
# another language passes this smoke test unchecked; the readiness row "Cold-readable" in
# references/writing-tasks.md is the judgement that covers it.
COLD_READ_SMELLS = [
    "as we discussed",
    "as discussed",
    "as agreed",
    "as mentioned earlier",
    "mentioned above",
    "see above",
    "per our conversation",
    "the approach we chose",
    "like last time",
    "same as before",
]

# --------------------------------------------------------------------------- next:

# Where work continues (state.Where.kind) -> the command that continues it. Words only where
# the next move is not a command; `plan.py help <step>` says the rest. {plan} is the plan folder
# work continues in, {task} the task id there, {doc} a design decision or a conventions file, e.g.
# `design/001-api-layer` or `conventions/naming`.
NEXT_HINTS = {
    "no-research": "research — plan.py help research",
    "research-draft": "finish research, disclose, gate — plan.py help research",
    "research-reopened": "change research.md, disclose, gate — plan.py approve {plan} research",
    "design-missing": "plan.py design {plan} <slug>",
    "design-draft": "fill {doc}.md, disclose, gate — plan.py help design",
    "design-reopened": "change {doc}.md, disclose, gate — plan.py approve {plan} {doc}",
    "design-uncovered": "name each uncovered REQ in the Requirements section of a decision — plan.py design {plan} <slug>, or reopen one — plan.py help design",
    "spec-missing": "plan.py spec {plan} <capability>",
    "spec-draft": "fill {doc}/spec.md, disclose, gate — plan.py help spec",
    "spec-reopened": "change {doc}/spec.md, disclose, gate — plan.py approve {plan} {doc}",
    "conventions-missing": "plan.py conventions {plan} <area>",
    "conventions-draft": "fill {doc}.md, disclose, ask the user to read {doc}.md themselves, gate — plan.py help conventions",
    "conventions-reopened": "change {doc}.md, disclose, ask the user to read {doc}.md themselves, gate — plan.py approve {plan} {doc}",
    "plan-missing": "plan.py plan {plan}",
    "plan-draft": "fill plan.md, disclose, gate — plan.py help plan",
    "plan-reopened": "change plan.md, disclose, gate — plan.py approve {plan} plan",
    "route-ends": "the route is complete",
    "no-task": "elaborate the first task — plan.py help tasks",
    "unwritten": "elaborate {task} — plan.py help tasks",
    "uncarried": "elaborate the next task for the requirements no task carries — plan.py help tasks",
    "ready": "plan.py start {plan} {task}",
    "meta-ready": "plan.py done {plan} {task} — its parts are done",
    "in-progress": "plan.py done {plan} {task} — plan.py help run",
    "in-progress-test-first": "write the tests, run them and record - Before: (plan.py prompt show test-first), then the change — plan.py done {plan} {task} — plan.py help run",
    "in-progress-review": "plan.py review {plan} {task} once Verified is filled — plan.py help run",
    "in-review": "run the reviewers of its Review set, then plan.py done {plan} {task} — plan.py help run",
    "all-finished": "finished; optional: plan.py accept {plan}",
    "stuck": "plan.py ready {plan}",
}

# At a step the policy makes auto, a transition waiting for its Decided line (design 003) says so in
# one of these; {window} is where the point's window opens: DECIDED_WINDOWS by the point's first
# word, else DECIDED_WINDOW_TASK.
DECIDED_MISSING = '{subject}: the {step} step is automatic — {transition} waits for "- Decided: {point} — {option}" after its {window}; council.py open {plan} {stage}'
DECIDED_STALE = DECIDED_MISSING + "; the newest is before the {window}"
DECIDED_OTHER = '{subject}: the newest "- Decided: {point}" is {option} — {transition} needs {needed}'
DECIDED_FINDINGS = '{subject}: done waits for "- Decided: findings <n>" for <n> in {numbers} — council.py open {plan} {stage}'
DECIDED_WINDOW_TASK = "last status line"  # a task point: after the newest - Status: line
# a gate: after the newest Reopened row; review <reviewer>: after the newest - Verified: inside the
# task's window; findings <n>: after the newest - Review set: inside it (Task.decided)
DECIDED_WINDOWS = {"gate": "last Reopened row", "review": "last Verified entry", "findings": "last Review set line"}
REVIEW_ALL_SKIPPED = "{subject}: every reviewer was decided skip — plan.py done"
# Appended to the `next:` hint at an auto step: the decision point the move waits for, or the stop.
NEXT_DECIDE = "decide: council.py open {plan} {stage}"
NEXT_STOPPED = "stopped: {what} — the user decides"

# Appended to the `next:` line of a finished plan that has conventions files.
PROMOTE_HINT = "optional: promote conventions/ into a project conventions file at a path the user picks — plan.py help conventions"
# Appended to the `next:` line of a finished top plan whose acceptance-all.md carries one of these verdicts.
ARCHIVE_HINT = "optional: plan.py archive {plan} — move the accepted plan to the archive, on the user's word"
ARCHIVED_VERDICTS = ("ACCEPTED", "ACCEPTED WITH CONDITIONS")
