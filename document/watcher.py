"""
Watcher — monitors a base folder for .md file changes.

On startup: scans all existing .md files and snapshots them.
On change:  detects which file was modified, loads the snapshot,
            prompts the user to register as a training pair.

Uses polling (no OS dependencies). Runs in a background thread
so the CLI stays interactive.
"""

from __future__ import annotations
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from document.meta import parse_document, update_meta, DocumentMeta


# ── Snapshot ──────────────────────────────────────────────────────────────────

class FileSnapshot:
    """Holds the state of a file at the moment it was first seen or last registered."""
    def __init__(self, path: Path):
        self.path = path
        self.content = path.read_text(encoding="utf-8")
        self.mtime = path.stat().st_mtime
        self.meta, self.body = parse_document(path)


# ── Watcher ───────────────────────────────────────────────────────────────────

class FolderWatcher:
    """
    Polls a directory tree for .md file changes.

    Callbacks:
      on_new(path, snapshot)      — new file appeared
      on_change(path, snapshot)   — file was modified since last snapshot
    """

    def __init__(
        self,
        base_dir: Path,
        on_new: Optional[Callable] = None,
        on_change: Optional[Callable] = None,
        poll_interval: float = 2.0,
    ) -> None:
        self.base_dir = base_dir
        self.on_new = on_new
        self.on_change = on_change
        self.poll_interval = poll_interval

        self._snapshots: dict[Path, FileSnapshot] = {}
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Scan existing files then start polling in background."""
        self._initial_scan()
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        print(f"[watcher] Watching: {self.base_dir}")
        print(f"[watcher] {len(self._snapshots)} file(s) found on startup")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        print("[watcher] Stopped.")

    def snapshot(self, path: Path) -> FileSnapshot:
        """Force a fresh snapshot of a file (e.g. after registering a pair)."""
        snap = FileSnapshot(path)
        self._snapshots[path] = snap
        return snap

    def get_snapshot(self, path: Path) -> Optional[FileSnapshot]:
        return self._snapshots.get(path)

    def all_watched(self) -> list[Path]:
        return list(self._snapshots.keys())

    # ── Internal ──────────────────────────────────────────────────────────────

    def _initial_scan(self) -> None:
        for path in sorted(self.base_dir.rglob("*.md")):
            try:
                snap = FileSnapshot(path)
                self._snapshots[path] = snap
            except Exception as e:
                print(f"[watcher] Could not read {path}: {e}")

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._scan()
            except Exception as e:
                print(f"[watcher] Scan error: {e}")
            time.sleep(self.poll_interval)

    def _scan(self) -> None:
        current_paths = set(self.base_dir.rglob("*.md"))

        # New files
        for path in current_paths - set(self._snapshots.keys()):
            try:
                snap = FileSnapshot(path)
                self._snapshots[path] = snap
                if self.on_new:
                    self.on_new(path, snap)
            except Exception:
                pass

        # Changed files
        for path, snap in list(self._snapshots.items()):
            if not path.exists():
                del self._snapshots[path]
                continue
            try:
                current_mtime = path.stat().st_mtime
                if current_mtime > snap.mtime + 0.5:  # 0.5s grace
                    old_snap = snap
                    new_snap = FileSnapshot(path)
                    self._snapshots[path] = new_snap
                    if self.on_change:
                        self.on_change(path, old_snap, new_snap)
            except Exception:
                pass
