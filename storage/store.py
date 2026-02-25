"""
JSONStore — simple file-backed persistence.

One file per collection. All reads load the full file,
all writes replace it. Good enough until we need SQLite.
"""

from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Optional
import threading


class JSONStore:
    """
    Thread-safe key-value store backed by a single JSON file.
    Records are dicts keyed by their 'id' field.
    """

    def __init__(self, filepath: Path) -> None:
        self.filepath = filepath
        self._lock = threading.Lock()
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        if not self.filepath.exists():
            self._write({})

    # ── Internal ──────────────────────────────────────────────────────────────

    def _read(self) -> dict[str, Any]:
        with open(self.filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write(self, data: dict[str, Any]) -> None:
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    # ── Public API ────────────────────────────────────────────────────────────

    def save(self, record: dict) -> dict:
        """Insert or replace a record by its 'id'."""
        with self._lock:
            data = self._read()
            data[record["id"]] = record
            self._write(data)
        return record

    def get(self, record_id: str) -> Optional[dict]:
        """Retrieve a single record by id. Returns None if not found."""
        data = self._read()
        return data.get(record_id)

    def all(self) -> list[dict]:
        """Return all records as a list."""
        return list(self._read().values())

    def delete(self, record_id: str) -> bool:
        """Delete a record. Returns True if it existed."""
        with self._lock:
            data = self._read()
            if record_id in data:
                del data[record_id]
                self._write(data)
                return True
        return False

    def filter(self, **kwargs) -> list[dict]:
        """
        Simple field-matching filter.
        e.g. store.filter(intent_cluster_id="abc", is_exemplar=True)
        """
        results = []
        for record in self._read().values():
            if all(record.get(k) == v for k, v in kwargs.items()):
                results.append(record)
        return results

    def count(self) -> int:
        return len(self._read())
