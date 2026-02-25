"""
Pair — the atomic unit of style learning.

A pair binds a generated draft to the human-edited final,
tagged with intent and brief. The delta_score captures how
much the human changed: 0.0 = identical, 1.0 = full rewrite.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import uuid


@dataclass
class Pair:
    draft: str                        # what the agent generated
    final: str                        # what the human submitted
    intent: str                       # freeform intent declaration (confirmed)
    brief: str                        # what the piece was about / for
    doc_base: list[str]               # source documents used

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    delta_score: float = 0.0          # computed on ingestion
    is_exemplar: bool = False         # manually or auto-flagged as high quality
    intent_cluster_id: Optional[str] = None  # assigned by clustering process

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": self.created_at,
            "draft": self.draft,
            "final": self.final,
            "intent": self.intent,
            "brief": self.brief,
            "doc_base": self.doc_base,
            "delta_score": self.delta_score,
            "is_exemplar": self.is_exemplar,
            "intent_cluster_id": self.intent_cluster_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Pair:
        return cls(
            id=data["id"],
            created_at=data["created_at"],
            draft=data["draft"],
            final=data["final"],
            intent=data["intent"],
            brief=data["brief"],
            doc_base=data.get("doc_base", []),
            delta_score=data.get("delta_score", 0.0),
            is_exemplar=data.get("is_exemplar", False),
            intent_cluster_id=data.get("intent_cluster_id"),
        )

    def prompt_repr(self) -> str:
        """Compact representation for injection into generation prompts."""
        return (
            f"[INTENT: {self.intent}]\n"
            f"--- DRAFT ---\n{self.draft}\n"
            f"--- EDITED TO ---\n{self.final}\n"
        )
