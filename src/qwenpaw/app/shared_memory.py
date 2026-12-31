# -*- coding: utf-8 -*-
"""Shared memory pool across agents.

Notes live in ``WORKING_DIR/global/shared-memory.json``.  Each note has
content, source agent, creation time and a share scope (same semantics
as global connectors: ``all`` or an explicit agent list; new agents are
not auto-added to explicit lists).

Privacy rule: project-private memory is never published automatically.
A note enters the pool only when an agent explicitly calls the
``share_memory`` tool or the user adds it in the UI.  Agents can only
read notes shared with them, cannot impersonate another source, and
can only delete their own notes (the user UI can delete any).
Conservative tidy-up: exact-duplicate writes from the same source are
deduplicated; no background merging/rewriting of notes.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .global_resources import global_dir, normalize_share, share_allows

_LOCK = threading.Lock()
MAX_CONTENT_CHARS = 8000


def shared_memory_path() -> Path:
    return global_dir() / "shared-memory.json"


def _load() -> list[dict[str, Any]]:
    try:
        data = json.loads(shared_memory_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    notes = data.get("notes") if isinstance(data, dict) else data
    return [note for note in notes if isinstance(note, dict)] if isinstance(
        notes,
        list,
    ) else []


def _save(notes: list[dict[str, Any]]) -> None:
    path = shared_memory_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"notes": notes}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def list_notes() -> list[dict[str, Any]]:
    with _LOCK:
        return list(_load())


def visible_notes(agent_id: str) -> list[dict[str, Any]]:
    """Notes this agent may read: shared with it, or its own."""
    return [
        note
        for note in list_notes()
        if note.get("source_agent") == agent_id
        or share_allows(normalize_share(note.get("share")), agent_id)
    ]


def search_notes(agent_id: str, query: str, limit: int = 10) -> list[dict]:
    terms = [term.lower() for term in (query or "").split() if term.strip()]
    results = []
    for note in visible_notes(agent_id):
        content = str(note.get("content") or "")
        if terms and not all(term in content.lower() for term in terms):
            continue
        results.append(note)
    results.sort(key=lambda note: note.get("created_at") or "", reverse=True)
    return results[: max(1, limit)]


def add_note(
    content: str,
    *,
    source_agent: str,
    share: Any = None,
) -> dict[str, Any]:
    content = (content or "").strip()
    if not content:
        raise ValueError("shared memory content is empty")
    if len(content) > MAX_CONTENT_CHARS:
        raise ValueError(
            f"shared memory content exceeds {MAX_CONTENT_CHARS} characters",
        )
    normalized_share = normalize_share(share)
    with _LOCK:
        notes = _load()
        for note in notes:
            if (
                note.get("source_agent") == source_agent
                and str(note.get("content") or "").strip() == content
            ):
                # Conservative dedupe: same source + same content.
                note["share"] = normalized_share
                _save(notes)
                return note
        note = {
            "id": uuid.uuid4().hex[:12],
            "content": content,
            "source_agent": source_agent,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "share": normalized_share,
        }
        notes.append(note)
        _save(notes)
        return note


def update_note_share(note_id: str, share: Any) -> dict[str, Any] | None:
    with _LOCK:
        notes = _load()
        for note in notes:
            if note.get("id") == note_id:
                note["share"] = normalize_share(share)
                _save(notes)
                return note
    return None


def delete_note(note_id: str, *, requester_agent: str | None) -> bool:
    """Delete a note. ``requester_agent=None`` means the user UI."""
    with _LOCK:
        notes = _load()
        kept = []
        deleted = False
        for note in notes:
            if note.get("id") == note_id and (
                requester_agent is None
                or note.get("source_agent") == requester_agent
            ):
                deleted = True
                continue
            kept.append(note)
        if deleted:
            _save(kept)
        return deleted
