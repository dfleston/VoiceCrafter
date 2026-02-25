"""
IntentClusterer — semantic intent matching and cluster management.

Replaces the string-similarity fallback in StyleManager with
embedding-based cosine similarity. Intents that mean the same
thing collapse into one cluster regardless of surface wording.

Embedding provider follows the same swappable pattern as the LLM client.
Default: Anthropic voyage-3 via the voyageai SDK.
Fallback: sentence-transformers (local, no API key needed).
"""

from __future__ import annotations
import json
import math
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional
import uuid

from config import STORAGE_DIR, INTENT_CLUSTER_THRESHOLD


# ── Embedding abstraction ─────────────────────────────────────────────────────

class BaseEmbedder(ABC):
    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return a list of embedding vectors, one per text."""
        ...

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


class VoyageEmbedder(BaseEmbedder):
    """Anthropic's Voyage embeddings — best quality, requires API key."""

    def __init__(self, model: str = "voyage-3"):
        try:
            import voyageai
        except ImportError:
            raise ImportError("Run: pip install voyageai")
        self._client = voyageai.Client(api_key=os.environ.get("VOYAGE_API_KEY"))
        self.model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        result = self._client.embed(texts, model=self.model)
        return result.embeddings


class SentenceTransformerEmbedder(BaseEmbedder):
    """Local embeddings — no API key, works offline."""

    def __init__(self, model: str = "all-MiniLM-L6-v2"):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise ImportError("Run: pip install sentence-transformers")
        self._model = SentenceTransformer(model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode(texts, convert_to_numpy=True).tolist()


class OpenAIEmbedder(BaseEmbedder):
    """OpenAI embeddings."""

    def __init__(self, model: str = "text-embedding-3-small"):
        try:
            from openai import OpenAI
        except ImportError:
            raise ImportError("Run: pip install openai")
        self._client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        self.model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = self._client.embeddings.create(input=texts, model=self.model)
        return [item.embedding for item in response.data]


class GeminiEmbedder(BaseEmbedder):
    """Google Gemini embeddings using the new google-genai SDK."""

    def __init__(self, model: str = "models/text-embedding-004"):
        try:
            import google.generativeai as genai
        except ImportError:
            raise ImportError("Run: pip install google-generativeai")
        
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment")
            
        genai.configure(api_key=api_key)
        self._genai = genai
        self.model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        results = []
        for text in texts:
            result = self._genai.embed_content(model=self.model, content=text)
            results.append(result["embedding"])
        return results

class BagOfWordsEmbedder(BaseEmbedder):
    """
    No-dependency fallback embedder using bag-of-words frequency vectors.
    Works out of the box. Upgrade to a real embedder when you have an API key.
    Good enough for intent clustering on short strings.
    """
    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._encode(t) for t in texts]

    def _encode(self, text: str) -> list[float]:
        import hashlib
        vec = [0.0] * self.dim
        words = text.lower().split()
        for word in words:
            h = int(hashlib.md5(word.encode()).hexdigest(), 16)
            vec[h % self.dim] += 1.0
        # L2 normalize
        norm = math.sqrt(sum(x*x for x in vec)) or 1.0
        return [x / norm for x in vec]


def get_embedder(provider: Optional[str] = None) -> BaseEmbedder:
    from config import DEFAULT_EMBEDDING_PROVIDER, EMBEDDING_CONFIGS
    provider = provider or DEFAULT_EMBEDDING_PROVIDER
    
    registry = {
        "voyage": VoyageEmbedder,
        "openai": OpenAIEmbedder,
        "gemini": GeminiEmbedder,
        "sentence_transformers": SentenceTransformerEmbedder,
        "bagofwords": BagOfWordsEmbedder,
    }
    
    if provider not in registry:
        raise ValueError(f"Unknown embedding provider '{provider}'. Options: {list(registry)}")
    
    # For providers that need a model passed
    if provider in EMBEDDING_CONFIGS:
        model = EMBEDDING_CONFIGS[provider]["model"]
        return registry[provider](model=model)
    
    return registry[provider]()


# ── Math ──────────────────────────────────────────────────────────────────────

def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


# ── Cluster store ─────────────────────────────────────────────────────────────

