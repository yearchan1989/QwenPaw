# -*- coding: utf-8 -*-
"""Tools for the cross-agent shared memory pool.

``share_memory`` explicitly publishes a note to other agents (private
project memory is never shared automatically); ``search_shared_memory``
reads notes shared with the calling agent.  The source agent is taken
from the runtime context, never from tool arguments, so an agent
cannot impersonate another source.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from agentscope.message import TextBlock, ToolResultState
from agentscope.tool import ToolChunk

from ...runtime.tool_registry import tool_descriptor

logger = logging.getLogger(__name__)


def _chunk(text: str) -> ToolChunk:
    return ToolChunk(
        is_last=True,
        state=ToolResultState.SUCCESS,
        content=[TextBlock(type="text", text=text)],
    )


def _calling_agent_id() -> str:
    from ...app.agent_context import get_current_agent_id

    return get_current_agent_id()


@tool_descriptor(
    async_execution=True,
    tool_type="internal",
    policy_name="ShareMemory",
    ui_description="Share a note with other agents",
    ui_icon="📝",
)
async def share_memory(
    content: str,
    agents: Optional[List[str]] = None,
) -> ToolChunk:
    """Publish a note to the shared memory pool for other agents.

    Use this for cross-project findings other agents should know
    (shared infrastructure, conventions, gotchas).  Private project
    memory is never shared unless you call this tool explicitly.
    Never include secrets, tokens or passwords.

    Args:
        content: The note text.
        agents: Agent ids to share with.  Omit or pass an empty list
            to share with all agents (including future ones).

    Returns:
        Confirmation with the note id and share scope.
    """
    from ...app.shared_memory import add_note

    agent_id = _calling_agent_id()
    share = (
        {"mode": "agents", "agents": agents}
        if agents
        else {"mode": "all", "agents": []}
    )
    try:
        note = add_note(content, source_agent=agent_id, share=share)
    except ValueError as exc:
        return _chunk(f"Error: {exc}")
    scope = (
        "all agents"
        if note["share"]["mode"] == "all"
        else f"agents {note['share']['agents']}"
    )
    return _chunk(
        f"Shared memory note {note['id']} published by {agent_id} "
        f"to {scope}.",
    )


@tool_descriptor(
    async_execution=True,
    tool_type="internal",
    policy_name="SearchSharedMemory",
    decision_model_no_target_read=True,
    ui_description="Search shared memory from other agents",
    ui_icon="🔎",
)
async def search_shared_memory(
    query: str = "",
    max_results: int = 10,
) -> ToolChunk:
    """Search the shared memory pool for notes visible to you.

    Check this at the start of cross-project work: other agents may
    have published findings, conventions or gotchas.  Only notes
    shared with you (or all agents), plus your own, are returned.

    Args:
        query: Keywords; empty returns the most recent notes.
        max_results: Maximum notes to return.

    Returns:
        Matching notes with source agent and creation time.
    """
    from ...app.shared_memory import search_notes

    agent_id = _calling_agent_id()
    notes = search_notes(agent_id, query, limit=max_results)
    if not notes:
        return _chunk("No shared memory notes found.")
    lines = []
    for note in notes:
        lines.append(
            f"- [{note.get('id')}] from {note.get('source_agent')} "
            f"at {note.get('created_at')}:\n{note.get('content')}",
        )
    return _chunk("\n\n".join(lines))
