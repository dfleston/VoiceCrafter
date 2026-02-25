"""
StyleProfile — the inferred voice for a given intent cluster.

Holds two things the agent uses at generation time:
  1. definition  — natural language description of the style
  2. exemplar_pairs — best (draft, final) pairs to show by example
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import uuid


@dataclass
class StyleProfile:
    intent_cluster_id: str            # links to a cluster of intents
    intent_label: str                 # human-readable cluster label
    definition: str                   # LLM-inferred style description
    exemplar_pair_ids: list[str]      # ordered, best pairs for this intent

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    pair_count: int = 0               # total pairs that shaped this profile
    version: int = 1                  # increments on each inferencer update

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "intent_cluster_id": self.intent_cluster_id,
            "intent_label": self.intent_label,
            "definition": self.definition,
            "exemplar_pair_ids": self.exemplar_pair_ids,
            "pair_count": self.pair_count,
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, data: dict) -> StyleProfile:
        return cls(
            id=data["id"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            intent_cluster_id=data["intent_cluster_id"],
            intent_label=data["intent_label"],
            definition=data["definition"],
            exemplar_pair_ids=data.get("exemplar_pair_ids", []),
            pair_count=data.get("pair_count", 0),
            version=data.get("version", 1),
        )

    def bump_version(self) -> None:
        self.version += 1
        self.updated_at = datetime.utcnow().isoformat()
