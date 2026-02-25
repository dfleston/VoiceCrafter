"""
WorldMind — the standing prior.

Reads a folder of .md files you author and maintain.
The system reads, never writes. You feed it, you control it.

All documents in the folder are concatenated into a single
context block injected into every generation prompt — above
the intent profile, above the exemplars. It colors everything
without overriding anything.

The folder can contain any structure you like. Subdirectories
are traversed. Files are sorted alphabetically, so you can
prefix them to control order: 00_core.md, 01_systems.md, etc.
"""

from __future__ import annotations
from pathlib import Path
from config import WORLDMIND_DIR
from typing import Optional

from document.meta import parse_document


# ── Reader ────────────────────────────────────────────────────────────────────

class WorldMind:

    def __init__(self, folder: Optional[Path] = None) -> None:
        self.folder = folder
        self._cache: Optional[str] = None
        self._cache_mtime: float = 0.0

    def set_folder(self, folder: Path) -> None:
        self.folder = folder
        self._cache = None  # invalidate cache on folder change

    def is_configured(self) -> bool:
        return self.folder is not None and self.folder.exists()

    def load(self, force: bool = False) -> Optional[str]:
        """
        Load and assemble all .md files in the world-mind folder.
        Caches the result until any file changes (mtime-based).
        Returns None if folder not configured or empty.
        """
        if not self.is_configured():
            return None

        # Check if any file has changed since last load
        paths = sorted(self.folder.rglob("*.md"))
        if not paths:
            return None

        latest_mtime = max(p.stat().st_mtime for p in paths)
        if not force and self._cache and latest_mtime <= self._cache_mtime:
            return self._cache

        blocks = []
        for path in paths:
            try:
                _, body = parse_document(path)
                body = body.strip()
                if body:
                    # Use filename (without extension) as section label
                    label = path.stem.lstrip("0123456789_- ")
                    blocks.append(f"### {label.replace('_', ' ').title()}\n{body}")
            except Exception as e:
                print(f"  [worldmind] Could not read {path.name}: {e}")

        if not blocks:
            return None

        self._cache = "\n\n".join(blocks)
        self._cache_mtime = latest_mtime
        return self._cache

    def prompt_block(self) -> str:
        """
        Returns the formatted block for injection into a generation prompt.
        Empty string if world-mind is not configured or has no content.
        """
        content = self.load()
        if not content:
            return ""

        return (
            "## World-Mind\n"
            "This is the author's standing perspective — the lens through which "
            "all writing passes. It is not a style guide. It is a prior.\n\n"
            f"{content}\n"
        )

    def files(self) -> list[Path]:
        if not self.is_configured():
            return []
        return sorted(self.folder.rglob("*.md"))

    def summary(self) -> dict:
        if not self.is_configured():
            return {"configured": False}
        paths = self.files()
        return {
            "configured": True,
            "folder": str(self.folder),
            "files": len(paths),
            "file_names": [p.name for p in paths],
        }


# ── Singleton-ish access ──────────────────────────────────────────────────────
# Generator imports this and calls set_folder() at startup.

_worldmind = WorldMind()


def get_worldmind(folder: Optional[str] = None) -> WorldMind:
    if folder:
        _worldmind.set_folder(Path(folder).resolve())
    elif not _worldmind.is_configured() and WORLDMIND_DIR:
        _worldmind.set_folder(Path(WORLDMIND_DIR).resolve())
    return _worldmind
