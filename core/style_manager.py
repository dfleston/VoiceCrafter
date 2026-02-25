"""
StyleManager — the librarian.

Knows where profiles and pairs live, resolves intents to profiles,
and decides which exemplars to surface. Everything else asks it.
"""

from __future__ import annotations
from typing import Optional
from difflib import SequenceMatcher

from config import (
    PROFILES_FILE, PAIRS_FILE, SEEDS_FILE,
    MAX_EXEMPLAR_PAIRS, MIN_DELTA_SCORE,
    INTENT_CLUSTER_THRESHOLD,
)
from core.clusterer import IntentClusterer, BaseEmbedder
from document.seed import SeedStore, Seed
from models.pair import Pair
from models.profile import StyleProfile
from storage.store import JSONStore


class StyleManager:

    def __init__(self, embedder=None) -> None:
        self._profiles = JSONStore(PROFILES_FILE)
        self._pairs = JSONStore(PAIRS_FILE)
        self._seeds = SeedStore()
        self._clusterer = IntentClusterer(embedder=embedder)

    # ── Pairs ─────────────────────────────────────────────────────────────────

    def save_pair(self, pair: Pair) -> Pair:
        self._pairs.save(pair.to_dict())
        return pair

    def get_pair(self, pair_id: str) -> Optional[Pair]:
        d = self._pairs.get(pair_id)
        return Pair.from_dict(d) if d else None

    def pairs_for_cluster(self, cluster_id: str) -> list[Pair]:
        records = self._pairs.filter(intent_cluster_id=cluster_id)
        return [Pair.from_dict(r) for r in records]

    def all_pairs(self) -> list[Pair]:
        return [Pair.from_dict(r) for r in self._pairs.all()]

    def mark_exemplar(self, pair_id: str, value: bool = True) -> None:
        record = self._pairs.get(pair_id)
        if record:
            record["is_exemplar"] = value
            self._pairs.save(record)

    # ── Profiles ──────────────────────────────────────────────────────────────

    def save_profile(self, profile: StyleProfile) -> StyleProfile:
        self._profiles.save(profile.to_dict())
        return profile

    def get_profile(self, profile_id: str) -> Optional[StyleProfile]:
        d = self._profiles.get(profile_id)
        return StyleProfile.from_dict(d) if d else None

    def all_profiles(self) -> list[StyleProfile]:
        return [StyleProfile.from_dict(r) for r in self._profiles.all()]

    def profile_for_cluster(self, cluster_id: str) -> Optional[StyleProfile]:
        records = self._profiles.filter(intent_cluster_id=cluster_id)
        if not records:
            return None
        # Return the most recently updated
        return StyleProfile.from_dict(
            sorted(records, key=lambda r: r["updated_at"], reverse=True)[0]
        )

    # ── Intent Resolution ─────────────────────────────────────────────────────

    def resolve_intent(self, intent: str) -> Optional[StyleProfile]:
        """
        Find the best matching profile for a freeform intent string.
        Uses semantic (embedding) similarity via IntentClusterer.
        Returns None if no close enough cluster exists yet.
        """
        result = self._clusterer.find_cluster(intent)
        if result is None:
            return None
        cluster_id, _, score = result
        if score < INTENT_CLUSTER_THRESHOLD:
            return None
        return self.profile_for_cluster(cluster_id)

    # ── Exemplar Selection ────────────────────────────────────────────────────

    def get_exemplars(self, cluster_id: str, n: int = MAX_EXEMPLAR_PAIRS) -> list[Pair]:
        """
        Return the best exemplar pairs for a cluster.
        Priority: manually flagged > highest delta score > most recent.
        """
        pairs = self.pairs_for_cluster(cluster_id)
        pairs = [p for p in pairs if p.delta_score >= MIN_DELTA_SCORE]

        # Sort: exemplar flag first, then delta score descending
        pairs.sort(key=lambda p: (p.is_exemplar, p.delta_score), reverse=True)
        return pairs[:n]

    # ── Cluster Management ────────────────────────────────────────────────────

    def assign_or_create_cluster(self, intent: str) -> tuple[str, str]:
        """
        Given a freeform intent, return (cluster_id, cluster_label).
        Uses semantic embedding similarity. Creates a new cluster if
        no existing cluster is close enough.
        """
        return self._clusterer.assign(intent)

    def merge_clusters(self, cluster_id_a: str, cluster_id_b: str) -> str:
        """Merge two clusters into one. Returns surviving cluster_id."""
        surviving_id = self._clusterer.merge_clusters(cluster_id_a, cluster_id_b)
        # Re-point any pairs and profiles from b → a
        for pair in self.all_pairs():
            if pair.intent_cluster_id == cluster_id_b:
                pair.intent_cluster_id = surviving_id
                self._pairs.save(pair.to_dict())
        for profile in self.all_profiles():
            if profile.intent_cluster_id == cluster_id_b:
                self._profiles.delete(profile.id)
        return surviving_id

    def list_clusters(self) -> list[dict]:
        return self._clusterer.list_clusters()

    def stats(self) -> dict:
        """Quick summary for CLI display."""
        profiles = self.all_profiles()
        pairs = self.all_pairs()
        seeds = self.all_seeds()
        return {
            "total_profiles": len(profiles),
            "total_pairs": len(pairs),
            "exemplar_pairs": sum(1 for p in pairs if p.is_exemplar),
            "total_seeds": len(seeds),
            "intents": [p.intent_label for p in profiles],
        }

    # ── Seeds ─────────────────────────────────────────────────────────────────

    def save_seed(self, seed: Seed) -> Seed:
        return self._seeds.save(seed)

    def get_seeds(self, intent_label: str, n: int = 3) -> list[Seed]:
        """
        Return seeds for a given intent label.
        Checks exact match first, then falls back to cluster siblings.
        """
        seeds = self._seeds.for_intent(intent_label)
        if not seeds:
            # Try other member intents in the same cluster
            result = self._clusterer.find_cluster(intent_label)
            if result:
                cluster_id, _, score = result
                cluster = self._clusterer.store.get(cluster_id)
                if cluster:
                    for member in cluster.get("member_intents", []):
                        seeds.extend(self._seeds.for_intent(member))
        # Deduplicate by id
        seen = set()
        unique = []
        for s in seeds:
            if s.id not in seen:
                seen.add(s.id)
                unique.append(s)
        return unique[:n]

    def all_seeds(self) -> list[Seed]:
        return self._seeds.all()

    def delete_seed(self, seed_id: str) -> bool:
        return self._seeds.delete(seed_id)


    def reindex(self, embedder=None) -> dict:
        """
        Recompute all cluster centroids from member_intents.
        Pass a new embedder to migrate to a different embedding model.
        """
        return self._clusterer.reindex(new_embedder=embedder)
