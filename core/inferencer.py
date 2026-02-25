"""
Inferencer — the learning engine.

Reads accumulated (draft, final) pairs for an intent cluster
and updates the StyleProfile's definition using the LLM.

It runs after a new pair is submitted. It only fires when
there are enough pairs to say something meaningful.

The LLM reads all pairs and writes a concise, actionable
style guide — not a description of the author, but instructions
for another LLM acting as that author.
"""

from __future__ import annotations
from datetime import datetime
from typing import Optional
import uuid

from config import MIN_PAIRS_FOR_INFERENCE, MAX_EXEMPLAR_PAIRS, MIN_DELTA_SCORE
from core.llm_client import BaseLLMClient, get_client
from core.style_manager import StyleManager
from models.pair import Pair
from models.profile import StyleProfile


# ── Prompt builders ────────────────────────────────────────────────────────────

_INFERENCE_SYSTEM = """You are a writing style analyst.
You will be given a set of (draft, final) pairs — a draft written by an AI
and the version the human author edited it into.

Your job: extract a precise, actionable style guide that describes how this
author writes FOR THIS SPECIFIC INTENT. Write it as instructions for another
AI that will be ghostwriting for this author.

Rules:
- Be specific. "Uses short sentences" is better than "writes concisely".
- Focus on patterns that appear across multiple pairs, not one-off choices.
- Cover: sentence structure, rhythm, vocabulary level, tone, what they cut,
  what they expand, how they open and close, any signature moves.
- Write in second person: "You write...", "You avoid...", "You prefer..."
- Keep it under 400 words. Dense and usable, not exhaustive.
- Do not mention the author in third person. Do not describe the process.
  Just the style guide, nothing else."""


def _build_inference_prompt(intent: str, pairs: list[Pair]) -> str:
    lines = [
        f"## Intent: {intent}\n",
        f"Below are {len(pairs)} (draft → final) pairs for this intent.\n",
    ]
    for i, pair in enumerate(pairs, 1):
        lines.append(f"### Pair {i}  |  delta: {pair.delta_score:.2f}")
        lines.append(pair.prompt_repr())
        lines.append("")

    lines.append("Now write the style guide.")
    return "\n".join(lines)


def _build_update_prompt(
    intent: str,
    existing_definition: str,
    new_pairs: list[Pair],
) -> str:
    lines = [
        f"## Intent: {intent}\n",
        "## Existing Style Guide\n",
        existing_definition,
        "\n## New pairs to incorporate\n",
        f"Below are {len(new_pairs)} additional (draft → final) pairs. "
        "Update the style guide to reflect any new patterns. "
        "Do not remove valid existing guidance unless contradicted.\n",
    ]
    for i, pair in enumerate(new_pairs, 1):
        lines.append(f"### New Pair {i}  |  delta: {pair.delta_score:.2f}")
        lines.append(pair.prompt_repr())
        lines.append("")

    lines.append("Output the revised style guide only.")
    return "\n".join(lines)


# ── Auto-exemplar selection ────────────────────────────────────────────────────

def _select_exemplars(pairs: list[Pair], n: int = MAX_EXEMPLAR_PAIRS) -> list[str]:
    """
    Pick the best exemplar pair IDs from a set.
    Prefers: manually flagged > high delta > most recent.
    """
    scored = sorted(
        pairs,
        key=lambda p: (p.is_exemplar, p.delta_score),
        reverse=True,
    )
    return [p.id for p in scored[:n]]


# ── Inferencer ────────────────────────────────────────────────────────────────

class Inferencer:

    def __init__(
        self,
        style_manager: Optional[StyleManager] = None,
        llm_client: Optional[BaseLLMClient] = None,
    ) -> None:
        self.style_manager = style_manager or StyleManager()
        self.llm = llm_client or get_client()

    def ingest_pair(self, pair: Pair) -> Optional[StyleProfile]:
        """
        Called after a new pair is submitted.
        1. Assigns the pair to a cluster.
        2. Decides if inference should run.
        3. If yes: creates or updates the StyleProfile.
        4. Returns the updated profile (or None if not enough data yet).
        """
        # Assign cluster
        cluster_id, cluster_label = self.style_manager.assign_or_create_cluster(
            pair.intent
        )
        pair.intent_cluster_id = cluster_id
        self.style_manager.save_pair(pair)

        # Check if we have enough pairs to infer
        cluster_pairs = self.style_manager.pairs_for_cluster(cluster_id)
        meaningful = [p for p in cluster_pairs if p.delta_score >= MIN_DELTA_SCORE]

        if len(meaningful) < MIN_PAIRS_FOR_INFERENCE:
            print(
                f"  [inferencer] {len(meaningful)}/{MIN_PAIRS_FOR_INFERENCE} "
                f"meaningful pairs for '{cluster_label}' — not running yet."
            )
            return None

        return self._run_inference(cluster_id, cluster_label, meaningful)

    def _run_inference(
        self,
        cluster_id: str,
        cluster_label: str,
        pairs: list[Pair],
    ) -> StyleProfile:
        """Build or update the StyleProfile for this cluster."""
        existing = self.style_manager.profile_for_cluster(cluster_id)

        if existing is None:
            # First inference — build from scratch
            print(f"  [inferencer] Building initial profile for '{cluster_label}'...")
            prompt = _build_inference_prompt(cluster_label, pairs)
            definition = self.llm.complete(
                system=_INFERENCE_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,  # Low temp — we want consistency
            )
            profile = StyleProfile(
                intent_cluster_id=cluster_id,
                intent_label=cluster_label,
                definition=definition.strip(),
                exemplar_pair_ids=_select_exemplars(pairs),
                pair_count=len(pairs),
            )
        else:
            # Subsequent inference — update existing
            # Only feed pairs the profile hasn't seen yet
            seen_ids = set(existing.exemplar_pair_ids)
            new_pairs = [p for p in pairs if p.id not in seen_ids]

            if not new_pairs:
                print(f"  [inferencer] No new pairs for '{cluster_label}' — skipping.")
                return existing

            print(
                f"  [inferencer] Updating profile for '{cluster_label}' "
                f"with {len(new_pairs)} new pairs..."
            )
            prompt = _build_update_prompt(
                cluster_label, existing.definition, new_pairs
            )
            definition = self.llm.complete(
                system=_INFERENCE_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            profile = existing
            profile.definition = definition.strip()
            profile.exemplar_pair_ids = _select_exemplars(pairs)
            profile.pair_count = len(pairs)
            profile.bump_version()

        self.style_manager.save_profile(profile)
        print(
            f"  [inferencer] Profile v{profile.version} saved "
            f"for '{cluster_label}' ({profile.pair_count} pairs)."
        )
        return profile
