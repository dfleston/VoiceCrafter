#!/usr/bin/env python3
"""
style_agent CLI

Commands:
  write      — start a new session (declare intent, brief, docs) and generate a draft
  submit     — submit the edited final text for a session
  profile    — view a style profile
  profiles   — list all profiles
  pairs      — list pairs for an intent
  exemplar   — manually mark/unmark a pair as exemplar
  stats      — overall system stats
"""

import argparse
import sys
import os
from pathlib import Path
from textwrap import indent
from typing import Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Ensure project root is importable when running as script
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.session_manager import SessionManager
from core.style_manager import StyleManager
from document.meta import write_document, parse_document, DocumentMeta, update_meta
from document.seed import Seed
from document.watch_cmd import watch


# ── Helpers ───────────────────────────────────────────────────────────────────

def _divider(label: str = "") -> None:
    width = 60
    if label:
        print(f"\n{'─' * 4} {label} {'─' * (width - len(label) - 6)}")
    else:
        print("─" * width)


def _read_file_or_stdin(path: Optional[str]) -> str:
    if path:
        return Path(path).read_text(encoding="utf-8")
    print("  (paste text, then press Ctrl+D / Ctrl+Z on a new line)")
    return sys.stdin.read()


# ── Commands ──────────────────────────────────────────────────────────────────

def cmd_write(args, sm: SessionManager) -> None:
    """Start a session, generate a draft, print it."""
    _divider("NEW SESSION")

    intent = args.intent or input("Intent: ").strip()
    brief = args.brief or input("Brief : ").strip()

    doc_base = []
    if args.docs:
        for doc_path in args.docs:
            p = Path(doc_path)
            if p.is_dir():
                # Read all .txt and .md files in the directory
                for file_path in p.rglob("*"):
                    if file_path.is_file() and file_path.suffix in [".txt", ".md"]:
                        text = file_path.read_text(encoding="utf-8")
                        doc_base.append(text)
                        print(f"  Loaded: {file_path} ({len(text.split())} words)")
            elif p.is_file():
                text = p.read_text(encoding="utf-8")
                doc_base.append(text)
                print(f"  Loaded: {p} ({len(text.split())} words)")
            else:
                print(f"  Warning: Path not found or unsupported - {doc_path}")

    # Forward the worldmind/seeds flags to the generator
    wm_dir = getattr(args, "worldmind", None)
    use_wm = not getattr(args, "no_worldmind", False)
    use_seeds = not getattr(args, "no_seeds", False)

    session = sm.start_session(intent=intent, brief=brief, doc_base=doc_base)
    draft = sm.generator.generate(
        session,
        worldmind_dir=wm_dir,
        use_worldmind=use_wm,
        use_seeds=use_seeds
    )

    _divider("DRAFT")
    print(draft)
    _divider()
    print(f"\nSession ID: {session.id}")
    print("Edit the draft, then run:  python main.py submit --session", session.id)


def cmd_submit(args, sm: SessionManager) -> None:
    """Submit the human-edited final for a session."""
    _divider("SUBMIT")

    session = sm.get_session(args.session)
    if not session:
        print(f"Session '{args.session}' not found.")
        sys.exit(1)
    if session.submitted:
        print(f"Session '{args.session}' already submitted.")
        sys.exit(1)

    print(f"Session intent : {session.intent}")
    print(f"Session brief  : {session.brief}")

    if args.file:
        final = Path(args.file).read_text(encoding="utf-8")
    else:
        print("\nPaste your edited final text (Ctrl+D / Ctrl+Z to finish):")
        final = sys.stdin.read()

    confirm_intent = args.confirm_intent or None
    if not confirm_intent:
        print(f"\nConfirm intent [{session.intent}] or type a new one (Enter to keep):")
        new_intent = input("> ").strip()
        if new_intent:
            confirm_intent = new_intent

    pair = sm.submit(session, final, confirm_intent=confirm_intent)

    _divider()
    print(f"Pair ID: {pair.id}")
    print(f"Delta  : {pair.delta_score:.2f}")


