"""Profiles: one Markdown file per profile (YAML front matter + prompt body)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from .config import Config

_FRONT = re.compile(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", re.S)
_SECTION = re.compile(r"^#\s+(.+?)\s*$", re.M)


class Profile(BaseModel):
    id: str
    names: dict[str, str] = Field(default_factory=dict)
    description: str
    keywords: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)
    require_any: list[str] = Field(default_factory=list)
    # languages the keyword lists are written in; items in other languages are not
    # penalized for missing keywords (the pre-filter uses semantic similarity instead)
    keyword_languages: list[str] = Field(default_factory=lambda: ["en", "pt"])
    threshold: float = 6.0
    max_items: int = 6
    min_relevance: float | None = None
    category: str | None = None
    # other category id -> the stories that belong there instead. The scorer reads a line only
    # when that category is in the run too (see `load_profiles`) and applies it only to an item
    # scored for both, so no story is lost to a section that never sees it
    goes_to: dict[str, str] = Field(default_factory=dict)
    schema_file: str | None = Field(default=None, alias="schema")
    body: str = ""
    output_schema: dict[str, Any] = Field(default_factory=dict)

    model_config = {"populate_by_name": True, "coerce_numbers_to_str": True}

    def speaks(self, lang: str) -> bool:
        """True when the keyword lists cover `lang` ("pt-BR" matches "pt")."""
        base = lang.split("-")[0].lower()
        return any(k.split("-")[0].lower() == base for k in self.keyword_languages)

    def name(self, lang: str) -> str:
        return self.names.get(lang) or self.names.get("en") or self.id

    def section(self, title: str) -> str:
        """Return the body of a '# Title' section (case-insensitive prefix match)."""
        parts = _SECTION.split(self.body)
        # parts = [pre, title1, body1, title2, body2, ...]
        for i in range(1, len(parts), 2):
            if parts[i].lower().startswith(title.lower()):
                return parts[i + 1].strip()
        return ""

    @property
    def scoring_prompt(self) -> str:
        chunks = []
        for title in ("Relevant", "Ignore", "Scoring"):
            text = self.section(title)
            if text:
                chunks.append(f"## {title}\n{text}")
        if self.goes_to:
            lines = "\n".join(f"- {pid}: {what}" for pid, what in self.goes_to.items())
            chunks.append(
                "## Belongs to another section\nAn item marked `Also scored for` one of these "
                "sections scores at most 2 here when the core of the story is what the line "
                f"gives to that section:\n{lines}"
            )
        return "\n\n".join(chunks) or self.body

    @property
    def output_prompt(self) -> str:
        return self.section("Output")

    @property
    def prompt_hash(self) -> str:
        return hashlib.sha1(self.scoring_prompt.encode()).hexdigest()[:12]


def parse_profile(text: str, profiles_dir: Path) -> Profile:
    m = _FRONT.match(text)
    if not m:
        raise ValueError("profile is missing YAML front matter")
    meta = yaml.safe_load(m.group(1)) or {}
    prof = Profile.model_validate({**meta, "body": m.group(2).strip()})
    schema_path = profiles_dir / (prof.schema_file or "_schema.json")
    if schema_path.exists():
        prof.output_schema = json.loads(schema_path.read_text(encoding="utf-8"))
    return prof


def load_profiles(cfg: Config, only: list[str] | None = None) -> dict[str, Profile]:
    """Load enabled profiles, apply config overrides, honor --profile filters."""
    pdir = cfg.path(cfg.profiles.dir)
    out: dict[str, Profile] = {}
    for f in sorted(pdir.glob("*.md")):
        if f.name.startswith("_"):
            continue
        prof = parse_profile(f.read_text(encoding="utf-8"), pdir)
        if prof.id != f.stem:
            raise ValueError(f"{f}: id {prof.id!r} must match file name")
        out[prof.id] = prof
    wanted = only or cfg.profiles.enabled
    if wanted:
        missing = set(wanted) - out.keys()
        if missing:
            raise ValueError(f"unknown profiles: {sorted(missing)}")
        out = {k: v for k, v in out.items() if k in wanted}
    for prof in out.values():
        prof.goes_to = {pid: what for pid, what in prof.goes_to.items() if pid in out}
    for pid, ov in cfg.profiles.overrides.items():
        if pid in out:
            for field in ("threshold", "max_items", "min_relevance"):
                val = getattr(ov, field)
                if val is not None:
                    setattr(out[pid], field, val)
    return out
