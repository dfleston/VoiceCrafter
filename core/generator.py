"""
Generator — produces drafts.

On day one it has nothing but the brief and doc base.
Over time it gains a style profile (definition) and exemplar
pairs to show what the author actually wants.

Prompt assembly order:
  1. System: role + style definition (if any)
  2. Exemplar pairs as few-shot examples (if any)
  3. User: doc base + brief + intent → write the draft
"""

from __future__ import annotations
from typing import Optional

from config import MAX_EXEMPLAR_PAIRS
from document.worldmind import get_worldmind
from document.seed import Seed
from core.llm_client import BaseLLMClient, get_client
from core.style_manager import StyleManager
from models.pair import Pair
from models.profile import StyleProfile
from models.session import Session


# ── Prompt builders ────────────────────────────────────────────────────────────

def _build_system_prompt(profile: Optional[StyleProfile], worldmind_dir: Optional[str] = None, use_worldmind: bool = True) -> str:
    base = (
        "You are a writing assistant. Your job is to draft text "
        "that precisely matches the author's voice, intent, and style.\n\n"
    )

    if use_worldmind:
        # World-mind: the standing prior — injected first, above everything
        worldmind = get_worldmind(worldmind_dir)
        wm_block = worldmind.prompt_block()
        if wm_block:
            base += wm_block + "\n\n"

    if profile and profile.definition:
        base += (
            "## Author's Style Profile\n"
            f"{profile.definition}\n\n"
            "Follow this profile closely. It was inferred from the author's "
            "own edits and reflects their real preferences.\n"
        )
    else:
        base += (
            "No style profile exists yet for this intent. "
            "Write clearly and neutrally. The author will edit your draft "
            "and their changes will teach you their style over time.\n"
        )

    return base.strip()

def _build_seed_block(seeds: list[Seed]) -> str:
    if not seeds:
        return ""
    lines = ["## Mastery References\n"]
    lines.append(
        "These are documents the author considers exemplary for this intent. "
        "They are not drafts — they are destinations. Orient toward them.\n"
    )
    for seed in seeds:
        lines.append(seed.prompt_repr())
    return "\n".join(lines)


def _build_exemplar_block(exemplars: list[Pair]) -> str:
    if not exemplars:
        return ""

    lines = ["## Examples of the Author's Edits\n"]
    lines.append(
        "These are real (draft → final) pairs showing how this author "
        "transforms writing toward their voice. Study the pattern.\n"
    )
    for i, pair in enumerate(exemplars, 1):
        lines.append(f"### Example {i}")
        lines.append(pair.prompt_repr())

    return "\n".join(lines)


def _build_user_prompt(
    intent: str,
    brief: str,
    doc_base: list[str],
) -> str:
    parts = []

    if doc_base:
        parts.append("## Source Documents")
        for i, doc in enumerate(doc_base, 1):
            parts.append(f"### Document {i}\n{doc.strip()}")

    parts.append("## Your Task")
    parts.append(f"**Intent:** {intent}")
    parts.append(f"**Brief:** {brief}")
    parts.append(
        "\nWrite the draft now. Output only the draft text — "
        "no preamble, no commentary, no meta-notes."
    )

    return "\n\n".join(parts)


# ── Generator ─────────────────────────────────────────────────────────────────

class Generator:

    def __init__(
        self,
        style_manager: Optional[StyleManager] = None,
        llm_client: Optional[BaseLLMClient] = None,
    ) -> None:
        self.style_manager = style_manager or StyleManager()
        self.llm = llm_client or get_client()

    def generate(self, session: Session, worldmind_dir: Optional[str] = None, use_worldmind: bool = True, use_seeds: bool = True) -> str:
        """
        Generate a draft for the given session.
        Resolves the best profile and exemplars automatically.
        Updates session.draft and session.profile_id in place.
        Returns the draft string.
        """
        # 1. Resolve profile
        profile = self.style_manager.resolve_intent(session.intent)
        exemplars: list[Pair] = []

        if profile:
            session.profile_id = profile.id
            exemplars = self.style_manager.get_exemplars(
                profile.intent_cluster_id,
                n=MAX_EXEMPLAR_PAIRS,
            )

        # Pull seeds for this intent if enabled
        seeds = self.style_manager.get_seeds(session.intent) if use_seeds else []

        # 2. Assemble prompts
        system = _build_system_prompt(profile, worldmind_dir=worldmind_dir, use_worldmind=use_worldmind)
        seed_block = _build_seed_block(seeds)
        exemplar_block = _build_exemplar_block(exemplars)
        user_prompt = _build_user_prompt(session.intent, session.brief, session.doc_base)

        # Injection order: seeds (mastery) → exemplar pairs (trajectory) → task
        prefix = ""
        if seed_block:
            prefix += seed_block + "\n\n---\n\n"
        if exemplar_block:
            prefix += exemplar_block + "\n\n---\n\n"
        
        full_user = prefix + user_prompt if prefix else user_prompt

        # 3. Call LLM
        draft = self.llm.complete(
            system=system,
            messages=[{"role": "user", "content": full_user}],
        )

        session.draft = draft
        return draft

    def describe_context(self, session: Session, worldmind_dir: Optional[str] = None) -> dict:
        """
        Diagnostic: show what the generator would use for a session,
        without actually calling the LLM. Useful for debugging.
        """
        profile = self.style_manager.resolve_intent(session.intent)
        exemplars = []
        if profile:
            exemplars = self.style_manager.get_exemplars(profile.intent_cluster_id)

        seeds = self.style_manager.get_seeds(session.intent)
        wm = get_worldmind(worldmind_dir)

        return {
            "profile_found": profile is not None,
            "profile_label": profile.intent_label if profile else None,
            "profile_version": profile.version if profile else None,
            "exemplar_count": len(exemplars),
            "exemplar_ids": [e.id for e in exemplars],
            "seed_count": len(seeds),
            "worldmind_active": wm.is_configured(),
            "doc_base_count": len(session.doc_base),
        }