def cmd_profile(args, sm: SessionManager) -> None:
    """Print a style profile."""
    _divider("STYLE PROFILE")
    style_mgr = sm.style_manager
    profiles = style_mgr.all_profiles()

    if not profiles:
        print("No profiles yet. Submit some pairs first.")
        return

    if args.intent:
        profile = style_mgr.resolve_intent(args.intent)
        if not profile:
            print(f"No profile found matching intent: '{args.intent}'")
            return
    else:
        # Show the most recently updated
        profile = sorted(profiles, key=lambda p: p.updated_at, reverse=True)[0]

    print(f"Label   : {profile.intent_label}")
    print(f"Version : {profile.version}")
    print(f"Pairs   : {profile.pair_count}")
    print(f"Updated : {profile.updated_at}")
    _divider("Definition")
    print(indent(profile.definition, "  "))
    _divider("Exemplar Pair IDs")
    for pid in profile.exemplar_pair_ids:
        print(f"  {pid}")


def cmd_profiles(args, sm: SessionManager) -> None:
    """List all profiles."""
    _divider("ALL PROFILES")
    profiles = sm.style_manager.all_profiles()
    if not profiles:
        print("None yet.")
        return
    for p in sorted(profiles, key=lambda x: x.updated_at, reverse=True):
        print(f"  [{p.version:>2}v] {p.intent_label:<35} {p.pair_count} pairs  {p.updated_at[:10]}")


def cmd_pairs(args, sm: SessionManager) -> None:
    """List pairs, optionally filtered by intent."""
    _divider("PAIRS")
    style_mgr = sm.style_manager

    if args.intent:
        profile = style_mgr.resolve_intent(args.intent)
        if not profile:
            print(f"No cluster found for intent: '{args.intent}'")
            return
        pairs = style_mgr.pairs_for_cluster(profile.intent_cluster_id)
    else:
        pairs = style_mgr.all_pairs()

    if not pairs:
        print("None found.")
        return

    pairs.sort(key=lambda p: p.created_at, reverse=True)
    for p in pairs:
        flag = "★" if p.is_exemplar else " "
        print(
            f"  {flag} {p.id[:8]}  delta={p.delta_score:.2f}  "
            f"'{p.intent[:40]}'  {p.created_at[:10]}"
        )


def cmd_exemplar(args, sm: SessionManager) -> None:
    """Toggle exemplar flag on a pair."""
    pair = sm.style_manager.get_pair(args.pair_id)
    if not pair:
        # Try prefix match
        all_pairs = sm.style_manager.all_pairs()
        matches = [p for p in all_pairs if p.id.startswith(args.pair_id)]
        if len(matches) == 1:
            pair = matches[0]
        elif len(matches) > 1:
            print("Ambiguous ID prefix — be more specific.")
            return
        else:
            print(f"Pair '{args.pair_id}' not found.")
            return

    new_val = not pair.is_exemplar
    sm.style_manager.mark_exemplar(pair.id, new_val)
    state = "★ exemplar" if new_val else "  not exemplar"
    print(f"Pair {pair.id[:8]} marked as: {state}")


def cmd_clusters(args, sm: SessionManager) -> None:
    """List all intent clusters with their member intents."""
    _divider("INTENT CLUSTERS")
    clusters = sm.style_manager.list_clusters()
    if not clusters:
        print("None yet.")
        return
    for c in clusters:
        print(f"\n  [{c['id'][:8]}]  {c['label']}  ({c['member_count']} members)")
        for m in c["member_intents"]:
            print(f"    · {m}")


def cmd_merge(args, sm: SessionManager) -> None:
    """Merge two clusters manually."""
    surviving = sm.style_manager.merge_clusters(args.cluster_a, args.cluster_b)
    print(f"Merged. Surviving cluster: {surviving[:8]}")


# ── Seeds & WorldMind ────────────────────────────────────────────────────────

def cmd_seed(args, sm: SessionManager) -> None:
    """Register a file or folder as a mastery seed."""
    _divider("REGISTER SEED")
    target = Path(args.target).resolve()
    if not target.exists():
        print(f"Path not found: {target}")
        return

    intent = args.intent or input("Intent label for this seed: ").strip()
    if not intent:
        print("Aborted. Intent is required.")
        return

    # Assign/create cluster for this intent so it integrates seamlessly
    sm.style_manager.assign_or_create_cluster(intent)

    files = [target] if target.is_file() else list(target.rglob("*.md")) + list(target.rglob("*.txt"))
    added = 0

    for f in files:
        meta, text = parse_document(f)
        if not text.strip():
            continue
            
        seed = Seed(
            intent=intent,
            content=text.strip(),
            source_path=str(f)
        )
        sm.style_manager.save_seed(seed)
        
        # Write back to file to mark it
        update_meta(f, intent=intent, seed=True)
        added += 1
        print(f"  Registered: {f.name}")

    print(f"\nAdded {added} seed(s) for intent '{intent}'")


