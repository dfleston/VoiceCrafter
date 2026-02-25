"""
DocumentMeta — reads and writes YAML frontmatter in .md files.

Format:
---
intent: persuade gently
brief: cold outreach to design lead
session_id: 2fc8f4ce
author: optional
tags: [sales, outreach]
---

Body content here...
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# Optional rich YAML — falls back to simple parser if not installed
try:
    import yaml
    _HAS_YAML = True
except ImportError:
    _HAS_YAML = False


# ── Dataclass ─────────────────────────────────────────────────────────────────

@dataclass
class DocumentMeta:
    # Style agent fields
    intent: Optional[str] = None
    brief: Optional[str] = None
    session_id: Optional[str] = None
    pair_id: Optional[str] = None
    profile_version: Optional[int] = None
    seed: bool = False

    # Human-facing fields
    title: Optional[str] = None
    author: Optional[str] = None
    tags: list[str] = field(default_factory=list)
    date: Optional[str] = None

    # Anything else found in the frontmatter
    extra: dict = field(default_factory=dict)

    def to_yaml_block(self) -> str:
        lines = ["---"]

        # Human fields first — most relevant when opening the file
        if self.title:
            lines.append(f"title: {self.title}")
        if self.author:
            lines.append(f"author: {self.author}")
        if self.date:
            lines.append(f"date: {self.date}")
        if self.tags:
            lines.append(f"tags: [{', '.join(self.tags)}]")

        # Style agent fields
        if self.intent:
            lines.append(f"intent: {self.intent}")
        if self.brief:
            lines.append(f"brief: {self.brief}")
        if self.session_id:
            lines.append(f"session_id: {self.session_id}")
        if self.pair_id:
            lines.append(f"pair_id: {self.pair_id}")
        if self.profile_version is not None:
            lines.append(f"profile_version: {self.profile_version}")
        if self.seed:
            lines.append(f"seed: true")

        # Any extra fields
        for k, v in self.extra.items():
            lines.append(f"{k}: {v}")

        lines.append("---")
        return "\n".join(lines)

    def is_actionable(self) -> bool:
        """True if the document has enough metadata to create a session."""
        return bool(self.intent and self.brief)


# ── Parser ────────────────────────────────────────────────────────────────────

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

_KNOWN_FIELDS = {
    "intent", "brief", "session_id", "pair_id", "profile_version", "seed",
    "title", "author", "tags", "date",
}


def _parse_yaml_simple(text: str) -> dict:
    """
    Minimal YAML parser for simple key: value lines.
    Handles strings, lists ([a, b, c]), and integers.
    No nesting. Sufficient for our frontmatter.
    """
    result = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()

        # List
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1]
            result[key] = [v.strip() for v in inner.split(",") if v.strip()]
        # Int
        elif val.isdigit():
            result[key] = int(val)
        # Bool
        elif val.lower() in ("true", "false"):
            result[key] = val.lower() == "true"
        else:
            result[key] = val

    return result


def parse_document(path: Path) -> tuple[DocumentMeta, str]:
    """
    Read a .md file. Return (DocumentMeta, body_text).
    If no frontmatter is present, returns an empty DocumentMeta.
    """
    raw = path.read_text(encoding="utf-8")
    match = _FRONTMATTER_RE.match(raw)

    if not match:
        return DocumentMeta(), raw

    yaml_block = match.group(1)
    body = raw[match.end():]

    if _HAS_YAML:
        data = yaml.safe_load(yaml_block) or {}
    else:
        data = _parse_yaml_simple(yaml_block)

    known = {k: v for k, v in data.items() if k in _KNOWN_FIELDS}
    extra = {k: v for k, v in data.items() if k not in _KNOWN_FIELDS}

    tags = known.get("tags", [])
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]

    meta = DocumentMeta(
        intent=known.get("intent"),
        brief=known.get("brief"),
        session_id=known.get("session_id"),
        pair_id=known.get("pair_id"),
        profile_version=known.get("profile_version"),
        seed=bool(known.get("seed")),
        title=known.get("title"),
        author=known.get("author"),
        tags=tags,
        date=str(known.get("date")) if known.get("date") else None,
        extra=extra,
    )
    return meta, body


def write_document(path: Path, meta: DocumentMeta, body: str) -> None:
    """
    Write a .md file with YAML frontmatter + body.
    Creates parent dirs if needed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    content = meta.to_yaml_block() + "\n\n" + body.lstrip("\n")
    path.write_text(content, encoding="utf-8")


def update_meta(path: Path, **kwargs) -> DocumentMeta:
    """
    Update specific frontmatter fields in an existing file.
    Preserves body and all other metadata.
    """
    meta, body = parse_document(path)
    for k, v in kwargs.items():
        if hasattr(meta, k):
            setattr(meta, k, v)
        else:
            meta.extra[k] = v
    write_document(path, meta, body)
    return meta
