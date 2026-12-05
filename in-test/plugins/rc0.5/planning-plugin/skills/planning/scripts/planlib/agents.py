"""The plugin's agents that a plan names: review agents and executors, both found by file name in
the plugin's agents/ folder.

- A review agent is `planning-review-<concern>.agent.md`; each reviews one concern.
- An executor is `planning-executor.agent.md` or `planning-executor-<kind>.agent.md`; each carries
  out a written task, the `<kind>` ones for one kind of work.

The skill lists no agent by name: adding a reviewer or an executor is adding a file. Its ID is the
file name without `.agent.md` (the generator holds the frontmatter `name` to the same value), and
`description` says what it does, so the agent can pick one for a task.

The folder counts only inside a plugin: two levels above the skill sits a `plugin.json`. A skill
installed on its own (for example under `.claude/skills/`) would otherwise adopt whatever agent
files lie in the folder beside it; there both sets are empty instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import names
from .markdown import parse_frontmatter

SUFFIX = ".agent.md"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")  # an ID is written into `reviewers: [...]` and `executor:`; no `,`, `]` or `#`
NONE_FOUND_REVIEWERS = "none found — review by the concerns in references/review.md"
NONE_FOUND_EXECUTORS = "none found — the task is carried out by the agent that holds it"
MAIN_LINE = "main — the agent that holds the plan carries the task out itself"


@dataclass(frozen=True)
class Agent:
    id: str
    description: str
    path: Path


def agents_dir() -> Path | None:
    """The plugin's agents/ folder, or None outside a plugin."""
    folder = names.AGENTS_DIR
    return folder if (folder.parent / names.PLUGIN_MANIFEST).is_file() else None


def found(prefix: str, exact: str | None = None, folder: Path | None = None) -> list[Agent]:
    """The agents whose ID starts with `prefix`, and the one whose ID is `exact` when given."""
    folder = agents_dir() if folder is None else folder
    if folder is None or not folder.is_dir():
        return []
    out: list[Agent] = []
    for path in folder.glob(f"*{SUFFIX}"):
        aid = path.name[: -len(SUFFIX)]
        if not ID_RE.match(aid) or not (aid.startswith(prefix) or aid == exact):
            continue
        meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        # One line of printable text: the list is read by an agent, as data.
        description = "".join(ch for ch in " ".join(str(meta.get("description") or "").split()) if ch.isprintable())
        out.append(Agent(aid, description[:300], path))
    return sorted(out, key=lambda a: a.id)


def reviewers(folder: Path | None = None) -> list[Agent]:
    return found(names.REVIEWER_PREFIX, folder=folder)


def executors(folder: Path | None = None) -> list[Agent]:
    # The dash keeps an unrelated name such as `planning-executorx` out of the set.
    return found(names.EXECUTOR_PREFIX + "-", exact=names.EXECUTOR_PREFIX, folder=folder)


def reviewer_ids(folder: Path | None = None) -> list[str]:
    return [a.id for a in reviewers(folder)]


def executor_ids(folder: Path | None = None) -> list[str]:
    return [a.id for a in executors(folder)]


def render_reviewers(folder: Path | None = None) -> list[str]:
    return [f"{a.id} — {a.description}" for a in reviewers(folder)] or [NONE_FOUND_REVIEWERS]


def render_executors(folder: Path | None = None) -> list[str]:
    return [MAIN_LINE] + ([f"{a.id} — {a.description}" for a in executors(folder)] or [NONE_FOUND_EXECUTORS])
