"""
Seeds — mastery demonstrations.

A seed is a document you consider exemplary for a given intent.
It has no draft. There is no delta. You are saying: this is what
it looks like when it's right. The system orients toward it.

Seeds are stored separately from pairs and injected into generation
prompts as high-authority reference material — above regular exemplars.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
import uuid

from config import SEEDS_FILE
from document.meta import parse_document, update_meta
from storage.store import JSONStore


# ── Model ─────────────────────────────────────────────────────────────────────

@dataclass
class Seed:
    content: str                      # the full document text
    intent: str                       # intent this seed demonstrates
    source_path: Optional[str] = None # original file path (informational)

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    title: Optional[str] = None
    notes: Optional[str] = None       # optional annotation by the author

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": self.created_at,
            "intent": self.intent,
            "content": self.content,
            "source_path": self.source_path,
            "title": self.title,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Seed:
        return cls(
            id=data["id"],
            created_at=data["created_at"],
            intent=data["intent"],
            content=data["content"],
            source_path=data.get("source_path"),
            title=data.get("title"),
            notes=data.get("notes"),
        )

    def prompt_repr(self) -> str:
        """Compact representation for injection into generation prompts."""
        header = f"[SEED — INTENT: {self.intent}]"
        if self.title:
            header += f" — {self.title}"
        return f"{header}\n{self.content.strip()}\n"


# ── Store ─────────────────────────────────────────────────────────────────────

class SeedStore:

    def __init__(self) -> None:
        self._store = JSONStore(SEEDS_FILE)

    def save(self, seed: Seed) -> Seed:
        self._store.save(seed.to_dict())
        return seed

    def get(self, seed_id: str) -> Optional[Seed]:
        d = self._store.get(seed_id)
        return Seed.from_dict(d) if d else None

    def all(self) -> list[Seed]:
        return [Seed.from_dict(r) for r in self._store.all()]

    def for_intent(self, intent: str) -> list[Seed]:
        """Exact intent match. Fuzzy matching handled upstream by StyleManager."""
        records = self._store.filter(intent=intent)
        return [Seed.from_dict(r) for r in records]

    def delete(self, seed_id: str) -> bool:
        return self._store.delete(seed_id)


# ── Ingestion ─────────────────────────────────────────────────────────────────

def ingest_file(path: Path, intent_override: Optional[str] = None) -> Seed:
    """
    Read a .md file and register it as a seed.
    Intent is taken from frontmatter unless overridden.
    Writes seed_id back into the file's frontmatter.
    """
    meta, body = parse_document(path)

    intent = intent_override or meta.intent
    if not intent:
        raise ValueError(
            f"No intent found in {path}. "
            "Add 'intent: your intent' to the frontmatter or pass --intent."
        )

    seed = Seed(
        content=body.strip(),
        intent=intent,
        source_path=str(path),
        title=meta.title,
    )

    store = SeedStore()
    store.save(seed)

    # Write seed markers back into the file
    update_meta(path, seed=True, intent=intent)

    return seed


def ingest_folder(folder: Path, intent_override: Optional[str] = None) -> list[Seed]:
    """
    Ingest all .md files in a folder as seeds.
    Each file must have an intent in its frontmatter unless intent_override given.
    """
    seeds = []
    paths = sorted(folder.rglob("*.md"))
    if not paths:
        raise ValueError(f"No .md files found in {folder}")

    for path in paths:
        try:
            seed = ingest_file(path, intent_override=intent_override)
            seeds.append(seed)
            print(f"  Seeded: {path.name}  intent='{seed.intent}'")
        except ValueError as e:
            print(f"  Skipped {path.name}: {e}")

    return seeds