def cmd_seeds(args, sm: SessionManager) -> None:
    """List all registered seeds."""
    _divider("SEEDS")
    seeds = sm.style_manager.all_seeds()
    if not seeds:
        print("None yet.")
        return
        
    seeds.sort(key=lambda s: s.intent)
    for s in seeds:
        src = Path(s.source_path).name if s.source_path else "unknown"
        print(f"  [{s.id[:8]}]  {s.intent[:30]:<30}  {src}")


def cmd_worldmind(args, sm: SessionManager) -> None:
    """Check the status of the world-mind prior."""
    from document.worldmind import get_worldmind
    
    _divider("WORLD-MIND")
    wm_dir = getattr(args, "worldmind", None)
    wm = get_worldmind(wm_dir)
    
    if not wm.is_configured():
        print("World-mind is not configured.")
        print("Set WORLDMIND_DIR in config.py, use --worldmind <dir>, or set VOICECRAFTER_WORLDMIND env var.")
        return
        
    files = wm.files()
    print(f"Status : Active")
    print(f"Folder : {wm.folder}")
    print(f"Files  : {len(files)}")
    
    for f in files:
        print(f"  - {f.name}")
        
    if getattr(args, "show", False):
        _divider("Content")
        print(wm.prompt_block())


# ── File Ops ──────────────────────────────────────────────────────────────────


def cmd_write_file(args, sm: SessionManager) -> None:
    """Generate a draft and write it to a .md file with frontmatter."""
    from datetime import datetime

    _divider("WRITE FILE")
    intent = args.intent or input("Intent: ").strip()
    brief  = args.brief  or input("Brief : ").strip()

    doc_base = []
    if args.docs:
        for doc_path in args.docs:
            p = Path(doc_path)
            if p.is_dir():
                for file_path in p.rglob("*"):
                    if file_path.is_file() and file_path.suffix in [".txt", ".md"]:
                        doc_base.append(file_path.read_text(encoding="utf-8"))
            elif p.is_file():
                doc_base.append(p.read_text(encoding="utf-8"))

    wm_dir = getattr(args, "worldmind", None)
    use_wm = not getattr(args, "no_worldmind", False)
    use_seeds = not getattr(args, "no_seeds", False)

    session = sm.start_session(intent=intent, brief=brief, doc_base=doc_base)
    draft = sm.generator.generate(
        session,
        worldmind_dir=wm_dir,
        use_worldmind=use_wm,
        use_seeds=use_seeds
    )

    out_path = Path(args.out) if args.out else (
        Path(args.dir) / f"{intent[:40].replace(' ', '_')}_{session.id[:8]}.md"
    )

    meta = DocumentMeta(
        intent=intent,
        brief=brief,
        session_id=session.id,
        date=datetime.utcnow().strftime("%Y-%m-%d"),
    )
    write_document(out_path, meta, draft)

    print(f"  Written : {out_path}")
    print(f"  Session : {session.id}")
    print("\nEdit the file, save it, and the watcher will offer to register the pair.")


def cmd_watch(args, sm: SessionManager) -> None:
    """Watch a folder for .md edits and offer to register training pairs."""
    base_dir = Path(args.dir).resolve()
    watch(base_dir, sm)


