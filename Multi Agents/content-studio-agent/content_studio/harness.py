"""The harness: every file around the model.

Base files live in the repo under harness/. Edits adopted in the app are stored
in the database and win over the repo file. A Harness object is an immutable
snapshot, so the improvement loop can try a candidate without touching the live
harness.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

from . import store
from .config import AGENTS, DOMAINS, HARNESS_DIR

# Files the improver and the owner may edit. New skill files are also allowed.
EDITABLE_PATHS = [
    "researcher/system-prompt.md",
    "researcher/guardrails.md",
    "researcher/tool-guidance.md",
    "writer/system-prompt.md",
    "writer/article-template.md",
    "editor/system-prompt.md",
    "editor/style-guide.md",
    "editor/risk-checklist.md",
    "shared/limits.json",
]
SKILL_PATH = re.compile(r"^(researcher|writer|editor)/skills/[a-z0-9][a-z0-9-]{1,40}/SKILL\.md$")
MAX_FILE_CHARS = 8000

# Which files each agent reads, in order.
AGENT_FILES = {
    "researcher": ["researcher/system-prompt.md", "researcher/tool-guidance.md", "researcher/guardrails.md"],
    "writer": ["writer/system-prompt.md", "writer/article-template.md"],
    "editor": ["editor/system-prompt.md", "editor/style-guide.md", "editor/risk-checklist.md"],
}


class InvalidEdit(ValueError):
    pass


def validate_edit(path: str, content: str) -> None:
    if path not in EDITABLE_PATHS and not SKILL_PATH.fullmatch(path):
        raise InvalidEdit(f"'{path}' is not an editable harness file.")
    if not content.strip():
        raise InvalidEdit(f"'{path}' would be empty.")
    if len(content) > MAX_FILE_CHARS:
        raise InvalidEdit(f"'{path}' is longer than {MAX_FILE_CHARS} characters.")
    if path.endswith(".json"):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise InvalidEdit(f"'{path}' is not valid JSON: {exc}") from exc
        if path == LIMITS_PATH:
            _validate_limits(data)


LIMITS_PATH = "shared/limits.json"
LIMIT_KEYS = ("headline_max_words", "intro_max_words", "body_min_words", "total_min_words", "total_max_words")
# The improver may not touch the limits: the evals score layout against them, so it could pass by moving the goalposts.
IMPROVER_LOCKED = {LIMITS_PATH}


def _validate_limits(data) -> None:
    if not isinstance(data, dict) or any(not isinstance(data.get(k), int) or not 1 <= data[k] <= 2000 for k in LIMIT_KEYS):
        raise InvalidEdit(f"'{LIMITS_PATH}' needs whole numbers from 1 to 2000 for: {', '.join(LIMIT_KEYS)}.")
    if data["total_min_words"] > data["total_max_words"]:
        raise InvalidEdit("total_min_words is larger than total_max_words.")


def read_repo_files() -> dict[str, str]:
    files: dict[str, str] = {}
    for p in sorted(HARNESS_DIR.rglob("*")):
        if p.is_file() and p.suffix in (".md", ".json") and not p.relative_to(HARNESS_DIR).as_posix().startswith("lessons/"):
            files[p.relative_to(HARNESS_DIR).as_posix()] = p.read_text(encoding="utf-8")
    return files


@dataclass(frozen=True)
class Harness:
    files: dict[str, str]
    lessons: dict[str, list[str]] = field(default_factory=dict)

    @property
    def version(self) -> str:
        blob = json.dumps({"f": self.files, "l": self.lessons}, sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:10]

    def with_edits(self, edits: list[dict]) -> "Harness":
        files = dict(self.files)
        for e in edits:
            validate_edit(e["path"], e["content"])
            files[e["path"]] = e["content"]
        return Harness(files=files, lessons=self.lessons)

    @property
    def limits(self) -> dict:
        return json.loads(self.files["shared/limits.json"])

    def skills_for(self, agent: str) -> list[str]:
        return sorted(p for p in self.files if p.startswith(f"{agent}/skills/"))

    def files_for(self, agent: str) -> list[str]:
        return AGENT_FILES[agent] + self.skills_for(agent)

    def system_prompt(self, agent: str, domain: str) -> str:
        parts = []
        for path in self.files_for(agent):
            parts.append(f"## {path}\n\n{self.files[path].strip()}")
        if agent == "writer":
            parts.append("## Word limits\n\n" + json.dumps(self.limits, indent=2))
        lessons = self.lessons.get(domain, [])
        if lessons:
            parts.append(f"## Lessons for {domain} stories\n\n" + "\n".join(f"- {x}" for x in lessons))
        return "\n\n".join(parts)


def active_overrides(db=None) -> dict[str, str]:
    own = db is None
    db = db or store.session()
    try:
        rows = db.scalars(store.select(store.HarnessVersionRow).order_by(store.HarnessVersionRow.created_at)).all()
        out: dict[str, str] = {}
        for r in rows:
            if r.active:
                out[r.path] = r.content
        return out
    finally:
        if own:
            db.close()


def active_lessons(db=None) -> dict[str, list[str]]:
    own = db is None
    db = db or store.session()
    try:
        rows = db.scalars(store.select(store.LessonRow).where(store.LessonRow.retired.is_(False)).order_by(store.LessonRow.created_at)).all()
        out: dict[str, list[str]] = {d: [] for d in DOMAINS}
        for r in rows:
            out.setdefault(r.domain, []).append(r.text)
        return {k: v for k, v in out.items() if v}
    finally:
        if own:
            db.close()


def load(db=None) -> Harness:
    files = read_repo_files()
    files.update(active_overrides(db))
    return Harness(files=files, lessons=active_lessons(db))


def save_files(edits: list[dict], source: str, note: str, db=None) -> None:
    """Make edits live. Older rows for the same path are deactivated, so history is kept."""
    own = db is None
    db = db or store.session()
    try:
        for e in edits:
            validate_edit(e["path"], e["content"])
            for old in db.scalars(store.select(store.HarnessVersionRow).where(store.HarnessVersionRow.path == e["path"])).all():
                old.active = False
            db.add(store.HarnessVersionRow(id=store.new_id("hv"), path=e["path"], content=e["content"], source=source, note=note, active=True))
        db.commit()
    finally:
        if own:
            db.close()


def revert_file(path: str, db=None) -> None:
    """Go back to the repo's version of a file."""
    own = db is None
    db = db or store.session()
    try:
        for old in db.scalars(store.select(store.HarnessVersionRow).where(store.HarnessVersionRow.path == path)).all():
            old.active = False
        db.commit()
    finally:
        if own:
            db.close()


__all__ = ["Harness", "load", "save_files", "revert_file", "validate_edit", "InvalidEdit", "EDITABLE_PATHS", "AGENTS"]
