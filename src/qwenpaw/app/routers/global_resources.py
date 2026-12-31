# -*- coding: utf-8 -*-
"""Global (shared) connectors and coding standards API.

Global connectors are ordinary MCP driver cards stored in the global
layer; see ``app/global_resources.py`` for share-scope, inheritance,
override and opt-out rules.  Secrets follow the existing MCP flow and
are never echoed beyond what the MCP client info already returns.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Body, HTTPException, Path as PathParam, Request
from pydantic import BaseModel, Field

from ..agent_context import get_agent_for_request
from ..driver_config_service import DriverConfigService
from ..global_resources import (
    SHARE_KEY,
    card_share,
    classify_global_card,
    global_workspace,
    list_global_cards,
    normalize_share,
    read_global_standards,
    read_opt_outs,
    reconcile_agent,
    reconcile_all_agents,
    write_global_standards,
    write_opt_outs,
)
from ..mcp.config_service import MCPConfigService
from ..shared_memory import (
    add_note,
    delete_note,
    list_notes,
    update_note_share,
)
from ..mcp.schemas import MCPClientCreateRequest, MCPClientUpdateRequest

router = APIRouter(prefix="/config/global", tags=["global-resources"])


class ShareScope(BaseModel):
    mode: Literal["all", "agents"] = "all"
    agents: list[str] = Field(default_factory=list)


class GlobalConnectorCreate(BaseModel):
    client: MCPClientCreateRequest
    share: ShareScope = Field(default_factory=ShareScope)


class GlobalConnectorUpdate(BaseModel):
    client: MCPClientUpdateRequest
    share: ShareScope | None = None


class OptOutUpdate(BaseModel):
    name: str
    opted_out: bool


class GlobalStandards(BaseModel):
    content: str = ""
    share: ShareScope = Field(default_factory=ShareScope)


def _global_service() -> MCPConfigService:
    return MCPConfigService(global_workspace())


async def _set_share(key: str, share: ShareScope) -> None:
    driver_config = DriverConfigService(global_workspace())
    card = await driver_config.load_card(key, protocol="mcp")
    config = dict(card.config or {})
    config[SHARE_KEY] = normalize_share(share.model_dump())
    await driver_config.card_store.save(replace(card, config=config))


async def _global_connector_payload(request: Request) -> dict[str, Any]:
    agent = await get_agent_for_request(request)
    agent_id = str(getattr(agent, "agent_id", "") or "default")
    workspace_dir = Path(agent.workspace_dir)
    await reconcile_agent(agent_id, workspace_dir)

    service = _global_service()
    global_cards = await list_global_cards()
    agent_driver = DriverConfigService(agent)
    agent_cards = await agent_driver.list_cards(protocol="mcp")
    by_name = {card.name: card for card in agent_cards}
    opt_outs = read_opt_outs(workspace_dir)

    connectors = []
    for card in global_cards:
        info = await service.build_info_from_card(card)
        connectors.append(
            {
                "info": info.model_dump(),
                "share": card_share(card),
                "state": classify_global_card(
                    card,
                    agent_id=agent_id,
                    agent_cards_by_name=by_name,
                    opt_outs=opt_outs,
                ),
            },
        )
    return {"agent_id": agent_id, "connectors": connectors}


@router.get("/connectors", summary="List global connectors")
async def list_global_connectors(request: Request) -> dict[str, Any]:
    return await _global_connector_payload(request)


@router.post("/connectors/{key}", summary="Create a global connector")
async def create_global_connector(
    request: Request,
    body: GlobalConnectorCreate = Body(...),
    key: str = PathParam(...),
) -> dict[str, Any]:
    global_workspace().workspace_dir.mkdir(parents=True, exist_ok=True)
    await _global_service().create_client(key, body.client)
    await _set_share(key, body.share)
    await reconcile_all_agents()
    return await _global_connector_payload(request)


@router.put("/connectors/{key}", summary="Update a global connector")
async def update_global_connector(
    request: Request,
    body: GlobalConnectorUpdate = Body(...),
    key: str = PathParam(...),
) -> dict[str, Any]:
    await _global_service().update_client(key, body.client)
    if body.share is not None:
        await _set_share(key, body.share)
    await reconcile_all_agents()
    return await _global_connector_payload(request)


@router.patch("/connectors/{key}/share", summary="Set share scope")
async def update_global_connector_share(
    request: Request,
    body: ShareScope = Body(...),
    key: str = PathParam(...),
) -> dict[str, Any]:
    await _set_share(key, body)
    await reconcile_all_agents()
    return await _global_connector_payload(request)


@router.delete("/connectors/{key}", summary="Delete a global connector")
async def delete_global_connector(
    request: Request,
    key: str = PathParam(...),
) -> dict[str, Any]:
    await _global_service().delete_client(key)
    await reconcile_all_agents()
    return await _global_connector_payload(request)


@router.patch("/connectors/opt-out", summary="Opt current agent out/in")
async def update_opt_out(
    request: Request,
    body: OptOutUpdate = Body(...),
) -> dict[str, Any]:
    agent = await get_agent_for_request(request)
    workspace_dir = Path(agent.workspace_dir)
    opt_outs = set(read_opt_outs(workspace_dir))
    if body.opted_out:
        opt_outs.add(body.name)
    else:
        opt_outs.discard(body.name)
    write_opt_outs(workspace_dir, opt_outs)
    return await _global_connector_payload(request)


@router.get("/standards", response_model=GlobalStandards)
async def get_global_standards() -> GlobalStandards:
    content, share = await asyncio.to_thread(read_global_standards)
    return GlobalStandards(content=content, share=ShareScope(**share))


@router.put("/standards", response_model=GlobalStandards)
async def put_global_standards(
    body: GlobalStandards = Body(...),
) -> GlobalStandards:
    share = await asyncio.to_thread(
        write_global_standards,
        body.content,
        body.share.model_dump(),
    )
    return GlobalStandards(content=body.content, share=ShareScope(**share))


class SharedMemoryNote(BaseModel):
    content: str
    share: ShareScope = Field(default_factory=ShareScope)


@router.get("/shared-memory", summary="List shared memory notes")
async def list_shared_memory() -> dict[str, Any]:
    return {"notes": list_notes()}


@router.post("/shared-memory", summary="Add a shared memory note (user)")
async def create_shared_memory(
    body: SharedMemoryNote = Body(...),
) -> dict[str, Any]:
    try:
        note = add_note(
            body.content,
            source_agent="user",
            share=body.share.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return {"note": note}


@router.patch(
    "/shared-memory/{note_id}/share",
    summary="Set a note's share scope",
)
async def update_shared_memory_share(
    body: ShareScope = Body(...),
    note_id: str = PathParam(...),
) -> dict[str, Any]:
    note = update_note_share(note_id, body.model_dump())
    if note is None:
        raise HTTPException(404, detail="shared memory note not found")
    return {"note": note}


@router.delete("/shared-memory/{note_id}", summary="Delete a note (user)")
async def delete_shared_memory(
    note_id: str = PathParam(...),
) -> dict[str, Any]:
    if not delete_note(note_id, requester_agent=None):
        raise HTTPException(404, detail="shared memory note not found")
    return {"deleted": note_id}