def cmd_stats(args, sm: SessionManager) -> None:
    """Print system stats."""
    _divider("STATS")
    stats = sm.style_manager.stats()
    sessions = sm.list_sessions()
    print(f"  Sessions    : {len(sessions)} total, {sum(1 for s in sessions if s.submitted)} submitted")
    print(f"  Pairs       : {stats['total_pairs']} total, {stats['exemplar_pairs']} exemplars")
    print(f"  Seeds       : {stats.get('total_seeds', 0)} mastery documents")
    print(f"  Profiles    : {stats['total_profiles']}")
    if stats.get("intents"):
        print("  Intent labels:")
        for label in stats["intents"]:
            print(f"    - {label}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="style_agent",
        description="Style-learning writing agent",
    )
    parser.add_argument(
        "--provider", default=None,
        help="LLM provider: anthropic | openai | ollama"
    )
    parser.add_argument(
        "--model", default=None,
        help="Override model name"
    )
    parser.add_argument(
        "--worldmind", default=None,
        help="Path to world-mind folder (overrides config)"
    )

    sub = parser.add_subparsers(dest="command")

    # write
    p_write = sub.add_parser("write", help="Generate a new draft")
    p_write.add_argument("--intent", help="Intent declaration")
    p_write.add_argument("--brief", help="What the piece is about")
    p_write.add_argument("--docs", nargs="*", metavar="FILE", help="Source documents")
    p_write.add_argument("--no-worldmind", action="store_true", help="Skip world-mind injection")
    p_write.add_argument("--no-seeds", action="store_true", help="Skip seed injection")

    # submit
    p_submit = sub.add_parser("submit", help="Submit edited final text")
    p_submit.add_argument("--session", required=True, help="Session ID")
    p_submit.add_argument("--file", help="Path to edited final text file")
    p_submit.add_argument("--confirm-intent", dest="confirm_intent", help="Confirm or revise intent")

    # profile
    p_profile = sub.add_parser("profile", help="View a style profile")
    p_profile.add_argument("--intent", help="Intent to look up")

    # profiles
    sub.add_parser("profiles", help="List all profiles")

    # pairs
    p_pairs = sub.add_parser("pairs", help="List pairs")
    p_pairs.add_argument("--intent", help="Filter by intent")

    # exemplar
    p_ex = sub.add_parser("exemplar", help="Toggle exemplar flag")
    p_ex.add_argument("pair_id", help="Pair ID (or prefix)")

    # stats
    sub.add_parser("stats", help="System stats")

    # clusters
    sub.add_parser("clusters", help="List intent clusters")

    # merge
    p_merge = sub.add_parser("merge", help="Merge two clusters")
    p_merge.add_argument("cluster_a", help="Cluster ID A (kept)")
    p_merge.add_argument("cluster_b", help="Cluster ID B (removed)")

    # write-file
    p_wf = sub.add_parser("write-file", help="Generate draft into a .md file")
    p_wf.add_argument("--intent", help="Intent declaration")
    p_wf.add_argument("--brief",  help="What the piece is about")
    p_wf.add_argument("--docs", nargs="*", metavar="FILE", help="Source documents")
    p_wf.add_argument("--out",  help="Output file path (default: auto-named in --dir)")
    p_wf.add_argument("--dir",  default=".", help="Output directory if --out not set")
    p_wf.add_argument("--no-worldmind", action="store_true", help="Skip world-mind injection")
    p_wf.add_argument("--no-seeds", action="store_true", help="Skip seed injection")

    # seeds
    p_seed = sub.add_parser("seed", help="Register a mastery document (seed)")
    p_seed.add_argument("target", help="File or folder path")
    p_seed.add_argument("--intent", help="Intent label")

    sub.add_parser("seeds", help="List all registered seeds")

    # worldmind
    p_wm = sub.add_parser("worldmind", help="Check world-mind status")
    p_wm.add_argument("--show", action="store_true", help="Print the compiled world-mind text")

    # watch
    p_watch = sub.add_parser("watch", help="Watch a folder for edits")
    p_watch.add_argument("dir", help="Base folder to watch")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    # Build LLM client if provider override given
    from core.llm_client import get_client
    llm_kwargs = {}
    if args.provider:
        llm_kwargs["provider"] = args.provider
    if args.model:
        llm_kwargs["model"] = args.model

    from core.generator import Generator
    from core.inferencer import Inferencer

    style_mgr = StyleManager()
    llm = get_client(**llm_kwargs) if llm_kwargs else get_client()
    generator = Generator(style_manager=style_mgr, llm_client=llm)
    inferencer = Inferencer(style_manager=style_mgr, llm_client=llm)
    sm = SessionManager(style_manager=style_mgr, generator=generator, inferencer=inferencer)

    dispatch = {
        "write": cmd_write,
        "submit": cmd_submit,
        "profile": cmd_profile,
        "profiles": cmd_profiles,
        "pairs": cmd_pairs,
        "exemplar": cmd_exemplar,
        "clusters": cmd_clusters,
        "merge": cmd_merge,
        "stats": cmd_stats,
        "write-file": cmd_write_file,
        "seed": cmd_seed,
        "seeds": cmd_seeds,
        "worldmind": cmd_worldmind,
        "watch": cmd_watch,
    }
    dispatch[args.command](args, sm)


if __name__ == "__main__":
    main()
