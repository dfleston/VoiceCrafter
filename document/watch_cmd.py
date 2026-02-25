"""
watch_cmd — the live folder-watching loop.

Boots the watcher, reacts to file changes, and prompts the
user to register edits as training pairs. Runs until Ctrl+C.
"""

from __future__ import annotations
import sys
from pathlib import Path
from typing import Optional

from core.session_manager import SessionManager
from core.delta import compute_delta
from document.meta import parse_document, update_meta, write_document, DocumentMeta
from document.watcher import FolderWatcher, FileSnapshot


# ── Prompt helpers ────────────────────────────────────────────────────────────

def _ask(prompt: str, default: str = "") -> str:
    try:
        val = input(prompt).strip()
        return val if val else default
    except (EOFError, KeyboardInterrupt):
        return default


def _confirm(prompt: str, default: bool = True) -> bool:
    suffix = " [Y/n] " if default else " [y/N] "
    try:
        val = input(prompt + suffix).strip().lower()
        if not val:
            return default
        return val in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False


# ── Change handler ────────────────────────────────────────────────────────────

class ChangeHandler:
    """
    Receives file change events from the watcher and decides what to do.
    If a file has session metadata and meaningful edits, offers to register a pair.
    """

    def __init__(self, sm: SessionManager, base_dir: Path) -> None:
        self.sm = sm
        self.base_dir = base_dir

    def on_new(self, path: Path, snap: FileSnapshot) -> None:
        rel = path.relative_to(self.base_dir)
        if snap.meta.session_id:
            print(f"\n[watch] New file with session: {rel}")
        else:
            print(f"\n[watch] New file: {rel}")

    def on_change(
        self,
        path: Path,
        old_snap: FileSnapshot,
        new_snap: FileSnapshot,
    ) -> None:
        rel = path.relative_to(self.base_dir)
        delta = compute_delta(old_snap.body, new_snap.body)

        # Trivial change (metadata only, or whitespace) — ignore silently
        if delta < 0.05:
            return

        print(f"\n[watch] Modified: {rel}  (delta {delta:.2f})")

        meta = new_snap.meta

        # Need intent + brief to do anything useful
        if not meta.intent or not meta.brief:
            print("  No intent/brief in frontmatter — skipping pair offer.")
            print(f"  Add to {rel}:\n    intent: your intent here\n    brief: what it's about")
            return

        # If there's already a pair registered for this file, skip
        if meta.pair_id:
            print("  Already registered as a pair — skipping.")
            return

        print(f"  Intent : {meta.intent}")
        print(f"  Brief  : {meta.brief}")

        if not _confirm("  Register as training pair?"):
            return

        # Confirm or revise intent
        confirmed_intent = _ask(
            f"  Confirm intent [{meta.intent}] or type new (Enter to keep): ",
            default=meta.intent,
        )

        # Get or create session
        session = self._get_or_create_session(meta, new_snap, path)
        if not session:
            return

        # Submit
        pair = self.sm.submit(
            session,
            final=new_snap.body,
            confirm_intent=confirmed_intent,
        )

        # Write pair_id and profile_version back into the file's frontmatter
        profile = self.sm.style_manager.resolve_intent(confirmed_intent)
        update_meta(
            path,
            pair_id=pair.id,
            session_id=session.id,
            profile_version=profile.version if profile else None,
        )

        print(f"  Pair registered: {pair.id[:8]}  ✓")

    def _get_or_create_session(
        self,
        meta: DocumentMeta,
        snap: FileSnapshot,
        path: Path,
    ):
        """Retrieve existing session or create a new one from file metadata."""
        if meta.session_id:
            session = self.sm.get_session(meta.session_id)
            if session and not session.submitted:
                # Patch the draft with the snapshot body if missing
                if not session.draft:
                    session.draft = snap.body
                return session

        # Create a new session — the file itself is the draft
        session = self.sm.start_session(
            intent=meta.intent,
            brief=meta.brief,
            doc_base=[],
        )
        session.draft = snap.body  # the file's content is the draft
        return session


# ── Main watch command ────────────────────────────────────────────────────────

def watch(base_dir: Path, sm: SessionManager) -> None:
    """
    Start watching base_dir. Blocks until Ctrl+C.
    """
    if not base_dir.exists():
        print(f"[watch] Directory not found: {base_dir}")
        sys.exit(1)

    handler = ChangeHandler(sm=sm, base_dir=base_dir)

    watcher = FolderWatcher(
        base_dir=base_dir,
        on_new=handler.on_new,
        on_change=handler.on_change,
        poll_interval=2.0,
    )

    watcher.start()
    print("[watch] Press Ctrl+C to stop.\n")

    try:
        import time
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[watch] Stopping...")
        watcher.stop()
