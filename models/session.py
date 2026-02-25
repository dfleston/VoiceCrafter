"""
Session — one complete generation run.

Captures everything in flight: the intent, brief, doc base,
the draft produced, and whether it's been submitted.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import uuid


@dataclass
class Session:
    intent: str                           # declared before generation
    brief: str                            # what the piece is about / for
    doc_base: list[str]                   # raw document texts provided

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    draft: Optional[str] = None           # filled after generation
    profile_id: Optional[str] = None      # which profile was used (if any)
    submitted: bool = False               # True after human confirms + submits
    pair_id: Optional[str] = None         # linked after submission

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": self.created_at,
            "intent": self.intent,
            "brief": self.brief,
            "doc_base": self.doc_base,
            "draft": self.draft,
            "profile_id": self.profile_id,
            "submitted": self.submitted,
            "pair_id": self.pair_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Session:
        return cls(
            id=data["id"],
            created_at=data["created_at"],
            intent=data["intent"],
            brief=data["brief"],
            doc_base=data.get("doc_base", []),
            draft=data.get("draft"),
            profile_id=data.get("profile_id"),
            submitted=data.get("submitted", False),
            pair_id=data.get("pair_id"),
        )
