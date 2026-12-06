"""The read-only check across a plan tree. Every finding is reported in one run.

What it leaves alone, so it does not cry wolf: free prose (beyond a short English phrase list),
Files cells that are not plainly a path, the Files of any task that is not `done`, and whether a
status was set by hand.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

from . import agents, names, openspec
from .markdown import (
    Decided,
    Document,
    as_list,
    filled,
    flatten,
    frontmatter_problems,
    get_path,
    has_section,
    parse_decided,
    parse_frontmatter,
    placeholder_lines,
    read,
    route_digest,
    section,
    table_rows,
)
from .model import DocFolder, Plan, Refused, Task, canonical_id, design_links, design_req_section, display, find_cycles, governs_problem, meta_value, requirement_refs


@dataclass(frozen=True)
class Finding:
    where: str
    message: str
    # "reopened" (a reopened document, or a decision added after plan.md or tasks) and "changed":
    # block work only in the plan named by `plan` and below it; "in-review": not for start/done of that task
    kind: str = ""
    plan: Path | None = None

    def __str__(self) -> str:
        return f"{self.where}: {self.message}" if self.where else self.message


def canonical_stage(stage: str) -> str:
    """A council stage with each task id written canonically: task_001-menu is task_1-menu."""
    return re.sub(rf"task_{names.TASK_NUM}", lambda m: canonical_id(m.group(0)), stage)


class FilesCheck:
    """A done task's Files against the disk, each task on its own: create, modify and touch
    expect the path to exist, delete expects it gone. Paths resolve from the plan root."""

    def __init__(self, root: Path):
        self.root = root

    def verify(self, task: Task, where: str) -> list[Finding]:
        out: list[Finding] = []
        for entry in task.files():
            exists = (self.root / entry.path).exists()
            if entry.expected_exists() and not exists:
                out.append(Finding(where, f"Files says {entry.action} {entry.path}, which does not exist under {display(self.root)}"))
            elif not entry.expected_exists() and exists:
                out.append(Finding(where, f"Files says delete {entry.path}, which still exists under {display(self.root)}"))
        return out

    def before_start(self, plan: Plan, task: Task) -> tuple[list[str], list[str]]:
        """(problems, warnings) of a task about to start: a path it changes or deletes that is
        missing — unless a task of its `depends_on` creates it — and a path it creates that exists."""
        created = {
            Path(f.path).as_posix().lower()
            for d in task.task_deps
            if (dep := plan.task(d)) is not None
            for f in dep.files()
            if f.action == "create"
        }
        creators = plan.creators()
        problems: list[str] = []
        warnings: list[str] = []
        for entry in task.files():
            key = Path(entry.path).as_posix().lower()
            exists = (self.root / entry.path).exists()
            if entry.action != "create" and entry.action in names.FILE_ACTIONS and not exists and key not in created:
                maker = creators.get(key)
                problems.append(f"Files says {entry.action} {entry.path}, which does not exist" + (f" — {maker} creates it" if maker and maker != task.short else ""))
            elif entry.action == "create" and exists:
                warnings.append(f"Files says create {entry.path}, which already exists")
        return problems, warnings


def gap_warning(doc: Document, paths: list[str]) -> str:
    """The governs warning of one task and one decision (REQ-018), as `check` and `start` print it."""
    nnn = doc.path.stem[:3]
    return (
        f"Files touch {', '.join(paths)}, which design/{doc.path.stem} governs, but design: does not name it — "
        f"name it in design:, or write in the Decision log: design/{nnn} not needed: <reason>"
    )


class Checker:
    def __init__(self, plan: Plan):
        self.plan = plan
        self.files = FilesCheck(plan.root)

    def run(self) -> tuple[list[Finding], list[str]]:
        """(problems, warnings) for this plan alone. A plan nested in its tasks is checked on its
        own; only its status reaches this plan, through the task that depends on it (REQ-006)."""
        problems, located = self._run()
        return problems, [f"{where}: {text}" if where else text for where, text in located]

    def _run(self) -> tuple[list[Finding], list[tuple[str | None, str]]]:
        """(problems, warnings), each warning as (where, text): where is "" for this plan, or None
        for a warning that already names its plan."""
        p = self.plan
        problems: list[Finding] = []
        warnings: list[str] = []
        problems += self.nesting()
        problems += self.policy()
        if not self.found_reviewers() and p.reviewers:
            warnings.append(f"reviewers not checked: no review agent found in the plugin's agents/ folder ({names.AGENTS_DIR.as_posix()})")
        # The default executor needs no check: without it the agent that holds the task carries it out.
        named = [get_path(p.policy_meta, "plan.executor.agent")] + [t.executor_field for t in p.tasks]
        if not self.found_executors() and any(isinstance(n, str) and n and n != names.DEFAULT_EXECUTOR for n in named):
            warnings.append(f"executors not checked: no executor found in the plugin's agents/ folder ({names.AGENTS_DIR.as_posix()})")
        problems += self.research()
        problems += self.route_drift()
        problems += self.root_files()
        spec_problems, spec_warnings = self.spec_doc()
        problems += spec_problems
        warnings += spec_warnings
        problems += self.design_doc()
        warnings += self.design_log()
        warnings += self.model_warnings()
        conventions_problems, conventions_warnings = self.conventions_doc()
        problems += conventions_problems
        warnings += conventions_warnings
        problems += self.plan_doc()
        if p.tasks or p.tasks_dir.is_dir():
            problems += self.tasks()
        problems += self.coverage()
        warnings += self.coverage_warnings()
        problems += self.acceptance()
        decided_problems, decided_warnings = self.decided_problems()
        problems += decided_problems
        warnings += decided_warnings
        problems += self.stamps()
        for t in p.tasks:
            if t.status == "not-started":
                before, after = self.files.before_start(p, t)
                warnings += [f"tasks/{t.name}: {text}" for text in before + after]
        for t in p.tasks:
            warnings += [f"tasks/{t.name}: {gap_warning(doc, paths)}" for doc, paths in p.design_gaps(t)]
        located: list[tuple[str | None, str]] = [("", w) for w in warnings]
        if p.depth == names.DEPTH_WARN + 1:
            located.append((None, f"{display(p.dir)}: plans are nested {p.depth} deep — past {names.DEPTH_WARN}"))
        return problems, located

    # --- documents

    def nesting(self) -> list[Finding]:
        """Every frontmatter line of a plan document that the parser skipped for its nesting: each
        would otherwise read as a field that is simply missing."""
        p = self.plan
        paths = [p.policy_path, p.research_path, p.plan_path, *(t.path for t in p.tasks)]
        paths += [d.path for folder in p.folders for d in folder.docs] + p.acceptances()
        out: list[Finding] = []
        for path in paths:
            if path.is_file():
                where = path.relative_to(p.dir).as_posix()
                out += [Finding(where, f"frontmatter {problem}") for problem in frontmatter_problems(read(path))]
        return out

    def policy(self) -> list[Finding]:
        p, w = self.plan, names.POLICY_FILE
        if not p.policy_path.exists():
            return [Finding(w, "missing — the route was never settled with the user")]
        if not p.policy_meta:
            return [Finding(w, "no frontmatter (expected type, decided, drafted and the groups plan and council)")]
        meta = p.policy_meta
        out: list[Finding] = []
        fields = flatten(meta)
        for path in names.POLICY_REQUIRED:
            if fields.get(path) in (None, ""):
                out.append(Finding(w, f"{path} is missing — every route names it; plan.py help route lists the fields"))
        for path in fields:
            if path.startswith("council.steps."):
                continue  # judged below, by council_step_problems
            # An empty block (`council:` with nothing under it) is a known group, not a field.
            if path not in names.POLICY_FIELDS and not any(f.startswith(path + ".") for f in names.POLICY_FIELDS):
                out.append(Finding(w, f"unknown field {path} — a typo, or a field this plugin does not know; plan.py help route lists the fields"))
        out += [Finding(w, m) for m in self.setting_problems({k: v for k, v in fields.items() if not k.startswith("council.steps.")})]
        steps = as_list(fields.get("plan.steps"))
        council = meta.get("council") if isinstance(meta.get("council"), dict) else {}
        if "steps" in council:
            out += [Finding(w, m) for m in self.council_step_problems(council["steps"], steps)]
        if "stops" in council:
            out += [Finding(w, m) for m in self.council_stops_problems(council["stops"])]
        if "plan.steps" in fields and not steps:
            out.append(Finding(w, "plan.steps is empty — a route has at least [research]"))
        elif steps:
            unknown = [s for s in steps if s not in names.STEPS]
            if unknown:
                out.append(Finding(w, f"plan.steps has unknown value(s) {', '.join(unknown)}; allowed: {', '.join(names.STEPS)}"))
            elif steps[0] != "research":
                out.append(Finding(w, f"plan.steps starts with {steps[0]!r} — every route starts with research"))
            elif steps != [s for s in names.STEPS if s in steps]:
                # A subsequence, not a prefix: `design`, `conventions`, `plan` and `tasks` are each optional;
                # only the order is fixed, because a task list cannot precede the plan that holds it.
                out.append(Finding(w, f"plan.steps is {steps}; the order is fixed as {names.STEPS}, though later steps may be left out"))
        decided = p.policy_meta.get("decided")
        if p.research_approved and (decided is None or str(decided) == names.PENDING):
            out.append(Finding(w, "research.md is approved but `decided:` is still pending — `plan.py approve research` records the route by date"))
        if p.research_approved:
            stamp = p.policy_meta.get(names.ROUTE_HASH_FIELD)
            if not stamp:
                out.append(Finding(w, f"policy.md has no {names.ROUTE_HASH_FIELD} — reopen research and approve it again"))
            elif str(stamp) != route_digest(read(p.policy_path)):
                out.append(Finding(w, f"route changed after it was approved — reopen research first: plan.py reopen {display(p.dir)} research --reason \"…\""))
        reviewers = get_path(meta, "plan.review.reviewers")
        out += [Finding(w, m) for m in self.reviewer_problems(reviewers, "reviewers" in (get_path(meta, "plan.review") or {}), p.review, p.reviewers, self.found_reviewers(), p.steps)]
        out += [Finding(w, m) for m in self.executor_problems(get_path(meta, "plan.executor.agent"), self.found_executors())]
        # A cold read reads written tasks and a required review reviews a finished task: on a route
        # without tasks neither has anything to act on. An invalid or missing mode already has its
        # finding above.
        if "tasks" not in p.steps:
            if p.cold_read in names.REVIEWS and p.cold_read != "none":
                out.append(Finding(w, f"plan.cold-read.mode is {p.cold_read} but the route has no tasks — a cold read reads written tasks; set it to none"))
            if p.review == "required":
                out.append(Finding(w, "plan.review.mode is required but the route has no tasks — use on-request to review a named document, or none"))
        # The default is the route policy.template.md writes (names.DEFAULT_*). Any other route says
        # why. Who reviews is not part of the default.
        default = p.steps == names.DEFAULT_STEPS and p.review == names.DEFAULT_REVIEW and p.cold_read == names.DEFAULT_COLD_READ
        if not default and not self.route_reason():
            out.append(Finding(w, f"the route differs from the template ([{', '.join(names.DEFAULT_STEPS)}], review {names.DEFAULT_REVIEW}, cold-read {names.DEFAULT_COLD_READ}) but `**Why this route:**` is empty"))
        return out

    def found_reviewers(self) -> list[str]:
        """The review agents of the plugin, read once per check run."""
        if not hasattr(self, "_found_reviewers"):
            self._found_reviewers = agents.reviewer_ids()
        return self._found_reviewers

    def found_executors(self) -> list[str]:
        """The executors of the plugin, read once per check run."""
        if not hasattr(self, "_found_executors"):
            self._found_executors = agents.executor_ids()
        return self._found_executors

    @staticmethod
    def setting_problems(fields: dict, strip: str = "") -> list[str]:
        """What is wrong with the form of the policy fields `fields` holds, keyed by their full path
        (`plan.review.mode`, `council.rounds`): a mode outside required | on-request | none, a model
        that is not one word, rounds that are not a positive number, roles that are not a list. A
        missing value is not judged here — a missing required field has its own finding. Each message
        names the path with `strip` taken off its front, as the file being checked writes it."""
        out: list[str] = []
        for path, value in fields.items():
            shown = path.removeprefix(strip)
            if value is None or value == "":
                continue
            if path in names.MODE_PATHS and value not in names.REVIEWS:
                out.append(f"{shown} is {value!r}; expected one of {', '.join(names.REVIEWS)}")
            elif path.endswith(".model") and not (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9._:-]+", value)):
                out.append(f"{shown} is {value!r}; write one word, a model name or inherit")
            elif path == "council.rounds" and not (isinstance(value, int) and value > 0):
                out.append(f"{shown} is {value!r}; write a positive number of rounds")
            elif path == "council.roles" and not isinstance(value, list):
                out.append(f"{shown} is {value!r}; write it as a list, [architect, skeptic, ...]")
        return out

    @staticmethod
    def council_step_problems(steps_value, plan_steps: list[str]) -> list[str]:
        """What is wrong with the policy's `council.steps`: a key that is not a step, a value that is
        neither `auto`, `manual` nor a map of mode, roles and rounds, a map of the wrong form, and
        `auto` for a step the route does not take. `manual` is never wrong."""
        if not isinstance(steps_value, dict):
            if steps_value is None or steps_value == "":
                return []  # an empty `steps:` line: every step is manual
            return [f"council.steps is {steps_value!r}; write a block with one line per step"]
        out: list[str] = []
        for step, value in steps_value.items():
            where = f"council.steps.{step}"
            if step not in names.COUNCIL_STEPS:
                out.append(f"{where} is not a step — one of {', '.join(names.COUNCIL_STEPS)}")
                continue
            if isinstance(value, dict):
                for key in value:
                    if key not in ("mode", "roles", "rounds"):
                        out.append(f"{where}.{key} is not read — a step's map holds mode, roles and rounds")
                mode = value.get("mode")
                if mode is None or mode == "":
                    out.append(f"{where} has no mode; write mode: auto or mode: manual")
                elif mode not in names.COUNCIL_MODES:
                    out.append(f"{where}.mode is {mode!r}; expected auto or manual")
                roles, rounds = value.get("roles"), value.get("rounds")
                if roles is not None and not isinstance(roles, list):
                    out.append(f"{where}.roles is {roles!r}; write it as a list, [architect, skeptic, ...]")
                if rounds is not None and not (isinstance(rounds, int) and not isinstance(rounds, bool) and rounds > 0):
                    out.append(f"{where}.rounds is {rounds!r}; write a positive number of rounds")
            elif value in names.COUNCIL_MODES:
                mode = value
            else:
                out.append(f"{where} is {value!r}; write auto, manual or a map {{mode: auto, roles: [...], rounds: N}}")
                continue
            needed = names.COUNCIL_STEP_NEEDS[step]
            if mode == "auto" and needed not in plan_steps:
                out.append(f"{where} is auto but the route has no {needed} step — a step runs on its own only when the route takes it")
        return out

    @staticmethod
    def council_stops_problems(value) -> list[str]:
        """What is wrong with the policy's `council.stops`: not a list, or an item that is not a stop.
        `[]` is valid: an auto step then stops only where it always does. A blank line is the
        default, as for every setting."""
        if value is None or value == "":
            return []
        if not isinstance(value, list):
            return [f"council.stops is {value!r}; write it as a list, [disagreed, gaps, ...]"]
        return [f"council.stops: {x} is not a stop — one of {', '.join(names.STOPS)}" for x in value if x not in names.STOPS]

    @staticmethod
    def reviewer_problems(raw: object, present: bool, mode: str, ids: list[str], found: list[str], steps: list[str]) -> list[str]:
        """What is wrong with a `review.reviewers` list (policy or task): `raw` is the value as the file
        holds it, `present` whether the file holds the key. Outside a plugin nothing is found: then
        neither the names nor an empty set under `review.mode: required` can be judged — the review
        runs by the concerns of references/review.md — and `check` warns that it did not look.
        A reviewer whose id holds `spec` needs a spec or conventions step in the route; that is judged inside a
        plugin or not, for the ids this file writes."""
        out: list[str] = []
        if present and raw is not None and not isinstance(raw, list):
            out.append(f"review.reviewers is {raw!r}; write it as a list, [planning-review-<concern>, ...]")
        if isinstance(raw, list) and "spec" not in steps and "conventions" not in steps:
            for name in (str(n) for n in raw):
                if names.needs_spec_or_conventions(name):
                    out.append(f"reviewers names {name}, which needs a spec or conventions step, but steps has neither — add spec or conventions to steps or leave {name} out (plan.py help route)")
        if not found:
            return out
        for name in ids:
            if name not in found:
                out.append(f"reviewers names {name}, which is not a review agent in the plugin's agents/ — removed or renamed? (plan.py reviewers)")
        if mode == "required" and not ids:
            out.append("review.mode is required but review.reviewers is empty")
        return out

    @staticmethod
    def executor_problems(value: object, found: list[str]) -> list[str]:
        """What is wrong with an `executor` value (policy or task). A missing or blank field
        (None, or an empty quoted string) means the default, as `Plan.executor` reads it; `main`
        (the agent that holds the plan) needs no agent file. Anything else must be one name; that name is judged against the plugin's executors only when some
        are found — outside a plugin there is nothing to judge against, and `run` warns about a
        named one."""
        if value is None or value == "":
            return []
        if not isinstance(value, str) or not value.strip():
            return [f"executor.agent is {value!r}; write one name: main, planning-executor or planning-executor-<kind> (plan.py executors)"]
        if value == names.MAIN_EXECUTOR or not found or value in found:
            return []
        return [f"executor names {value}, which is not an executor in the plugin's agents/ — removed or renamed? (plan.py executors)"]

    @staticmethod
    def changed_since_approval(where: str, doc: Document, plan: Path | None = None, which: str | None = None) -> list[Finding]:
        """A finding when an approved document carries no approval hash, or the text its gate
        approves no longer matches the hash its approval wrote. The reopen hint names `which` when
        given, else `where` without `.md`."""
        stamp = doc.meta.get(names.APPROVED_HASH_FIELD)
        if not (doc.approved or doc.status in (names.SUPERSEDED, names.DEPRECATED)) or not doc.exists:
            return []
        if not stamp:
            if doc.approved:
                return [Finding(where, f"approved without {names.APPROVED_HASH_FIELD} — its gate did not pass through plan.py; set status: draft and approve it again")]
            return []
        if doc.digest() == str(stamp):
            return []
        ref = which if which is not None else where.removesuffix(".md")
        message = f'changed after it was approved — reopen it first: plan.py reopen <plan-dir> {ref} --reason "…"'
        return [Finding(where, message, kind="changed", plan=plan)]

    def reopened(self, where: str, doc: Document, skipped: str) -> list[Finding]:
        """A draft document that later documents already rest on: reopened on purpose, or a skipped gate.

        Reopened counts only for a document that was approved once by the script (it still carries
        the approval hash, which `reopen` keeps): a `reopened:` line typed onto a draft that never
        passed its gate is still a skipped gate.
        """
        date = doc.reopened_on
        if date is None or not doc.approved_once:
            return [Finding(where, skipped)]
        return [Finding(where, f"reopened on {date} — change it, disclose it and put it to the user's gate", kind="reopened", plan=self.plan.dir)]

    def reopen_logged(self, where: str, doc: Document) -> list[Finding]:
        """`reopened` set while the document's Revision Log has no Reopened row."""
        if doc.reopened_on is None:
            return []
        found = re.search(r"^##\s+" + names.REVISION_HEADING_RE + r"\s*$(.*?)(?=^##\s|\Z)", doc.body, re.M | re.S)
        log = found.group(1) if found else ""
        if any(len(r) > 1 and r[1] == "Reopened" for r in table_rows(log)):
            return []
        return [Finding(where, "reopened is set but its Revision Log has no Reopened row")]

    def doc_state(self, where: str, doc: Document, later_exist: bool, skipped: str, changed: bool = True, which: str | None = None) -> list[Finding]:
        """The approval state of one plan document: a draft that later documents already rest on
        (reopened on purpose, or `skipped` — also when the file is missing), a reopen with no
        Revision Log row, and, when `changed`, an approved body that no longer matches its hash.
        `where` is the name findings carry; it must be the `plan.py reopen` argument plus `.md`,
        because the change finding builds its reopen hint from it — unless `which`, the reopen
        argument, is given."""
        out: list[Finding] = []
        if later_exist and not doc.approved:
            out += self.reopened(where, doc, skipped) if doc.exists else [Finding(where, skipped)]
        out += self.reopen_logged(where, doc)
        if changed:
            out += self.changed_since_approval(where, doc, plan=self.plan.dir, which=which)
        return out

    def route_reason(self) -> str:
        body = self.plan.policy_body
        at = body.find(names.ROUTE_REASON)
        if at == -1:
            return ""
        line = body[at + len(names.ROUTE_REASON) :].split("\n", 1)[0].strip()
        return "" if line.startswith("[") else line

    def research(self) -> list[Finding]:
        p, w = self.plan, names.RESEARCH_FILE
        if not p.research_path.exists():
            return [Finding(w, "missing — every route starts with research")]
        if not p.research_meta:
            return [Finding(w, "no frontmatter (expected type/plan/status/confidence/brief/updated/drafted)")]
        out: list[Finding] = []
        meta = p.research_meta
        if meta.get("status") not in names.DOC_STATUSES:
            out.append(Finding(w, f"status is {meta.get('status')!r}; expected draft or approved"))
        if meta.get("confidence") not in names.CONFIDENCE:
            out.append(Finding(w, f"confidence is {meta.get('confidence')!r}; expected one of {', '.join(names.CONFIDENCE)}"))
        if p.research_approved and meta.get("confidence") == "Low":
            out.append(Finding(w, "approved with confidence Low — Low means research is not finished"))
        if p.research_approved and (left := placeholder_lines(p.research_body)):
            out.append(Finding(w, f"approved but still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}"))
        brief = meta.get("brief")
        if brief not in (None, "none") and not (p.dir / str(brief)).is_file():
            out.append(Finding(w, f"brief is {brief!r}, which does not exist"))
        if names.NESTED_RE.match(p.name) and brief in (None, "none"):
            out.append(Finding(w, "this plan lives in a task folder but has no `brief: ../task.md`"))
        later = bool(p.spec.docs) or bool(p.design.docs) or bool(p.conventions.docs) or p.plan_path.exists() or bool(p.tasks)
        skipped = "still draft, but spec/, design/, conventions/, plan.md or task folders already exist — the research gate was skipped"
        out += self.doc_state(w, p.document("research"), later, skipped)
        if "spec" in p.steps:
            pass  # the requirements live in the spec files (Q82 A); spec_doc warns about REQ ids left here
        elif (p.plan_path.exists() or p.tasks) and not p.req_section.strip():
            out.append(Finding(w, f"no section {names.REQ_SECTION!r} — the heading was renamed, so coverage is silently empty"))
        elif (p.plan_path.exists() or p.tasks) and not p.reqs:
            out.append(Finding(w, f"section {names.REQ_SECTION!r} declares no **REQ-NNN** id, so nothing can be traced"))
        return out

    def root_files(self) -> list[Finding]:
        """Every entry of the plan folder that is not a plan document, a verdict file or one of the
        plan's folders. Dotfiles are left alone, and nothing inside out/ is read."""
        files = {names.POLICY_FILE, names.RESEARCH_FILE, names.PLAN_FILE}
        folders = {names.SPEC_DIR, names.DESIGN_DIR, names.CONVENTIONS_DIR, names.TASKS_DIR, names.COUNCIL_DIR, names.OUT_DIR}
        out: list[Finding] = []
        for entry in sorted(self.plan.dir.iterdir(), key=lambda e: e.name):
            name = entry.name
            if name.startswith("."):
                continue
            if entry.is_dir():
                if name in folders:
                    continue
            elif name in files or fnmatch.fnmatch(name, names.ACCEPT_GLOB):
                continue
            out.append(Finding(name + ("/" if entry.is_dir() else ""), "not a plan document — a file made from the plan (a report, an export) goes in out/"))
        return out

    def route_drift(self) -> list[Finding]:
        p = self.plan
        out: list[Finding] = []
        if not p.policy_path.exists():
            return out
        for folder in p.folders:
            if folder.docs and folder.name not in p.steps:
                out.append(Finding(f"{folder.name}/", f"exists but the route does not include the `{folder.name}` step — the route was widened silently"))
        if p.plan_path.exists() and "plan" not in p.steps:
            out.append(Finding(names.PLAN_FILE, "exists but the route does not include the `plan` step — the route was widened silently"))
        if p.tasks and "tasks" not in p.steps:
            out.append(Finding("tasks", "task folders exist but the route does not include the `tasks` step — the route was widened silently"))
        return out

    def folder_findings(self, folder: DocFolder) -> list[Finding]:
        """What any folder step checks the same way: a `.md` whose name the step does not read as
        one of its documents, then each document's frontmatter, status and leftover slots."""
        if folder.name == names.SPEC_DIR:
            out = [Finding(f"spec/{n}", f"spec/{n}: a spec file is spec/<capability>/spec.md with its record.md beside it") for n in folder.strays]
        else:
            out = [
                Finding(f"{folder.name}/{n}", f"the name is not {folder.name_rule} — plan.py does not see it as a {folder.noun}")
                for n in folder.strays
            ]
        for d in folder.docs:
            where = folder.label(folder.ref(d))
            if not d.meta:
                out.append(Finding(where, "no frontmatter (expected type/plan/status/updated/drafted)"))
            elif d.status not in (allowed := names.DESIGN_STATUSES if folder.name == names.DESIGN_DIR else names.DOC_STATUSES):
                out.append(Finding(where, f"status is {d.status!r}; expected {' or '.join(allowed)}"))
            if d.approved and (left := placeholder_lines(d.content)):
                out.append(Finding(where, f"approved but still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}"))
        return out

    def design_doc(self) -> list[Finding]:
        """Each design decision on its own, then the design as a whole: at least one decision
        once later documents exist, and every REQ named in an approved one."""
        p = self.plan
        out: list[Finding] = []
        if "design" not in p.steps:
            return out
        folder = f"{p.design.name}/"
        # Wider than Plan.conventions_settled: any later document means the design gate was passed or a
        # decision was added since. The conventions step is settled only by plan.md on a route with plan
        # (else by tasks), because plan.md can only exist after the conventions gate.
        later = p.plan_path.exists() or bool(p.tasks)
        if later and not p.design.docs:
            out.append(Finding(folder, "plan.md or task folders exist but design/ holds no decision — the design gate was skipped"))
        out += self.folder_findings(p.design)
        for d in p.design.docs:
            where = f"{p.design.ref(d)}.md"
            skipped = f"plan.md or task folders exist but {where} is still draft — the design gate was skipped"
            # A draft that was never approved, beside a decision approved at some point (still
            # approved or reopened since): a decision added after the plan was built, not a gate skipped.
            added = later and p.design.added_later(d)
            if added:
                out.append(Finding(where, "a decision added after plan.md or tasks — the plan waits at the design step until it is approved", kind="reopened", plan=p.dir))
            # A superseded decision passed its gate and was replaced: never a draft later work rests on.
            superseded = d.status == names.SUPERSEDED
            # Rejected and deprecated decisions are settled too: never a draft later work rests on.
            out_of_force = d.status in names.OUT_OF_FORCE
            out += self.doc_state(where, d, False if added or out_of_force else later, skipped)
            heading = design_req_section(d)
            if not has_section(d.body, heading):
                out.append(Finding(where, f"no section {heading!r} — the heading was renamed, so this decision names no REQ"))
            variant = d.meta.get(names.VARIANT_FIELD)
            if variant is not None and str(variant) not in names.DESIGN_VARIANTS:
                out.append(Finding(where, f"variant is {variant!r}; expected full or light"))
            if str(variant) != "light":
                # An option row has a first cell that is neither the header, a separator (`---`, `:---:`)
                # nor empty. A light decision has one real option and weighs none.
                options = [
                    r for r in table_rows(section(d.body, names.DESIGN_OPTIONS_SECTION))
                    if r and r[0] and r[0] != "Option" and not re.fullmatch(r":?-+:?", r[0])
                ]
                if len(options) < 2:
                    out.append(Finding(where, f"{where} weighs {len(options)} option(s) under {names.DESIGN_OPTIONS_SECTION!r} — a decision weighs two or three"))
            if "spec" in p.steps and not out_of_force:
                # On a route with spec a decision names spec requirements; the gate asks no coverage of them.
                for ref in requirement_refs(section(d.body, heading)):
                    if names.REQ_ID_RE.match(ref):
                        out.append(Finding(where, f"{heading} names {ref}, a research REQ — on a route with spec a decision names spec requirements: <capability>#<requirement name>"))
                    elif (problem := p.trace_problem(ref)) is not None:
                        out.append(Finding(where, f"{heading} names {problem}"))
            own = p.design.stem_re.match(d.path.stem).group(1)
            for field in names.DESIGN_LINK_FIELDS:
                for nnn in design_links(d.meta, field):
                    if nnn == own:
                        out.append(Finding(where, f"{field} names {nnn}, the decision itself"))
                    elif p.design.by_number(nnn) is None:
                        out.append(Finding(where, f"{field} names {nnn}, which is no decision in design/"))
            if superseded and not design_links(d.meta, names.SUPERSEDED_BY_FIELD):
                out.append(Finding(where, f"status is {names.SUPERSEDED} but {names.SUPERSEDED_BY_FIELD} names no decision"))
            if superseded and not d.approved_once:
                out.append(Finding(where, f"status is {names.SUPERSEDED} but it was never approved — only an approved decision is replaced, by plan.py"))
            if d.status == names.REJECTED and d.approved_once:
                out.append(Finding(where, f"status is {names.REJECTED} but it was approved — an approved decision is deprecated, by plan.py"))
            if d.status == names.DEPRECATED and not d.approved_once:
                out.append(Finding(where, f"status is {names.DEPRECATED} but it was never approved — a draft decision is rejected, by plan.py"))
            for entry in as_list(d.meta.get(names.GOVERNS_FIELD)):
                if (problem := governs_problem(entry)) is not None:
                    out.append(Finding(where, problem))
            mode = d.meta.get(names.CONFIRMATION_FIELD)
            if mode is not None and str(mode) not in names.CONFIRMATION_MODES:
                out.append(Finding(where, f"confirmation is {mode!r}; expected rerun or manual"))
        if later and p.design.all_approved and (uncovered := p.design_uncovered):
            out.append(Finding(folder, f"{', '.join(uncovered)} from research.md named in no approved decision — the design gate holds"))
        return out

    def design_log(self) -> list[str]:
        """Warnings on design/log.md: missing, or not what plan.py would write. A warning, not a
        problem: a draft being filled differs until the next design, approve or reopen."""
        p = self.plan
        folder = p.design
        if "design" not in p.steps or not folder.docs:
            return []
        where = f"{folder.name}/{names.DESIGN_LOG}"
        if not folder.log_path.is_file():
            return [f"{where} is missing — plan.py writes it at the next design, approve or reopen of a decision"]
        lines = read(folder.log_path).rstrip("\n").split("\n")
        head = folder.log_head(p.name)
        what: list[str] = []
        if lines[: len(head)] != head:
            what.append("the header")
        rest = lines[len(head):]
        expected = [folder.log_row(d) for d in folder.docs]
        numbers: set[str] = set()
        for d, line in zip(folder.docs, expected):
            nnn = folder.stem_re.match(d.path.stem).group(1)
            numbers.add(nnn)
            if line not in rest:
                what.append(nnn)
        if any(r and re.fullmatch(r"\d{3}", r[0]) and r[0] not in numbers for r in table_rows("\n".join(rest))):
            what.append("rows of no decision")
        # Every row present and none foreign, yet not the same lines: a row twice, rows out of
        # order, or text the script does not write.
        if not what and rest != expected:
            what.append("extra lines or rows out of order")
        if not what:
            return []
        return [f"{where} differs from the decision files ({', '.join(what)}) — plan.py rewrites it at the next design, approve or reopen; never edit it by hand"]

    def spec_doc(self) -> tuple[list[Finding], list[str]]:
        """(findings, warnings) for the spec files. A draft spec file holds every later step, so once
        later documents exist one that was reopened or never approved is the gate at work, not a
        finding; and the grammar of each spec.md: the rules of openspec validate --strict
        (planlib/openspec.py) and the Priority line, on drafts and approved files alike. An INFO of
        OpenSpec is a warning, which never stops approve."""
        p = self.plan
        out: list[Finding] = []
        warnings: list[str] = []
        if "spec" not in p.steps:
            return out, warnings
        later = bool(p.design.docs) or bool(p.conventions.docs) or p.plan_path.exists() or bool(p.tasks)
        if later and not any(d.approved_once for d in p.spec.docs):
            out.append(Finding(f"{p.spec.name}/", "design/, conventions/, plan.md or task folders exist but no spec file was ever approved — the spec gate was skipped"))
        for d in p.spec.docs:
            which = p.spec.ref(d)
            where = p.spec.label(which)
            skipped = f"design/, conventions/, plan.md or task folders exist but {where} is still draft — the spec gate was skipped"
            if later and not d.approved and d.approved_once and not d.reopened_on:
                out.append(Finding(where, skipped))
            # The Revision Log and change checks; `later` is False because the draft case is decided above.
            out += self.doc_state(where, d, False, skipped, which=which)
            for issue in openspec.validate(d.content):
                text = f"line {issue.line}: {issue.message}" if issue.line is not None else issue.message
                if issue.level == "INFO":
                    warnings.append(f"{where}: {text}")
                else:
                    out.append(Finding(where, text))
            out += [Finding(where, m) for m in self.spec_rules(d.content)]
        out += self.folder_findings(p.spec)
        if any(names.REQ_RE.search(ln) for ln in p.req_section.split("\n") if names.PLACEHOLDER not in ln):
            warnings.append("research.md declares REQ-NNN, but on a route with spec requirements live in the spec files — they are not traced")
        return out, warnings

    @staticmethod
    def spec_rules(content: str) -> list[str]:
        """The plugin's own rules for a spec file, not OpenSpec's. A spec file holds ADDED
        requirements only (REQ-004), and an approved requirement changes in place after plan.py
        reopen (REQ-005), so each MODIFIED, REMOVED and RENAMED entry is a finding; an ADDED
        requirement carries **Priority**: P1, P2 or P3 (REQ-009). A value still holding a slot is
        the draft's work in progress, which approve refuses as a slot."""
        d = openspec.delta(content)
        tail = "(a rule of this plugin)"
        only = "a spec file holds ADDED requirements only"
        first = "(plan.py reopen first when the file is approved)"
        out = [f'line {b.line}: MODIFIED "{b.name}" — {only}: edit the requirement itself in place {first} {tail}' for b in d.modified]
        out += [f'line {r.line}: REMOVED "{r.name}" — {only}: delete the requirement itself {first} {tail}' for r in d.removed]
        out += [f'line {r.line}: RENAMED "{r.old}" -> "{r.new}" — {only}: rename its ### Requirement: header in place {first} {tail}' for r in d.renamed]
        for block in d.added:
            value = meta_value(block, "Priority")
            if value is None:
                out.append(f'line {block.line}: ADDED "{block.name}" has no **Priority** line — write **Priority**: P1, P2 or P3 {tail}')
            elif names.PLACEHOLDER not in value and value not in ("P1", "P2", "P3"):
                out.append(f'line {block.line}: ADDED "{block.name}": **Priority** is {value!r}; expected P1, P2 or P3 {tail}')
        for block in d.added:
            if any(ch in block.name for ch in ',|]"'):
                out.append(f'line {block.line}: ADDED "{block.name}" — a requirement name holds none of , | ] ": satisfies lists, plan.md cells and printed commands would break it {tail}')
        return out

    def conventions_doc(self) -> tuple[list[Finding], list[str]]:
        """(findings, warnings) for the conventions files. Before the step is settled a draft is simply
        work in progress; after it, a file added since or reopened by the script holds only the
        tasks that name it, which is a warning, not a problem."""
        p = self.plan
        out: list[Finding] = []
        warnings: list[str] = []
        if "conventions" not in p.steps:
            return out, warnings
        settled = p.conventions_settled
        if settled and not any(d.approved_once for d in p.conventions.docs):
            out.append(Finding(f"{p.conventions.name}/", "plan.md or task folders exist but no conventions file was ever approved — the conventions gate was skipped"))
        for d in p.conventions.docs:
            where = f"{p.conventions.ref(d)}.md"
            skipped = f"plan.md or task folders exist but {where} is still draft — the conventions gate was skipped"
            if settled and not d.approved:
                if not d.approved_once or d.reopened_on:
                    ids = [t.short for t in p.tasks_naming(d) if not t.finished]
                    warnings.append(f"{where} is draft — tasks that name it wait: {', '.join(ids) or 'none'}")
                else:
                    out.append(Finding(where, skipped))
            # The Revision Log and change checks; `later` is False because the settled case is decided above.
            out += self.doc_state(where, d, False, skipped)
            out += [Finding(where, m) for m in self.conventions_rules(d)]
        out += self.folder_findings(p.conventions)
        return out, warnings

    @staticmethod
    def conventions_rules(d: Document) -> list[str]:
        """What is wrong with the Rules table of one conventions file, drafts included: every row names a
        tier from CONVENTIONS_TIERS and an example."""
        heading = names.CONVENTIONS_RULES_SECTION
        if not has_section(d.body, heading):
            return [f"no section {heading!r} — the heading was renamed, so its rules cannot be read"]
        rows = table_rows(section(d.body, heading))
        header = next((r for r in rows if r and r[0] == "#"), None)
        if header is None:
            return ["the Rules table has no header row — the header is # | Rule | Tier | Example | Why"]
        missing = [c for c in ("Tier", "Example") if c not in header]
        if missing:
            return [f"the Rules table has no {c} column — the header is # | Rule | Tier | Example | Why" for c in missing]
        tier, example = header.index("Tier"), header.index("Example")
        out: list[str] = []
        for r in rows:
            if not any(r) or r is header or re.fullmatch(r":?-+:?", r[0]):
                continue
            if not r[0]:
                out.append("a rule row with no number in the # column — its rule cannot be named")
                continue
            value = r[tier] if tier < len(r) else ""
            # The guide writes tiers in backticks; a cell copied that way, or capitalised, is the same tier.
            word = value.strip("` ").lower()
            # A slot not yet filled is the draft's work in progress; approve refuses it as a slot. An
            # Example slot is not empty, so it needs no such skip.
            if word not in names.CONVENTIONS_TIERS and names.PLACEHOLDER not in value:
                out.append(f"rule {r[0]}: tier {value!r} is not {', '.join(names.CONVENTIONS_TIERS[:-1])} or {names.CONVENTIONS_TIERS[-1]}")
            if not (r[example] if example < len(r) else ""):
                out.append(f"rule {r[0]}: no example")
        return out

    def plan_doc(self) -> list[Finding]:
        p, w = self.plan, names.PLAN_FILE
        out: list[Finding] = []
        skipped = "task folders exist but plan.md is missing or still draft — no task was authorised"
        # The change check, like the rest below, applies only on a route with plan.
        out += self.doc_state(w, Document(p.plan_path), "plan" in p.steps and bool(p.tasks), skipped, changed="plan" in p.steps)
        if "plan" not in p.steps or not p.plan_path.exists():
            return out
        if p.plan_approved and (left := placeholder_lines(p.plan_body)):
            out.append(Finding(w, f"approved but still holds `{{{{...}}}}` on body line(s) {', '.join(map(str, left[:8]))}"))
        if not p.plan_meta:
            out.append(Finding(w, "no frontmatter (expected type/plan/status/updated/drafted)"))
        elif p.plan_meta.get("status") not in names.DOC_STATUSES:
            out.append(Finding(w, f"status is {p.plan_meta.get('status')!r}; expected draft or approved"))
        if not section(p.plan_body, names.TASK_LIST_SECTION).strip():
            out.append(Finding(w, f"no section {names.TASK_LIST_SECTION!r} — the heading was renamed, so the task list cannot be read"))
        ids = [canonical_id(r.id) for r in p.rows]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            spelled = sorted({r.id for r in p.rows if canonical_id(r.id) == dup})
            out.append(Finding(w, f"{' / '.join(spelled)} is listed more than once — task_001 and task_1 are one task"))
        for r in p.rows:
            for req in r.satisfies:
                if problem := p.trace_problem(req):
                    out.append(Finding(w, f"{r.id} satisfies {problem}"))
        return out

    # --- tasks

    def tasks(self) -> list[Finding]:
        p = self.plan
        out: list[Finding] = []
        for stray in sorted(p.tasks_dir.glob("task_*.md")):
            out.append(Finding(f"tasks/{stray.name}", "a task is a folder `task_NNN_<slug>/task.md`, not a file"))
        for t in p.tasks:
            out += self.task(t)
            twins = [o.name for o in p.tasks if o is not t and o.id == t.id]
            if twins:
                out.append(Finding(f"tasks/{t.name}", f"{t.short} and {', '.join(twins)} are one task id — rename one folder"))
        # Keyed by the plan's own spelling, so task_001 and task_1 are one node.
        graph = {t.short: [p.spell(d) for d in t.task_deps] for t in p.tasks}
        for r in p.rows:
            graph.setdefault(p.spell(r.id), [p.spell(d) for d in r.depends_on])
        for cycle in find_cycles(graph):
            out.append(Finding("", "dependency cycle: " + " -> ".join(cycle)))
        return out

    @staticmethod
    def seam_problems(t: Task) -> list[str]:
        """A task still to be run: its `From earlier tasks` paragraph against `depends_on`, both ways."""
        para = t.earlier()
        if para is None:
            return [
                f'no "{names.EARLIER_LABEL}" paragraph in Context — name each task of depends_on and what '
                "this task uses from it, with file:line, or write None."
            ]
        named = {m.group(0) for m in names.TASK_REF_RE.finditer(para)}
        named_ids = {canonical_id(d) for d in named} - {t.id}
        out = [
            f"{names.EARLIER_LABEL} names {d}, which depends_on does not list — add it to depends_on and to the row in plan.md"
            for d in sorted(named)
            if canonical_id(d) in named_ids - set(t.dep_ids)
        ]
        out += [
            f"depends_on lists {d}, which {names.EARLIER_LABEL} never names — say what this task uses from it, or drop it"
            for d in t.task_deps
            if canonical_id(d) not in named_ids
        ]
        return out

    @staticmethod
    def failure_problems(t: Task) -> list[str]:
        """A task still to be run: its failure criteria, and the stub words above its Progress Log."""
        out: list[str] = []
        rows = t.failure_rows()
        if not rows and not filled(t.failure_none() or ""):
            out.append(
                "no failure criterion — add 1-3 rows IF <condition>, THEN THE SYSTEM SHALL <reaction>, "
                "the most likely first, or the line Failure modes: None — <why>"
            )
        out += [f'criterion {n} starts with IF but has no "{names.IF_THEN}"' for n, text in rows if names.IF_THEN not in text]
        for n, line in enumerate(read(t.path).split("\n"), 1):
            if line.strip() == f"## {names.PROGRESS_SECTION}":
                break
            out += [f'stub "{m.group(1)}" on line {n} — write what it stands for' for m in names.STUB_RE.finditer(line)]
        return out

    def pair_problems(self, t: Task) -> list[str]:
        """A test task and its implementation task: the test task names a task or a row; the
        implementation task depends on it and leaves the files it creates as they are."""
        p = self.plan
        out: list[str] = []
        if t.tests_for and p.task(t.tests_for) is None and p.row(t.tests_for) is None:
            out.append(f"tests-for {t.tests_for}, which is neither a task nor a row")
        for test in p.tasks:
            if not test.tests_for or canonical_id(test.tests_for) != t.id or test.status == "dropped":
                continue
            created = {Path(f.path).as_posix().lower() for f in test.files() if f.action == "create"}
            for f in t.files():
                if f.action in ("modify", "delete") and Path(f.path).as_posix().lower() in created:
                    verb = {"modify": "modifies", "delete": "deletes"}[f.action]
                    out.append(f"{verb} {f.path}, which its test task {test.short} creates — the implementation leaves its tests as they are")
            if test.id not in t.dep_ids:
                out.append(f"depends_on lacks {test.short}, its test task — the tests come first")
        return out

    def model_warnings(self) -> list[str]:
        """A task's own executor.model while it is carried out by main: the field changes nothing."""
        p = self.plan
        out: list[str] = []
        for t in p.tasks:
            model = get_path(t.meta, "executor.model")
            if t.finished or model in (None, "", names.DEFAULT_MODEL):
                continue
            if p.executor_for(t) == names.MAIN_EXECUTOR:
                out.append(f"tasks/{t.name}: executor.model {model} has no effect while executor.agent is main")
        return out

    def meta_problems(self, t: Task) -> list[str]:
        """A meta task — a split task over its parts: its depends_on lists every part, each part it
        names exists, it is never in progress, and done only when every part is."""
        p = self.plan
        out = [f"depends_on lacks {p.spell(part)}, a part of this task" for part in t.parts(p) if part not in t.dep_ids]
        out += [
            f"part {d} has no folder or row"
            for d in t.task_deps
            if canonical_id(d).startswith(t.id + ".") and p.task(d) is None and p.row(d) is None
        ]
        if t.status in ("in-progress", "in-review"):
            out.append(f"a meta task is not run, but its status is {t.status} — plan.py start its parts")
        if t.status == "done":
            out += [f"is done, but its part {state} is not finished" for state in p.blockers(t)]
        row = p.row(t.short)
        if row is not None and {canonical_id(d) for d in row.depends_on} != set(t.dep_ids):
            out.append(f"depends_on {t.task_deps} but its row in plan.md says {row.depends_on}")
        return out

    def task(self, t: Task) -> list[Finding]:
        p = self.plan
        where = f"tasks/{t.name}"
        out: list[Finding] = []
        add = lambda message: out.append(Finding(where, message))  # noqa: E731
        if not names.TASK_DIR_RE.match(t.name):
            add("folder name must be task_NNN_<kebab-slug>")
        if not t.path.is_file():
            add(f"no {names.TASK_FILE} — the folder holds no task")
            return out
        if not t.meta:
            add(f"{names.TASK_FILE} has no frontmatter — status cannot be read")
            return out
        for kind in names.DEBT_KINDS:
            if any(not text for text in t.entries(kind)):
                what = "deviated from the task and why" if kind == "Deviation" else "is left to pay back"
                add(f"a - {kind}: line says nothing — write what {what}")
        if t.status not in names.STATUSES:
            add(f"status {t.status!r} is not one of {'/'.join(names.STATUSES)}")
        if not t.deliverable:
            add("no `> deliverable` line under the H1 — a cold reader cannot tell what the task delivers")
        if not t.satisfies and t.status != "dropped":
            add("satisfies is empty — a task tracing to no requirement is scope creep")
        for req in t.satisfies:
            if problem := p.trace_problem(req):
                add(f"satisfies {problem}")
        for text in t.entries("Failed"):
            if not names.FAILED_RE.match(text):
                add(f'Failed line "{text}" is not - Failed: <#> — <output tail>; cause: <one sentence>; evidence: <file:line>')
        for text in t.entries("Model"):
            if not names.MODEL_RAISE_RE.match(text):
                add(f'Model line "{text}" is not - Model: <old> -> <new> — <why>')
        for text in t.entries("Outcome"):
            m = names.OUTCOME_RE.match(text)
            if not m or m.group("outcome") not in names.OUTCOMES:
                add(f'Outcome line "{text}" is not - Outcome: <outcome> — <summary>; by <executor-id | main> (outcomes: {", ".join(names.OUTCOMES)})')
        if t.is_meta(p):
            # A meta task is its title and its parts: none of a task's body is asked of it.
            for m in self.meta_problems(t):
                add(m)
            return out
        if t.status in ("not-started", "in-progress"):
            for message in self.failure_problems(t) + self.seam_problems(t):
                add(message)
        for key in names.TASK_BLOCKS:
            if key in t.meta and t.meta[key] is not None and not isinstance(t.meta[key], dict):
                add(f"{key} is a value, not a block — write its fields below it, two spaces in (plan.py help route)")
        # The task's blocks, by the policy path each one overrides (`review.mode` → `plan.review.mode`).
        # A task's council.steps may only keep the tasks and review steps with the user.
        task_steps = get_path(t.meta, "council.steps")
        if isinstance(task_steps, dict):
            for key, value in task_steps.items():
                if key not in names.TASK_COUNCIL_STEPS:
                    add(f"council.steps.{key} in a task: a task may set only {' and '.join(names.TASK_COUNCIL_STEPS)}")
                elif value != "manual":
                    add(f"council.steps.{key} is {value!r} in a task: a task may set only manual — whether a step runs without the user is settled at the research gate")
        own = {
            (k if k.startswith("council.") else f"plan.{k}"): v
            for k, v in flatten({b: t.meta[b] for b in names.TASK_BLOCKS if isinstance(t.meta.get(b), dict)}).items()
            if not k.startswith("council.steps.")
        }
        for path in own:
            if path.removeprefix("plan.") not in names.TASK_OVERRIDES:
                add(f"unknown field {path.removeprefix('plan.')} — a typo, or a field a task cannot override")
        for m in self.setting_problems(own, strip="plan."):
            add(m)
        if t.reviewers_field is not None or t.review_field is not None:
            raw = get_path(t.meta, "review.reviewers")
            for m in self.reviewer_problems(raw, t.reviewers_field is not None, p.review_mode(t), p.review_set(t), self.found_reviewers(), p.steps):
                add(m)
        for m in self.executor_problems(t.executor_field, self.found_executors()):
            add(m)
        for dep in t.task_deps:
            if p.task(dep) is None and p.row(dep) is None:
                add(f"depends_on {dep}, which is neither a task nor a row")
        for dep in t.plan_deps:
            if not (t.dir / dep).is_dir():
                add(f"depends_on {dep}, which is not a folder inside this task")
        if t.status != "dropped":
            for m in self.pair_problems(t):
                add(m)
        # The conventions files and design decisions the task names. A draft one is no finding here: the
        # tasks that name a draft conventions file wait on it, and a draft decision holds the whole plan.
        if t.conventions_pending and not t.finished:
            if "conventions" in p.steps:
                add("conventions is pending — name the conventions files this task follows, conventions: [conventions/<area>.md], or conventions: [] when none applies")
            else:
                add("conventions is pending, but the route has no conventions step — remove the field")
        for ref in t.conventions_refs:
            if "conventions" not in p.steps:
                add(f"conventions names {ref}, but the route has no conventions step")
            elif not names.CONVENTIONS_FILE_RE.match(ref):
                add(f"conventions names {ref!r}; an entry is conventions/<area>.md")
            elif p.conventions_doc_for(ref) is None:
                add(f"conventions names {ref}, which does not exist")
        for ref in t.design_refs:
            if "design" not in p.steps:
                add(f"design names {ref}, but the route has no design step")
            elif not names.DESIGN_STEM_RE.match(ref):
                add(f"design names {ref!r}; an entry is NNN-<slug>, the name of a file in design/ without .md")
            elif not ((path := p.design.path_for(f"design/{ref}")) is not None and path.is_file()):
                add(f"design names {ref}, which does not exist")
            elif not t.finished and (old := Document(path)).status in names.OUT_OF_FORCE:
                # A finished task was carried out under the decision in force then: not reported.
                if old.status == names.SUPERSEDED:
                    numbers = ", ".join(design_links(old.meta, names.SUPERSEDED_BY_FIELD)) or "none"
                    add(f"design names {ref}, which is superseded by {numbers} — name the decision that replaced it")
                else:
                    add(f"design names {ref}, which is {old.status} — it is not in force: remove it, or name the decision in force")
        for sub in t.nested:
            m = names.NESTED_RE.match(sub.name)
            if t.number is not None and (not m or int(m.group(1)) != t.number):
                add(f"{sub.name}: a plan inside {t.short} is named plan-{t.number:03d}-<slug>")
            if sub.name not in t.plan_deps:
                add(f"holds {sub.name} but does not depend on it")
        if not t.acceptance.strip() and t.status != "dropped":
            add("Acceptance / Verification is empty — nothing states what would prove this task")
        criteria = t.criteria()
        if criteria and t.status != "dropped":
            if not t.has_kind_column:
                add("Acceptance has no Kind column — mark each criterion check or judgement")
            else:
                for n, kind in criteria:
                    if kind not in names.KINDS:
                        add(f"criterion {n} has Kind {kind!r}; expected check or judgement")

        row = p.row(t.short)
        if row is None and "plan" in p.steps and p.plan_path.exists():
            add("has no row in plan.md section 3 — the task list is the approved artifact")
        if row is not None:
            if set(row.satisfies) != set(t.satisfies):
                add(f"satisfies {t.satisfies} but its row in plan.md says {row.satisfies}")
            if {canonical_id(d) for d in row.depends_on} != set(t.dep_ids):
                add(f"depends_on {t.task_deps} but its row in plan.md says {row.depends_on}")
            if row.dropped and t.status != "dropped":
                add(f"its row is struck as dropped but status is {t.status!r}")

        if t.status != "dropped":
            if not t.files():
                add("the Files table names no readable path — a cold reader cannot tell what to open")
            for phrase in t.leans_on_the_conversation():
                add(f'the body says "{phrase}" — it points at a conversation the executing agent has not had')

        if t.status == "in-review":
            if p.review_mode(t) != "required":
                out.append(Finding(where, "in-review, but review is not required for this task — plan.py done (or plan.py start it back)", "in-review", p.dir))
            if t.review_set_ids() is None:
                out.append(Finding(where, "in-review without a `- Review set:` line — the status was set by hand; plan.py start, then plan.py review", "in-review", p.dir))
        if t.status == "done":
            if not t.has_filled_line("Verified"):
                add("status is done but the Progress Log has no filled `- Verified:` entry")
            if p.review_mode(t) == "required" and not t.has_filled_line("Review"):
                add("status is done but the Progress Log has no filled `- Review:` entry (review: required)")
            for n in t.unjudged():
                add(f"is done, but judgement criterion {n} has no judgement line under - Verified:")
            # blockers(), not waits(), on purpose: a finished task whose conventions file is reopened
            # later is not an error here; what such a change means for finished work is decided
            # where change proposals are made.
            for state in p.blockers(t):
                add(f"is done, but its dependency {state} is not finished")
            out += self.files.verify(t, where)
        return out

    def coverage(self) -> list[Finding]:
        """WHEN a requirement exists that no task and no listed row carries."""
        p = self.plan
        if "tasks" not in p.steps or not p.trace_ids:
            return []
        if not p.tasks and not p.plan_path.exists():
            return []
        if "plan" not in p.steps:
            # Without plan.md the tasks are written one at a time, so a requirement no task carries yet
            # is the next task to write, not a fault: status and ready name it, and the plan is not
            # finished while one is left.
            return []
        out: list[Finding] = []
        for req in p.uncarried_reqs():
            sr = p.spec_requirements.get(req)
            if sr is not None and sr.priority == "P3":
                continue  # a warning: accept may defer it (coverage_warnings)
            where = p.spec.label(p.spec.ref(sr.doc)) if sr is not None else names.RESEARCH_FILE
            out.append(Finding(where, f"{req} is defined but no task carries it"))
        return out

    def coverage_warnings(self) -> list[str]:
        """A P3 spec requirement no task and no listed row carries: not a finding, since accept may
        defer it with its reason and the user's words (REQ-009, Q84 A). The same early returns as
        `coverage`."""
        p = self.plan
        if "tasks" not in p.steps or not p.trace_ids or (not p.tasks and not p.plan_path.exists()) or "plan" not in p.steps:
            return []
        out: list[str] = []
        for req in p.uncarried_reqs():
            sr = p.spec_requirements.get(req)
            if sr is not None and sr.priority == "P3":
                label = p.spec.label(p.spec.ref(sr.doc))
                out.append(f"{label}: {req} (P3) is carried by no task — defer it at accept with its reason and the user's words, or add a task")
        return out

    def acceptance(self) -> list[Finding]:
        """WHEN a verdict claims more than its own table shows. NOT ACCEPTED claims nothing."""
        out: list[Finding] = []
        for path in self.plan.acceptances():
            meta, body = parse_frontmatter(read(path))
            verdict = meta.get("verdict")
            w = path.name
            if verdict not in names.VERDICTS:
                out.append(Finding(w, f"verdict is {verdict!r}; expected one of {', '.join(names.VERDICTS)}"))
                continue
            final = section(body, names.ACCEPT_REVIEW_SECTION).split("\n")
            reviewed = any(ln.strip().startswith("- Review:") and filled(ln.strip()[len("- Review:") :]) for ln in final)
            if self.plan.step_mode("accept") == "auto" and (reviewed or verdict != "NOT ACCEPTED"):
                decided = [d.point for ln in final if (d := parse_decided(ln))]
                for r in self.plan.reviewers:
                    if f"final-review {r}" not in decided:
                        out.append(Finding(w, f"the accept step is automatic — section 5 has no Decided final-review line for {r}"))
            if verdict == "NOT ACCEPTED":
                continue
            if left := placeholder_lines(body):
                out.append(Finding(w, f"verdict is {verdict} but `{{{{...}}}}` remain on body line(s) {', '.join(map(str, left[:8]))}"))
            if self.plan.setting("plan.review.mode") == "required" and not any(
                ln.strip().startswith("- Review:") and ln.strip()[len("- Review:"):].strip()
                for ln in section(body, names.ACCEPT_REVIEW_SECTION).split("\n")
            ):
                out.append(Finding(w, f"verdict is {verdict} but ## {names.ACCEPT_REVIEW_SECTION} has no filled - Review: line (review.mode: required) — plan.py final-review"))
            # Section 7: every Deviation and Debt line of the tasks in scope, as they stand now (REQ-019).
            try:
                in_scope = self.plan.scope_tasks(path.stem[len("acceptance-") :])
            except Refused:
                in_scope = None
            if in_scope is not None:
                listed = section(body, names.ACCEPT_DEBT_SECTION)
                for line in self.plan.debt_lines(in_scope):
                    if line not in listed:
                        out.append(Finding(w, f'verdict is {verdict} but section 7 lacks "{line}" — add each Deviation and Debt line of the tasks in scope'))
            scope = section(body, names.ACCEPT_SECTION)
            if not scope.strip():
                out.append(Finding(w, f"no section {names.ACCEPT_SECTION!r} — the heading was renamed, so no row can be read"))
                continue
            rows = [r for r in table_rows(scope) if r[0] not in ("REQ", "") and not r[0].startswith("---")]
            if not rows:
                out.append(Finding(w, f"verdict is {verdict} but the scope table has no requirement rows"))
            elif verdict == "ACCEPTED":
                deferred = [r for r in rows if r[-1].strip("* ").upper().startswith("DEFERRED")]
                failing = [r[0] for r in rows if r not in deferred and r[-1].strip("* ").upper() != "PASS"]
                if failing:
                    out.append(Finding(w, f"verdict is ACCEPTED but {', '.join(failing)} is not PASS"))
                deferrable = self.plan.deferrable()
                for r in deferred:
                    ref = r[0].strip(" `")
                    if not names.DEFERRED_RE.match(r[-1].strip("* ")):
                        out.append(Finding(w, f'verdict is ACCEPTED but {ref} is DEFERRED without its reason and the user\'s words — DEFERRED — <reason>; user <YYYY-MM-DD> — "<words>"'))
                    elif ref not in deferrable:
                        out.append(Finding(w, f"verdict is ACCEPTED but {ref} is DEFERRED — only a P3 requirement that no finished task carries may be deferred"))
                if path.stem == "acceptance-all":
                    named = {r[0].strip(" `") for r in rows}
                    for ref in deferrable:
                        if ref not in named:
                            out.append(Finding(w, f"verdict is ACCEPTED but {ref} (P3) is carried by no finished task and has no DEFERRED row"))
                # Section 6: a PASS row per decision whose Confirmation is rerun (REQ-016).
                confirmed = {
                    r[0].strip(" `")
                    for r in table_rows(section(body, names.ACCEPT_DECISIONS_SECTION))
                    if r and r[-1].strip("* ").upper() == "PASS"
                }
                for doc in self.plan.rerun_decisions():
                    if f"design/{doc.path.stem}" not in confirmed:
                        out.append(Finding(w, f"verdict is ACCEPTED but design/{doc.path.stem} has no PASS row in section 6 — rerun its Confirmation here"))
        return out

    def decided_items(self) -> list[tuple[str, str, Task | None, str, str]]:
        """Every Decided line of the plan as (file, line, its task, its place, the stage its council
        session must have), the place being `task`, `document` or `accept`: each task's Progress
        Log, the Revision Log of research.md, plan.md, each design decision and each conventions file
        (never design/log.md), and section 5 of each acceptance file."""
        p = self.plan
        out: list[tuple[str, str, Task | None, str, str]] = []
        for t in p.tasks:
            rel = t.path.relative_to(p.dir).as_posix()
            out += [(rel, line, t, "task", t.id) for _, line in t.decided_lines()]
        documents = [(Document(p.research_path), "research-gate"), (Document(p.plan_path), "plan-gate")]
        for f in p.folders:
            for d in f.docs:
                # design/001-x.md is design-001-gate, conventions/naming.md conventions-naming-gate,
                # spec/identity/user-auth/spec.md spec-identity.user-auth-gate (its rows are record.md's)
                if f.name == names.DESIGN_DIR:
                    stem = d.path.stem.split("-", 1)[0]
                elif f.name == names.SPEC_DIR:
                    stem = f.capability(d).replace("/", ".")
                else:
                    stem = d.path.stem
                documents.append((d, f"{f.name}-{stem}-gate"))
        for doc, stage in documents:
            if doc.exists:
                rel = doc.path.relative_to(p.dir).as_posix()
                out += [(rel, line, None, "document", stage) for _, line in doc.decided_rows()]
        for path in p.acceptances():
            scope = path.stem[len("acceptance-") :]
            final = section(parse_frontmatter(read(path))[1], names.ACCEPT_REVIEW_SECTION)
            out += [(path.name, ln.strip(), None, "accept", f"accept-{scope}-review") for ln in final.split("\n") if ln.strip().startswith(f"- {names.DECIDED_LINE}:")]
        return out

    def known_agents(self) -> set[str] | None:
        """The ids of every agent of the plugin, or None when there is no agents/ folder."""
        folder = agents.agents_dir()
        if folder is None or not folder.is_dir():
            return None
        return {f.name[: -len(agents.SUFFIX)] for f in folder.glob(f"*{agents.SUFFIX}")}

    @staticmethod
    def point_problem(d: Decided, place: str) -> str | None:
        """What is wrong with a Decided line's point and option, written in `place` (`task`,
        `document`, `accept`), or None."""
        first, _, argument = d.point.partition(" ")
        point = names.DECISION_POINTS.get(first)
        if point is None:
            return f"{first} is not a decision point"
        options, _, takes_argument = point
        if first not in names.DECISION_PLACES[place]:
            home = next(k for k, points in names.DECISION_PLACES.items() if first in points)
            return f"a {first} decision belongs in {names.DECISION_PLACE_TEXT[home]}, not {names.DECISION_PLACE_TEXT[place]}"
        if takes_argument and not argument:
            return f"{first} needs {'a number from 1' if first == 'findings' else 'a reviewer id'}"
        if not takes_argument and argument:
            return f"{first} takes no argument"
        if first == "findings" and not (argument.isdigit() and int(argument) >= 1):
            return "findings needs a number from 1"
        if d.option not in options:
            return f"{d.option} is not an option of {first} ({', '.join(options)})"
        return None

    @staticmethod
    def agent_problems(d: Decided, known: set[str] | None) -> list[str]:
        """Who decided: never main, and each an agent of the plugin when its agents are known."""
        out = ["Decided line by main: a decision at an automatic step is the council's or the user's"] if "main" in d.agents else []
        if known is not None:
            out += [f"Decided line names {a}, which is not an agent of the plugin" for a in d.agents if a != "main" and a not in known]
        return out

    def decided_problems(self) -> tuple[list[Finding], list[str]]:
        """(problems, warnings) of every Decided line of the plan: its form, its point and option, who
        decided (never main; an agent of the plugin), and for a council line its closed session of
        the right stage and the majority it records. A well-formed council line at a manual step is
        a warning — the user may have run a council by hand; a user line is accepted at any step."""
        known = self.known_agents()
        problems: list[Finding] = []
        warnings: list[str] = []
        council_lines = False
        for where, line, task, place, stage in self.decided_items():
            d = parse_decided(line)
            if d is None:
                problems.append(Finding(where, f"Decided line does not match its form: {line}"))
                continue
            council_lines = council_lines or not d.user
            first = d.point.partition(" ")[0]
            wrong = self.point_problem(d, place)
            own = [f"Decided {d.point} — {d.option}: {wrong}; the points and options are planning-council's decision points"] if wrong else []
            own += self.agent_problems(d, known)
            if d.session is not None:
                # a task point's session is task_<id>-<suffix>; a gate's and a final review's, the stage itself;
                # not compared while the point is wrong
                expected = None if wrong else (f"{stage}-{names.DECISION_POINTS[first][1]}" if place == "task" else stage)
                own += self.decided_session_problems(d, expected)
            problems += [Finding(where, f"{text} — {line}") for text in own]
            if own or d.user:
                continue
            step = names.DECISION_STEP.get(first) or stage.removesuffix("-gate").split("-", 1)[0]
            if self.plan.step_mode(step, task) == "manual":
                warnings.append(f"{where}: Decided line at a manual step: {line}")
        if known is None and council_lines:
            warnings.append("Decided agents not checked: no agents/ folder found")
        return problems, warnings

    def decided_session_problems(self, d: Decided, expected: str | None) -> list[str]:
        """What is wrong with the council session a Decided line names:

        - it is not a folder right under the plan's council/: its path is not exactly
          council/<folder> (council/01-../../x has four parts; council/01-a/ has three), or it
          resolves elsewhere (a backslash path);
        - it is missing;
        - it is not closed;
        - its stage is not `expected` (task ids compared canonically; not compared when None);
        - it records no majority the line claims.
        """
        root = (self.plan.dir / names.COUNCIL_DIR).resolve()
        folder = (self.plan.dir / d.session).resolve()
        # Count the parts: `..` after a folder collapses on resolve (council/01-../../x becomes
        # council/x), so the resolved parent alone lets such a path through.
        if len(d.session.split("/")) != 2 or folder.parent != root:
            return [f"Decided line names {d.session}, which is not a session folder of {names.COUNCIL_DIR}/"]
        if not folder.is_dir():
            return [f"Decided line names {d.session}, which does not exist"]
        out = []
        result = folder / "result.md"
        meta, body = parse_frontmatter(read(result)) if result.is_file() else ({}, "")
        if meta.get("status") != "closed":
            out.append(f"Decided line names {d.session}, which is not closed")
        stage = re.sub(r"^\d{2}-", "", folder.name)
        if expected is not None and canonical_stage(stage) != canonical_stage(expected):
            out.append(f"Decided line names {d.session}, whose stage is {stage}, not {expected}")
        if d.round is not None:
            sources = {r[2] for r in table_rows(section(body, "Resolutions")) if len(r) >= 3}
            if f"council majority round {d.round}" not in sources:
                out.append(f"Decided line names {d.session}, which records no council majority round {d.round}")
        return out

    def stamps(self) -> list[Finding]:
        """WHEN a plan file lacks the stamp drafts.py writes: it was written around the script.

        A presence check, deliberately: it catches a file written by hand from memory, not one
        whose author copied the stamp line on purpose.
        """
        out: list[Finding] = []
        for path in self.plan.documents():
            meta, _ = parse_frontmatter(read(path))
            stamp = meta.get(names.DRAFT_FIELD)
            if not (isinstance(stamp, str) and names.DATE_RE.match(stamp)):
                rel = path.relative_to(self.plan.dir).as_posix()
                out.append(Finding(rel, f"no `{names.DRAFT_FIELD}:` stamp — the file was not created by plan.py; recreate it with the plan.py command for it and move its content in"))
        return out


def branch_problems(plan_dir: Path) -> list[Finding]:
    """The findings that stop work in the plan at `plan_dir`: its own check, then the check of each
    plan it is nested in, nearest first, each run on its own (REQ-006, Q79 A). A finding of a plan
    above this one has that plan's folder in front of its `where`."""
    problems, _ = Checker(Plan(plan_dir)).run()
    for up in plan_dir.resolve().parents:
        if not (up.name.startswith(names.PLAN_DIR_PREFIX) and (up / names.POLICY_FILE).is_file()):
            continue
        found, _ = Checker(Plan(up)).run()
        prefix = display(up)
        problems += [Finding(f"{prefix}/{f.where}" if f.where else prefix, f.message, f.kind, f.plan) for f in found]
    return problems
