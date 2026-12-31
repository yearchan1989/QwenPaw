# -*- coding: utf-8 -*-
"""Shared memory pool: share filtering and write/delete permissions."""
from __future__ import annotations

import pytest

from qwenpaw.app import global_resources as gr
from qwenpaw.app import shared_memory as sm


@pytest.fixture()
def global_home(tmp_path, monkeypatch):
    monkeypatch.setattr(gr, "WORKING_DIR", tmp_path)
    return tmp_path


def test_share_filtering(global_home) -> None:
    sm.add_note("俾全部", source_agent="proj-a")
    sm.add_note(
        "只俾 b",
        source_agent="proj-a",
        share={"mode": "agents", "agents": ["proj-b"]},
    )
    assert [n["content"] for n in sm.visible_notes("proj-b")] == [
        "俾全部",
        "只俾 b",
    ]
    assert [n["content"] for n in sm.visible_notes("proj-c")] == ["俾全部"]
    # Source always sees its own notes.
    assert len(sm.visible_notes("proj-a")) == 2
    # Search respects visibility.
    assert sm.search_notes("proj-c", "只俾") == []
    assert len(sm.search_notes("proj-b", "只俾")) == 1


def test_dedupe_and_delete_permission(global_home) -> None:
    first = sm.add_note("同一條", source_agent="proj-a")
    again = sm.add_note(
        "同一條",
        source_agent="proj-a",
        share={"mode": "agents", "agents": ["proj-b"]},
    )
    assert first["id"] == again["id"]
    assert len(sm.list_notes()) == 1
    # Another agent cannot delete it; source and user can.
    assert sm.delete_note(first["id"], requester_agent="proj-b") is False
    assert sm.delete_note(first["id"], requester_agent="proj-a") is True
    note = sm.add_note("用戶筆記", source_agent="user")
    assert sm.delete_note(note["id"], requester_agent=None) is True


def test_empty_and_oversize_rejected(global_home) -> None:
    with pytest.raises(ValueError):
        sm.add_note("  ", source_agent="proj-a")
    with pytest.raises(ValueError):
        sm.add_note("x" * (sm.MAX_CONTENT_CHARS + 1), source_agent="proj-a")
