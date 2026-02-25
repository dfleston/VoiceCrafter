"""
SessionManager — the conductor.

Coordinates the full loop:
  1. start_session     — declare intent + brief + doc base
  2. generate          — produce a draft
  3. submit            — ingest the human-edited final, trigger inference
"""

from __future__ import annotations
from typing import Optional

from config import SESSIONS_FILE
from core.delta import compute_delta, summarize_delta
from core.generator import Generator
from core.inferencer import Inferencer
from core.style_manager import StyleManager
from models.pair import Pair
from models.session import Session
from storage.store import JSONStore


class SessionManager:

    def __init__(
        self,
        style_manager: Optional[StyleManager] = None,
        generator: Optional[Generator] = None,
        inferencer: Optional[Inferencer] = None,
    ) -> None:
        self._sessions = JSONStore(SESSIONS_FILE)
        self.style_manager = style_manager or StyleManager()
        self.generator = generator or Generator(self.style_manager)
        self.inferencer = inferencer or Inferencer(self.style_manager)

    # ── Step 1: Start ─────────────────────────────────────────────────────────

    def start_session(
        self,
        intent: str,
        brief: str,
        doc_base: Optional[list[str]] = None,
    ) -> Session:
        """
        Create and persist a new session.
        The author declares intent and brief before anything is generated.
        """
        session = Session(
            intent=intent.strip(),
            brief=brief.strip(),
            doc_base=doc_base or [],
        )
        self._sessions.save(session.to_dict())
        print(f"\n[session {session.id[:8]}] Started")
        print(f"  Intent : {session.intent}")
        print(f"  Brief  : {session.brief}")
        print(f"  Docs   : {len(session.doc_base)} document(s)")
        return session

    # ── Step 2: Generate ──────────────────────────────────────────────────────

    def generate(self, session: Session) -> str:
        """
        Generate a draft for the session.
        Prints context diagnostics before calling the LLM.
        """
        context = self.generator.describe_context(session)
        print(f"\n[session {session.id[:8]}] Generating...")

        if context["profile_found"]:
            print(
                f"  Profile : '{context['profile_label']}' "
                f"v{context['profile_version']}"
            )
            print(f"  Exemplars: {context['exemplar_count']} pair(s)")
        else:
            print("  Profile : none yet — cold start")

        draft = self.generator.generate(session)
        self._sessions.save(session.to_dict())

        print(f"  Draft   : {len(draft.split())} words")
        return draft

    # ── Step 3: Submit ────────────────────────────────────────────────────────

    def submit(
        self,
        session: Session,
        final: str,
        confirm_intent: Optional[str] = None,
    ) -> Pair:
        """
        Submit the human-edited final text.

        confirm_intent: if the author wants to adjust the intent label
                        at submission time, pass it here. Otherwise the
                        session's original intent is used.

        Returns the Pair, triggers inference, updates the profile.
        """
        if session.submitted:
            raise ValueError(f"Session {session.id} already submitted.")
        if not session.draft:
            raise ValueError("Cannot submit — no draft was generated yet.")

        intent = (confirm_intent or session.intent).strip()

        # Compute delta
        delta_info = summarize_delta(session.draft, final)
        print(f"\n[session {session.id[:8]}] Submitting...")
        print(f"  Intent (confirmed): {intent}")
        print(f"  Delta score : {delta_info['delta_score']:.2f}")
        print(
            f"  Words       : {delta_info['draft_word_count']} → "
            f"{delta_info['final_word_count']} "
            f"({delta_info['length_change']:+d})"
        )

        # Build pair
        pair = Pair(
            draft=session.draft,
            final=final.strip(),
            intent=intent,
            brief=session.brief,
            doc_base=session.doc_base,
            delta_score=delta_info["delta_score"],
        )

        # Auto-flag high-delta pairs as exemplar candidates
        if delta_info["delta_score"] >= 0.5:
            pair.is_exemplar = True
            print("  Exemplar    : auto-flagged (high delta)")

        # Mark session as done
        session.submitted = True
        session.pair_id = pair.id
        session.intent = intent  # reflect confirmed intent
        self._sessions.save(session.to_dict())

        # Ingest into inferencer (saves pair + may update profile)
        updated_profile = self.inferencer.ingest_pair(pair)

        if updated_profile:
            print(
                f"  Profile     : updated to v{updated_profile.version} "
                f"({updated_profile.pair_count} pairs total)"
            )
        else:
            print("  Profile     : not enough pairs yet to infer")

        return pair

    # ── Utilities ─────────────────────────────────────────────────────────────

    def get_session(self, session_id: str) -> Optional[Session]:
        d = self._sessions.get(session_id)
        return Session.from_dict(d) if d else None

    def resume_session(self, session_id: str) -> Optional[Session]:
        """Reload an unsubmitted session to continue working on it."""
        session = self.get_session(session_id)
        if session and not session.submitted:
            print(f"[session {session_id[:8]}] Resumed")
            return session
        return None

    def list_sessions(self, submitted_only: bool = False) -> list[Session]:
        all_s = [Session.from_dict(r) for r in self._sessions.all()]
        if submitted_only:
            return [s for s in all_s if s.submitted]
        return sorted(all_s, key=lambda s: s.created_at, reverse=True)
