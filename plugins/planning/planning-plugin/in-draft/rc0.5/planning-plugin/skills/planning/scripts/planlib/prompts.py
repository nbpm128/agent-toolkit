"""The prompt library: every `.md` file in the skill's prompts/ folder.

A prompt carries a rule that is not part of the planning flow. The skill knows nothing of what a
prompt says; it lists them and prints them. Frontmatter is `name` (the file stem) and
`description` (when to use it). Adding a prompt is adding a file; nothing else changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import names
from .markdown import parse_frontmatter, read
from .model import Refused


@dataclass(frozen=True)
class Prompt:
    name: str
    description: str
    path: Path
    text: str


class PromptLibrary:
    def __init__(self, folder: Path = names.PROMPTS_DIR):
        self.folder = folder

    def files(self) -> list[Path]:
        return sorted(self.folder.glob("*.md")) if self.folder.is_dir() else []

    def all(self) -> list[Prompt]:
        out: list[Prompt] = []
        for path in self.files():
            text = read(path)
            meta, _ = parse_frontmatter(text)
            out.append(Prompt(str(meta.get("name") or path.stem), str(meta.get("description") or ""), path, text))
        return out

    def get(self, name: str) -> Prompt:
        for prompt in self.all():
            if prompt.name == name:
                return prompt
        known = ", ".join(p.name for p in self.all()) or "(none)"
        raise Refused(f"no prompt {name!r}. Known: {known}")

    def validate(self) -> list[str]:
        """Problems with the library itself, reported as warnings: they are the skill's, not the plan's."""
        out: list[str] = []
        names: dict[str, Path] = {}
        for path in self.files():
            meta, _ = parse_frontmatter(read(path))
            where = f"prompts/{path.name}"
            if not meta:
                out.append(f"{where}: no frontmatter (expected name, description)")
                continue
            name, description = meta.get("name"), meta.get("description")
            if name != path.stem:
                out.append(f"{where}: name is {name!r}; it must equal the file name {path.stem!r}")
            if not isinstance(description, str) or not description.strip():
                out.append(f"{where}: description is empty — it is what tells the agent when to use the prompt")
            if isinstance(name, str):
                if name in names:
                    out.append(f"{where}: name {name!r} is also used by prompts/{names[name].name}")
                names[name] = path
        return out

    def render_list(self) -> list[str]:
        prompts = self.all()
        if not prompts:
            return ["None."]
        lines: list[str] = []
        for p in prompts:
            lines.append(f"{p.name}   {p.path.as_posix()}")
            lines.append(f"  {p.description}")
        return lines