class ClusterStore:
    """
    Persists intent clusters as JSON.
    Each entry: { id, label, centroid: [float], member_intents: [str] }
    """

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or (STORAGE_DIR / "intent_clusters.json")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write([])

    def _read(self) -> list[dict]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, clusters: list[dict]) -> None:
        self.path.write_text(
            json.dumps(clusters, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

    def all(self) -> list[dict]:
        return self._read()

    def save(self, cluster: dict) -> None:
        clusters = self._read()
        for i, c in enumerate(clusters):
            if c["id"] == cluster["id"]:
                clusters[i] = cluster
                self._write(clusters)
                return
        clusters.append(cluster)
        self._write(clusters)

    def get(self, cluster_id: str) -> Optional[dict]:
        return next((c for c in self._read() if c["id"] == cluster_id), None)


# ── Clusterer ─────────────────────────────────────────────────────────────────

class IntentClusterer:
    """
    Assigns freeform intent strings to semantic clusters.

    On first encounter, a new cluster is created with the intent
    as its label and its embedding as the centroid.

    On subsequent encounters, the centroid is updated as a running
    average so it drifts toward the true center of the cluster.
    """

    def __init__(
        self,
        embedder: Optional[BaseEmbedder] = None,
        cluster_store: Optional[ClusterStore] = None,
        threshold: float = INTENT_CLUSTER_THRESHOLD,
    ) -> None:
        self._embedder = embedder
        self.store = cluster_store or ClusterStore()
        self.threshold = threshold

    @property
    def embedder(self) -> BaseEmbedder:
        if self._embedder is None:
            # First try the default configured provider
            try:
                self._embedder = get_embedder()
            except Exception as e:
                # Fallback to bagofwords if the main configured embedder fails or isn't installed
                print(f"Warning: Primary embedder failed to load ({e}). Falling back to 'bagofwords'.")
                self._embedder = get_embedder("bagofwords")
        return self._embedder

    @embedder.setter
    def embedder(self, value: BaseEmbedder) -> None:
        self._embedder = value

    def assign(self, intent: str) -> tuple[str, str]:
        """
        Given a freeform intent string, return (cluster_id, cluster_label).

        Finds the closest existing cluster. If similarity >= threshold,
        joins that cluster and updates its centroid. Otherwise creates
        a new cluster.
        """
        vector = self.embedder.embed_one(intent)
        clusters = self.store.all()

        best_id = None
        best_label = None
        best_score = 0.0

        for cluster in clusters:
            score = cosine_similarity(vector, cluster["centroid"])
            if score > best_score:
                best_score = score
                best_id = cluster["id"]
                best_label = cluster["label"]

        if best_score >= self.threshold and best_id:
            # Update centroid (running average)
            self._update_centroid(best_id, vector, intent)
            return best_id, best_label

        # New cluster
        new_id = str(uuid.uuid4())
        self.store.save({
            "id": new_id,
            "label": intent,
            "centroid": vector,
            "member_intents": [intent],
            "member_count": 1,
        })
        return new_id, intent

    def _update_centroid(self, cluster_id: str, new_vector: list[float], intent: str) -> None:
        """Incrementally update centroid as a running average."""
        cluster = self.store.get(cluster_id)
        if not cluster:
            return

        n = cluster["member_count"]
        old_centroid = cluster["centroid"]
        # Running average: new_centroid = (old * n + new) / (n + 1)
        updated = [
            (old * n + new) / (n + 1)
            for old, new in zip(old_centroid, new_vector)
        ]
        cluster["centroid"] = updated
        cluster["member_count"] = n + 1
        if intent not in cluster["member_intents"]:
            cluster["member_intents"].append(intent)

        self.store.save(cluster)

    def find_cluster(self, intent: str) -> Optional[tuple[str, str, float]]:
        """
        Returns (cluster_id, cluster_label, similarity_score) for the
        best matching cluster, or None if no cluster exists yet.
        """
        vector = self.embedder.embed_one(intent)
        clusters = self.store.all()

        if not clusters:
            return None

        best = max(clusters, key=lambda c: cosine_similarity(vector, c["centroid"]))
        score = cosine_similarity(vector, best["centroid"])
        return best["id"], best["label"], score

    def list_clusters(self) -> list[dict]:
        """Return all clusters with their member intents (no vectors — clean display)."""
        return [
            {
                "id": c["id"],
                "label": c["label"],
                "member_count": c["member_count"],
                "member_intents": c["member_intents"],
            }
            for c in self.store.all()
        ]

    def merge_clusters(self, cluster_id_a: str, cluster_id_b: str) -> str:
        """
        Manually merge two clusters into one.
        Keeps A's label, merges centroids and members.
        Returns the surviving cluster_id.
        """
        a = self.store.get(cluster_id_a)
        b = self.store.get(cluster_id_b)

        if not a or not b:
            raise ValueError("One or both cluster IDs not found.")

        n_a = a["member_count"]
        n_b = b["member_count"]
        total = n_a + n_b

        merged_centroid = [
            (va * n_a + vb * n_b) / total
            for va, vb in zip(a["centroid"], b["centroid"])
        ]
        merged_members = list(set(a["member_intents"] + b["member_intents"]))

        a["centroid"] = merged_centroid
        a["member_count"] = total
        a["member_intents"] = merged_members
        self.store.save(a)

        # Remove B — callers must re-point any pairs/profiles from b → a
        clusters = [c for c in self.store._read() if c["id"] != cluster_id_b]
        self.store._write(clusters)

        return cluster_id_a

    def reindex(self, new_embedder=None) -> dict:
        """
        Recompute all cluster centroids from their member_intents using
        a fresh embedder. Safe to run after an embedding model change.

        The human-readable member_intents are the ground truth —
        centroids are always reconstructable from them.

        Returns a summary: { clusters_reindexed, intents_reembedded }
        """
        if new_embedder:
            self.embedder = new_embedder

        clusters = self.store.all()
        if not clusters:
            return {"clusters_reindexed": 0, "intents_reembedded": 0}

        total_intents = 0

        for cluster in clusters:
            members = cluster.get("member_intents", [])
            if not members:
                continue

            # Re-embed all member intents in one batch call
            vectors = self.embedder.embed(members)
            total_intents += len(members)

            # Recompute centroid as simple average of all member vectors
            dim = len(vectors[0])
            centroid = [
                sum(v[i] for v in vectors) / len(vectors)
                for i in range(dim)
            ]

            cluster["centroid"] = centroid
            cluster["member_count"] = len(members)
            self.store.save(cluster)

        return {
            "clusters_reindexed": len(clusters),
            "intents_reembedded": total_intents,
        }
