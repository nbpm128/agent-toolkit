"""`plan.py stats`: where a plan's work was hard, read from its files and nothing else.

Per task: review rounds (`- Review set:` lines), failed proofs (`- Failed:`), blocks (`- Blocked:`),
re-handoffs (runs beyond the first, counted by the start lines) and model raises (`- Model:`).
Per plan: the `Reopened` rows of each document's Revision Log and the Decision log rows whose
Source starts `default:`. Nested plans follow as blocks of their own. Nothing is written.
"""

from __future__ import annotations

import re

from . import names
from .markdown import read, section, table_rows
from .model import Plan, Task

COLUMNS = ("review rounds", "failed", "blocks", "re-handoffs", "model raises")


def counts_of(t: Task) -> tuple[int, ...]:
    starts = sum(1 for ln in t.progress.split("\n") if names.START_RE.match(ln.strip()))
    return (
        len(t.entries(names.REVIEW_SET_LINE)),
        len(t.entries("Failed")),
        len(t.entries("Blocked")),
        max(starts - 1, 0),
        len(t.entries("Model")),
    )


def reopens(text: str) -> int:
    """The `Reopened` rows of a document's Revision Log."""
    found = re.search(r"^##\s+" + names.REVISION_HEADING_RE + r"\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    return sum(1 for r in table_rows(found.group(1) if found else "") if len(r) > 1 and r[1] == "Reopened")


def defaults(t: Task) -> int:
    """The Decision log rows of a task whose Source (the last cell) starts with `default:`."""
    return sum(1 for r in table_rows(section(t.body, "Decision log")) if r and r[-1].startswith("default:"))


class Stats:
    def __init__(self, plan: Plan):
        self.plan = plan

    def lines(self) -> list[str]:
        p = self.plan
        tasks = p.ordered(p.tasks)
        out = [f"stats: {p.name} — {len(tasks)} task(s)"]
        if not tasks:
            out.append("No tasks.")
        else:
            out.append("| task | " + " | ".join(COLUMNS) + " |")
            out.append("|---" * (len(COLUMNS) + 1) + "|")
            total = [0] * len(COLUMNS)
            for t in tasks:
                counts = counts_of(t)
                total = [a + b for a, b in zip(total, counts)]
                if any(counts):
                    out.append(f"| {t.short} | " + " | ".join(map(str, counts)) + " |")
            out.append("| total | " + " | ".join(map(str, total)) + " |")
        docs = [p.research_path, p.plan_path] + [d.path for d in p.spec.docs] + [d.path for d in p.design.docs] + [d.path for d in p.conventions.docs]
        found = [(path, n) for path in docs if path.is_file() and (n := reopens(read(path)))]
        out.append("reopens:")
        out += [f"  {path.relative_to(p.dir).as_posix()}: {n}" for path, n in found] or ["  None."]
        held = [(t.short, n) for t in tasks if (n := defaults(t))]
        count = sum(n for _, n in held)
        out.append(f"default: decisions: {count}" + (f" ({', '.join(f'{s} {n}' for s, n in held)})" if count else ""))
        for t in tasks:
            for sub in t.nested:
                out.append(f"nested {t.short} › {sub.name}:")
                out += [f"  {line}" for line in Stats(Plan(sub)).lines()]
        return out


__all__ = ["Stats"]
