# -*- coding: utf-8 -*-
"""Global (shared) connectors and coding standards.

Chan runs one agent per project; some resources are shared across
projects.  This module adds a global layer on top of the existing
per-agent driver cards without changing the driver runtime:

- Global connector cards live in ``WORKING_DIR/global/drivers`` (same
  DriverCard YAML format, credentials in ``global/credentials.yaml``).
- Each global card carries a share scope in ``card.config``:
  ``qwenpaw_global_share = {"mode": "all"|"agents", "agents": [...]}``.
  ``all`` (default) shares with every agent, including future ones;
  ``agents`` shares only with the listed agent ids (new agents are not
  auto-added).
- Inheritance is materialised: ``reconcile_agent`` syncs a managed copy
  of each inherited global card into the agent workspace (marked
  ``qwenpaw_managed_global``), copying referenced credentials, so the
  agent runtime and ACP forwarding see exactly the effective set with
  no runtime changes.  Managed copies are refreshed/removed by
  reconcile; non-managed same-name agent cards are never touched.

Priority (highest first):
1. Agent-owned card with the same name overrides the global one.
2. Per-agent opt-out (``global_opt_out.json`` in the workspace)
   disables inheritance for that agent.
3. Share scope: an agent outside the share list does not inherit.
4. Otherwise the global card is inherited (its own ``enabled`` flag
   still applies).

Global coding standards live in ``global/standards.md`` with the same
share scope in ``global/standards-share.json``; dispatch merges global
first, project standards second (project wins on conflict).
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable

from ..constant import WORKING_DIR
from ..drivers.constants import PROTOCOL_MCP
from ..drivers.contracts import DriverCard, iter_credential_refs
from ..drivers.credentials.store import AsyncCredentialStore
from ..drivers.errors import CredentialNotFoundError
from ..drivers.storage import AsyncDriverCardStore

logger = logging.getLogger(__name__)

SHARE_KEY = "qwenpaw_global_share"
MANAGED_KEY = "qwenpaw_managed_global"
OPT_OUT_FILENAME = "global_opt_out.json"


def global_dir() -> Path:
    return Path(WORKING_DIR) / "global"


def global_workspace() -> SimpleNamespace:
    """Pseudo-workspace so MCPConfigService works on the global layer."""
    return SimpleNamespace(
        workspace_dir=global_dir(),
        agent_id="__global__",
    )


def normalize_share(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict) and raw.get("mode") == "agents":
        agents = [
            str(item).strip()
            for item in raw.get("agents") or []
            if str(item).strip()
        ]
        return {"mode": "agents", "agents": sorted(set(agents))}
    return {"mode": "all", "agents": []}


def card_share(card: Any) -> dict[str, Any]:
    config = getattr(card, "config", None) or {}
    return normalize_share(config.get(SHARE_KEY))


def share_allows(share: dict[str, Any], agent_id: str) -> bool:
    share = normalize_share(share)
    if share["mode"] == "all":
        return True
    return agent_id in share["agents"]


def is_managed_copy(card: Any) -> bool:
    config = getattr(card, "config", None) or {}
    return isinstance(config.get(MANAGED_KEY), dict)


def classify_global_card(
    card: Any,
    *,
    agent_id: str,
    agent_cards_by_name: dict[str, Any],
    opt_outs: Iterable[str],
) -> str:
    """Per-agent state of a global card for UI display."""
    existing = agent_cards_by_name.get(card.name)
    if existing is not None and not is_managed_copy(existing):
        return "overridden"
    if card.name in set(opt_outs):
        return "opted_out"
    if not share_allows(card_share(card), agent_id):
        return "not_shared"
    return "inherited"


def desired_managed_cards(
    global_cards: Iterable[Any],
    *,
    agent_id: str,
    agent_cards_by_name: dict[str, Any],
    opt_outs: Iterable[str],
) -> dict[str, Any]:
    """Global cards that should exist as managed copies for this agent."""
    opt_out_set = set(opt_outs)
    desired: dict[str, Any] = {}
    for card in global_cards:
        state = classify_global_card(
            card,
            agent_id=agent_id,
            agent_cards_by_name=agent_cards_by_name,
            opt_outs=opt_out_set,
        )
        if state == "inherited":
            desired[card.name] = card
    return desired


def _card_fingerprint(card: DriverCard) -> str:
    payload = {
        "name": card.name,
        "protocol": card.protocol,
        "endpoint": card.endpoint,
        "credentials": {
            alias: {"kind": ref.kind, "ref": ref.ref}
            for alias, ref in sorted(card.credentials.items())
        },
        "enabled": card.enabled,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode(),
    ).hexdigest()


def managed_copy_of(card: DriverCard) -> DriverCard:
    config = {
        key: value
        for key, value in (card.config or {}).items()
        if key not in (SHARE_KEY, MANAGED_KEY)
    }
    config[MANAGED_KEY] = {
        "source": card.name,
        "fingerprint": _card_fingerprint(card),
    }
    return replace(card, config=config)


def read_opt_outs(workspace_dir: Path) -> list[str]:
    path = Path(workspace_dir) / OPT_OUT_FILENAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    names = data.get("connectors") if isinstance(data, dict) else data
    if not isinstance(names, list):
        return []
    return sorted({str(item) for item in names if str(item).strip()})


def write_opt_outs(workspace_dir: Path, names: Iterable[str]) -> list[str]:
    cleaned = sorted({str(item) for item in names if str(item).strip()})
    path = Path(workspace_dir) / OPT_OUT_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"connectors": cleaned}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return cleaned


async def _load_cards(cards_dir: Path) -> list[DriverCard]:
    store = AsyncDriverCardStore(cards_dir)
    cards: list[DriverCard] = []
    for path in await store.list_paths(protocols={PROTOCOL_MCP}):
        try:
            cards.append(await store.load_path(path))
        except Exception as exc:  # noqa: BLE001 - skip broken card
            logger.warning("Skipping unreadable driver card %s: %s", path, exc)
    return cards


async def list_global_cards() -> list[DriverCard]:
    return await _load_cards(global_dir() / "drivers")


async def reconcile_agent(agent_id: str, workspace_dir: Path) -> dict[str, Any]:
    """Sync managed copies of inherited global cards into a workspace.

    Never touches agent-owned cards.  Returns a summary for logging/UI.
    """
    workspace_dir = Path(workspace_dir)
    global_cards = await list_global_cards()
    agent_store = AsyncDriverCardStore(workspace_dir / "drivers")
    agent_cards = await _load_cards(workspace_dir / "drivers")
    by_name = {card.name: card for card in agent_cards}
    opt_outs = read_opt_outs(workspace_dir)
    desired = desired_managed_cards(
        global_cards,
        agent_id=agent_id,
        agent_cards_by_name=by_name,
        opt_outs=opt_outs,
    )

    global_credentials = AsyncCredentialStore(
        global_dir() / "credentials.yaml",
    )
    agent_credentials = AsyncCredentialStore(
        workspace_dir / "credentials.yaml",
    )

    synced: list[str] = []
    for name, card in desired.items():
        copy = managed_copy_of(card)
        existing = by_name.get(name)
        existing_fp = None
        if existing is not None and is_managed_copy(existing):
            existing_fp = existing.config[MANAGED_KEY].get("fingerprint")
        if existing_fp != copy.config[MANAGED_KEY]["fingerprint"]:
            await agent_store.save(copy)
            synced.append(name)
        # Copy referenced credentials so the agent runtime can resolve
        # them from its own store.  Values are never logged.
        for ref in iter_credential_refs(card).values():
            if not ref.ref or ref.ref.startswith("env:"):
                continue
            try:
                record = await global_credentials.get(ref.ref)
            except CredentialNotFoundError:
                continue
            await agent_credentials.put(record)

    removed: list[str] = []
    for card in agent_cards:
        if is_managed_copy(card) and card.name not in desired:
            await agent_store.delete(card.name)
            removed.append(card.name)

    if synced or removed:
        logger.info(
            "Global connectors reconciled for agent %s: synced=%s removed=%s",
            agent_id,
            synced,
            removed,
        )
    return {"synced": synced, "removed": removed, "desired": sorted(desired)}


async def reconcile_all_agents() -> None:
    """Reconcile every configured agent (after a global mutation)."""
    from ..config import load_config

    try:
        profiles = load_config().agents.profiles
    except Exception:  # noqa: BLE001 - reconcile is best-effort
        logger.warning("Could not load agent profiles for reconcile")
        return
    for agent_id, ref in profiles.items():
        workspace = getattr(ref, "workspace_dir", "") or ""
        if not workspace:
            continue
        try:
            await reconcile_agent(agent_id, Path(workspace).expanduser())
        except Exception:  # noqa: BLE001 - one agent must not block others
            logger.warning(
                "Global connector reconcile failed for agent %s",
                agent_id,
                exc_info=True,
            )


# ---------------------------------------------------------------------------
# Global coding standards
# ---------------------------------------------------------------------------


def standards_path() -> Path:
    return global_dir() / "standards.md"


def standards_share_path() -> Path:
    return global_dir() / "standards-share.json"


def read_global_standards() -> tuple[str, dict[str, Any]]:
    try:
        content = standards_path().read_text(encoding="utf-8")
    except OSError:
        content = ""
    try:
        share = normalize_share(
            json.loads(standards_share_path().read_text(encoding="utf-8")),
        )
    except (OSError, ValueError):
        share = normalize_share(None)
    return content, share


def write_global_standards(content: str, share: Any) -> dict[str, Any]:
    normalized = normalize_share(share)
    global_dir().mkdir(parents=True, exist_ok=True)
    standards_path().write_text(content or "", encoding="utf-8")
    standards_share_path().write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return normalized


def global_standards_for_agent(agent_id: str | None) -> str:
    """Global standards text when shared with this agent, else ''."""
    if not agent_id:
        return ""
    content, share = read_global_standards()
    if not content.strip() or not share_allows(share, agent_id):
        return ""
    return content.strip()
