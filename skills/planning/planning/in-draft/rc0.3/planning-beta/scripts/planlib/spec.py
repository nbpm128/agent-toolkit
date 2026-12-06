"""Facts the code reads: names, formats, option lists.

Every literal that prose and code share is named once here. Renaming a heading in a template
without renaming it here makes the reader of that heading fail loudly, never find nothing.
"""

from __future__ import annotations

import re
from pathlib import Path

# --------------------------------------------------------------------------- where things live

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
TEMPLATES_DIR = SKILL_DIR / "scripts" / ".templates"
PROMPTS_DIR = SKILL_DIR / "prompts"
DEFAULT_PLANS_DIR = "plans"

# --------------------------------------------------------------------------- the route

STEPS = ["research", "design", "plan", "tasks"]  # the order; any step after research may be left out
DEFAULT_STEPS = ["research", "plan", "tasks"]  # what plan.py new proposes; `design` is opted into
REVIEWS = ["required", "on-request", "none"]
PENDING = "pending"  # policy.md `decided:` until `approve research`
ROUTE_REASON = "**Why this route:**"

# --------------------------------------------------------------------------- documents

DOC_STATUSES = ["draft", "approved"]
APPROVABLE = ["research", "design", "plan"]  # documents `plan.py approve` moves from draft to approved
CONFIDENCE = ["High", "Medium", "Low"]
DRAFT_FIELD = "drafted"  # written by drafts.py into every file it creates
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

POLICY_FILE = "policy.md"
RESEARCH_FILE = "research.md"
DESIGN_FILE = "design.md"
PLAN_FILE = "plan.md"
TASK_FILE = "task.md"
INDEX_FILE = "_index.md"
TASKS_DIR = "tasks"

REQ_SECTION = "5. Decision & Requirements"
TASK_LIST_SECTION = "3. Task List"
CONSTRAINTS_SECTION = "2. Global Constraints"
REVISION_SECTION = "5. Revision Log"
FILES_SECTION = "Files"
ACCEPTANCE_SECTION = "Acceptance / Verification"
PROGRESS_SECTION = "Progress Log"

BEGIN = "<!-- BEGIN GENERATED"
END = "<!-- END GENERATED -->"
PLACEHOLDER = "{{"  # an unfilled template slot
STRIKE = "~~"  # a struck-through row id in plan.md section 3 marks the row dropped

# --------------------------------------------------------------------------- tasks

STATUSES = ["not-started", "in-progress", "blocked", "done", "dropped"]
# A dropped task is finished: the plan decided it is not needed, so a task that depends on it
# may be done while it is dropped.
FINISHED = {"done", "dropped"}
GROUP_ORDER = ["done", "in-progress", "not-started", "blocked", "dropped"]
COUNTS_ORDER = ["done", "in-progress", "not-started", "blocked"]
LABEL = {
    "not-started": "Not Started",
    "in-progress": "In Progress",
    "blocked": "Blocked",
    "done": "Done",
    "dropped": "Dropped",
}

# command -> (statuses it may start from, status it sets)
TRANSITIONS = {
    "start": ({"not-started", "blocked"}, "in-progress"),
    "block": ({"in-progress"}, "blocked"),
    "done": ({"in-progress"}, "done"),
    "drop": ({"not-started", "in-progress", "blocked"}, "dropped"),
}

# Files table action -> whether the path exists once the task is done
FILE_ACTIONS = {"create": True, "modify": True, "touch": True, "delete": False}

# --------------------------------------------------------------------------- ids and names

TASK_DIR_RE = re.compile(r"^task_(\d{3})_[a-z0-9][a-z0-9-]*$")
TASK_ID_RE = re.compile(r"^task_\d{3}$")
NESTED_RE = re.compile(r"^plan-(\d{3})-[a-z0-9][a-z0-9-]*$")
PLAN_DIR_PREFIX = "plan-"
REQ_RE = re.compile(r"\*\*(REQ-[0-9]+)\*\*")
REQ_ID_RE = re.compile(r"^REQ-[0-9]+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DEPTH_WARN = 3  # nested plans deeper than this get a warning, never a failure

# --------------------------------------------------------------------------- acceptance

VERDICTS = ["ACCEPTED", "ACCEPTED WITH CONDITIONS", "NOT ACCEPTED"]
ACCEPT_GLOB = "acceptance-*.md"
ACCEPT_SECTION = "1. Requirements in scope"
ACCEPT_SCOPE_RE = re.compile(r"^(all|task_\d{3}(-task_\d{3})?)$")

# --------------------------------------------------------------------------- cold reading

# Phrases that point at a conversation the executing agent never had. Kept short and
# unambiguous: a check that fires on innocent prose gets ignored. English only — a task file in
# another language passes this smoke test unchecked; the readiness row "Cold-readable" in
# references/elaborate.md is the judgement that covers it.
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
# work continues in, {task} the task id there.
NEXT_HINTS = {
    "no-research": "research — plan.py help research",
    "research-draft": "finish research, disclose, gate — plan.py help research",
    "design-missing": "plan.py design {plan}",
    "design-draft": "fill design.md, disclose, gate — plan.py help design",
    "plan-missing": "plan.py plan {plan}",
    "plan-draft": "fill plan.md, disclose, gate — plan.py help plan",
    "route-ends": "the route is complete",
    "no-task": "elaborate the first task — plan.py help tasks",
    "unwritten": "elaborate {task} — plan.py help tasks",
    "ready": "plan.py start {plan} {task}",
    "in-progress": "plan.py done {plan} {task} — plan.py help run",
    "all-finished": "finished; optional: plan.py accept {plan}",
    "stuck": "plan.py ready {plan}",
}
