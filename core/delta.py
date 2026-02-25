"""
Delta scoring — measures how much the human changed the draft.

Returns a float 0.0 (identical) → 1.0 (complete rewrite).
Uses character-level SequenceMatcher (no dependencies).
Fast enough for our text sizes; replace with embedding distance
later if you want semantic delta rather than surface delta.
"""

from difflib import SequenceMatcher


def compute_delta(draft: str, final: str) -> float:
    """
    Surface-level edit distance as a ratio.
    1.0 - similarity_ratio gives the change magnitude.
    """
    if not draft and not final:
        return 0.0
    if not draft or not final:
        return 1.0

    ratio = SequenceMatcher(None, draft, final).ratio()
    return round(1.0 - ratio, 4)


def summarize_delta(draft: str, final: str) -> dict:
    """
    Richer breakdown: overall score + word-level stats.
    Useful for debugging and for the inferencer's context.
    """
    score = compute_delta(draft, final)

    draft_words = set(draft.lower().split())
    final_words = set(final.lower().split())
    added = final_words - draft_words
    removed = draft_words - final_words

    draft_len = len(draft.split())
    final_len = len(final.split())

    return {
        "delta_score": score,
        "draft_word_count": draft_len,
        "final_word_count": final_len,
        "length_change": final_len - draft_len,
        "words_added_count": len(added),
        "words_removed_count": len(removed),
        "sample_added": sorted(added)[:10],
        "sample_removed": sorted(removed)[:10],
    }
