"""
Central configuration for 
Swap models here — no changes needed elsewhere.
"""

from pathlib import Path

# ── Storage ───────────────────────────────────────────────────────────────────
STORAGE_DIR = Path(__file__).parent / "data"
PROFILES_FILE = STORAGE_DIR / "profiles.json"
PAIRS_FILE = STORAGE_DIR / "pairs.json"
SESSIONS_FILE = STORAGE_DIR / "sessions.json"
SEEDS_FILE = STORAGE_DIR / "seeds.json"

WORLDMIND_DIR = None

# Audio ingestion channel
AUDIO_CHANNEL_ENABLED = False

import os

# ── LLM Providers ─────────────────────────────────────────────────────────────
# Supported: "anthropic" | "openai" | "ollama" | "gemini"
DEFAULT_PROVIDER = os.environ.get("PROVIDER", "anthropic")

PROVIDER_CONFIGS = {
    "anthropic": {
        "model": "claude-opus-4-6",
        "max_tokens": 4096,
    },
    "openai": {
        "model": "gpt-4o",
        "max_tokens": 4096,
    },
    "ollama": {
        "model": "llama3",          # local model name
        "base_url": "http://localhost:11434",
        "max_tokens": 4096,
    },
    "gemini": {
        "model": "gemini-2.5-flash",
        "max_tokens": 4096,
    },
}

# ── Style Inference ────────────────────────────────────────────────────────────
# Minimum pairs before inferencer runs for a given intent
MIN_PAIRS_FOR_INFERENCE = 2

# Max exemplar pairs injected into generation prompt
MAX_EXEMPLAR_PAIRS = 5

# Delta score threshold — pairs below this are considered trivial edits
# Score is 0.0 (identical) to 1.0 (completely rewritten)
MIN_DELTA_SCORE = 0.15

# ── Clustering ────────────────────────────────────────────────────────────────
# Cosine similarity threshold for merging intent clusters
INTENT_CLUSTER_THRESHOLD = 0.82

# Supported: "gemini" | "sentence_transformers" | "openai" | "voyage"
DEFAULT_EMBEDDING_PROVIDER = os.environ.get("EMBEDDING_PROVIDER", "sentence_transformers")

EMBEDDING_CONFIGS = {
    "gemini": {
        "model": "gemini-embedding-001",
    },
    "openai": {
        "model": "text-embedding-3-small",
    },
    "voyage": {
        "model": "voyage-3",
    },
}
