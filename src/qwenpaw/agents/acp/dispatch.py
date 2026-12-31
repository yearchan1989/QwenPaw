# -*- coding: utf-8 -*-
"""Dispatch QwenPaw-managed capabilities to external ACP runners.

QwenPaw is the single setup point: connectors/MCP clients and the project
coding standards are configured once in QwenPaw and handed to the external
code agent when a delegated session starts.

- MCP forwarding: enabled MCP driver cards (including ``connector-*``
  clients from the Connectors page) are converted to ACP ``mcp_servers``
  entries for ``new_session``.  Resolved credentials (env/headers, i.e.
  tokens) therefore travel into the external agent process; that is the
  point of the feature and can be disabled per runner
  (``forward_mcp=False``).
- Standards dispatch: the project standards file (``AGENTS.md`` first,
  then ``QWEN.md``, then ``CLAUDE.md``) is prepended to the first
  delegated message, and a missing ``CLAUDE.md`` is created as an
  ``@AGENTS.md`` reference so Claude Code follows the same file.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable

from acp.schema import (
    EnvVariable,
    HttpHeader,
    HttpMcpServer,
    McpServerStdio,
    SseMcpServer,
)

logger = logging.getLogger(__name__)

# Launchers that ship as .cmd shims on Windows and therefore cannot be
# spawned directly by CreateProcess (asyncio subprocess exec).
_WINDOWS_CMD_SHIMS = {"npx", "npm", "yarn", "pnpm", "bunx"}

STANDARDS_FILENAMES = ("AGENTS.md", "QWEN.md", "CLAUDE.md")
STANDARDS_MAX_BYTES = 32 * 1024


def windows_stdio_command(command, args, platform=None):
    """Wrap a stdio MCP command in ``cmd /c`` when Windows requires it.

    ``npx`` and friends are ``.cmd`` batch shims on Windows; spawning them
    directly fails with ``[WinError 193] %1 is not a valid Win32
    application``. Real executables (``node``, ``uvx``, ``python`` …) and
    non-Windows platforms pass through unchanged, as does a command that
    already goes through ``cmd``.

    Applied both when QwenPaw launches an MCP server itself and when a
    stdio server definition is forwarded to an external ACP runner, since
    the runner launches it the same way on the same Windows machine.
    """
    if (platform or sys.platform) != "win32":
        return command, list(args)
    base = os.path.basename(str(command).strip().strip('"')).lower()
    if base in {"cmd", "cmd.exe"}:
        return command, list(args)
    stem, _, ext = base.rpartition(".")
    if base in _WINDOWS_CMD_SHIMS or (stem and ext in {"cmd", "bat"}):
        return "cmd", ["/c", command, *args]
    return command, list(args)


# ---------------------------------------------------------------------------
# MCP forwarding
# ---------------------------------------------------------------------------


def card_to_acp_mcp_server(
    card: Any,
    *,
    env: dict[str, Any] | None = None,
    headers: dict[str, Any] | None = None,
    platform: str | None = None,
):
    """Convert one resolved MCP driver card to an ACP mcp_servers entry.

    Returns ``None`` (with a log line) for cards that cannot be forwarded:
    unsupported transport, missing command/url.  ``env``/``headers`` must
    already be credential-resolved by the caller.
    """
    endpoint = getattr(card, "endpoint", None) or {}
    transport = str(endpoint.get("transport") or "stdio")
    name = str(getattr(card, "name", "") or "").strip()
    if not name:
        logger.warning("Skipping MCP card without a name for ACP forwarding")
        return None

    if transport == "stdio":
        command = str(endpoint.get("command") or "").strip()
        if not command:
            logger.warning(
                "Skipping MCP card %s for ACP forwarding: no command",
                name,
            )
            return None
        args = [str(item) for item in endpoint.get("args") or []]
        command, args = windows_stdio_command(command, args, platform=platform)
        return McpServerStdio(
            name=name,
            command=command,
            args=args,
            env=[
                EnvVariable(name=str(key), value=str(value))
                for key, value in sorted((env or {}).items())
            ],
        )

    if transport in {"streamable_http", "sse"}:
        url = str(endpoint.get("url") or "").strip()
        if not url:
            logger.warning(
                "Skipping MCP card %s for ACP forwarding: no url",
                name,
            )
            return None
        header_list = [
            HttpHeader(name=str(key), value=str(value))
            for key, value in sorted((headers or {}).items())
        ]
        if transport == "streamable_http":
            return HttpMcpServer(
                type="http",
                name=name,
                url=url,
                headers=header_list,
            )
        return SseMcpServer(
            type="sse",
            name=name,
            url=url,
            headers=header_list,
        )

    logger.warning(
        "Skipping MCP card %s for ACP forwarding: unsupported transport %s",
        name,
        transport,
    )
    return None


def build_acp_mcp_servers(
    resolved: Iterable[tuple[Any, dict[str, Any], dict[str, Any]]],
    *,
    platform: str | None = None,
) -> list:
    """Convert ``(card, env, headers)`` triples, dropping dupes/invalid."""
    servers: list = []
    seen: set[str] = set()
    for card, env, headers in resolved:
        server = card_to_acp_mcp_server(
            card,
            env=env,
            headers=headers,
            platform=platform,
        )
        if server is None:
            continue
        if server.name in seen:
            logger.warning(
                "Skipping duplicate MCP server name for ACP forwarding: %s",
                server.name,
            )
            continue
        seen.add(server.name)
        servers.append(server)
    return servers


async def resolve_forwarded_mcp_servers(
    workspace_dir: Path,
    agent_id: str | None = None,
) -> list:
    """Resolve the agent's enabled MCP cards into ACP mcp_servers entries.

    Inherited global connectors are reconciled into the workspace first,
    so the forwarded set matches what the agent itself can use.
    Credential resolution mirrors ``HarnessCapabilityResolver``.  A card
    that fails to resolve is skipped and logged; it never fails the whole
    delegation.  Secret values are never logged.
    """
    if agent_id:
        try:
            from ...app.global_resources import reconcile_agent

            await reconcile_agent(agent_id, Path(workspace_dir))
        except Exception:  # noqa: BLE001 - forwarding must not block work
            logger.warning(
                "Global connector reconcile failed before ACP forwarding",
                exc_info=True,
            )
    from ...app.driver_config_service import DriverConfigService
    from ...drivers.constants import (
        CREDENTIAL_ALIAS_DEFAULT,
        CREDENTIAL_KIND_NONE,
        PROTOCOL_MCP,
    )
    from ...drivers.contracts import CredentialRef
    from ...drivers.credentials.bindings import (
        implicit_auth_headers,
        resolve_binding,
        resolve_credentials,
    )
    from ...drivers.credentials.providers import build_provider

    driver_config = DriverConfigService(
        SimpleNamespace(workspace_dir=Path(workspace_dir)),
    )
    resolved: list[tuple[Any, dict[str, Any], dict[str, Any]]] = []
    for card in await driver_config.list_cards(protocol=PROTOCOL_MCP):
        if not card.enabled:
            continue
        try:
            if card.credentials:
                providers = {
                    alias: build_provider(
                        reference,
                        driver_config.credential_store,
                    )
                    for alias, reference in card.credentials.items()
                }
            else:
                providers = {
                    CREDENTIAL_ALIAS_DEFAULT: build_provider(
                        CredentialRef(kind=CREDENTIAL_KIND_NONE),
                        driver_config.credential_store,
                    ),
                }
            try:
                credentials = await resolve_credentials(providers)
            finally:
                for provider in providers.values():
                    await provider.close()
            endpoint = card.endpoint or {}
            env = resolve_binding(endpoint.get("env") or {}, credentials)
            headers = resolve_binding(
                endpoint.get("headers") or {},
                credentials,
            )
            headers.update(implicit_auth_headers(credentials, headers))
        except Exception as exc:  # noqa: BLE001 - skip card, keep delegating
            logger.warning(
                "Skipping MCP card %s for ACP forwarding: credential "
                "resolution failed (%s)",
                card.name,
                type(exc).__name__,
            )
            continue
        resolved.append((card, env, headers))
    return build_acp_mcp_servers(resolved)


# ---------------------------------------------------------------------------
# Coding-standards dispatch
# ---------------------------------------------------------------------------


def find_standards_file(cwd: str | Path) -> Path | None:
    """Return the project standards file in ``cwd``, by priority."""
    base = Path(cwd)
    for filename in STANDARDS_FILENAMES:
        candidate = base / filename
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def read_standards(cwd: str | Path) -> tuple[str, str] | None:
    """Return ``(filename, content)`` capped at STANDARDS_MAX_BYTES."""
    path = find_standards_file(cwd)
    if path is None:
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        logger.warning("Could not read standards file %s", path)
        return None
    truncated = len(raw) > STANDARDS_MAX_BYTES
    content = raw[:STANDARDS_MAX_BYTES].decode("utf-8", errors="replace")
    content = content.strip()
    if not content:
        return None
    if truncated:
        content += (
            "\n\n[QwenPaw: 規範檔過長，已截斷至 32KB；"
            "完整內容請直接讀取項目根目錄嘅規範檔。]"
        )
    return path.name, content


def ensure_claude_md(cwd: str | Path) -> bool:
    """Create ``CLAUDE.md`` referencing ``AGENTS.md`` when missing.

    Never overwrites an existing ``CLAUDE.md``.  Returns True when a file
    was created.
    """
    base = Path(cwd)
    agents_md = base / "AGENTS.md"
    claude_md = base / "CLAUDE.md"
    try:
        if not agents_md.is_file() or claude_md.exists():
            return False
        # "x" mode: fail rather than overwrite if it appeared meanwhile.
        with claude_md.open("x", encoding="utf-8") as handle:
            handle.write("@AGENTS.md\n")
    except OSError:
        logger.warning("Could not create CLAUDE.md in %s", base)
        return False
    return True


GLOBAL_STANDARDS_MAX_BYTES = 16 * 1024


def _cap_text(content: str, max_bytes: int, label: str) -> str:
    raw = content.encode("utf-8")
    if len(raw) <= max_bytes:
        return content
    capped = raw[:max_bytes].decode("utf-8", errors="replace").strip()
    return (
        capped
        + f"\n\n[QwenPaw: {label}過長，已截斷至 {max_bytes // 1024}KB。]"
    )


def merged_standards(
    cwd: str | Path,
    agent_id: str | None = None,
) -> str | None:
    """Global standards first, project standards second (project wins).

    Returns ``None`` when neither exists / global is empty or not shared
    with this agent, preserving the previous behaviour.
    """
    sections: list[str] = []
    if agent_id:
        try:
            from ...app.global_resources import global_standards_for_agent

            global_content = global_standards_for_agent(agent_id)
        except Exception:  # noqa: BLE001 - standards must not block work
            logger.warning(
                "Could not read global standards",
                exc_info=True,
            )
            global_content = ""
        if global_content:
            sections.append(
                "----- 全域寫 code 規範開始 -----\n"
                + _cap_text(
                    global_content,
                    GLOBAL_STANDARDS_MAX_BYTES,
                    "全域規範",
                )
                + "\n----- 全域寫 code 規範完 -----",
            )
    project = read_standards(cwd)
    if project is not None:
        filename, content = project
        sections.append(
            f"----- 項目寫 code 規範開始（{filename}）-----\n"
            f"{content}\n"
            "----- 項目寫 code 規範完 -----",
        )
    if not sections:
        return None
    return "\n\n".join(sections)


def dispatch_standards_prompt(
    cwd: str | Path,
    message: str,
    agent_id: str | None = None,
) -> str:
    """Prepend merged coding standards to the first delegated message.

    Also syncs ``CLAUDE.md``.  Returns ``message`` unchanged when there
    are no global (shared) or project standards.
    """
    ensure_claude_md(cwd)
    content = merged_standards(cwd, agent_id=agent_id)
    if content is None:
        return message
    header = (
        "【QwenPaw 派發：寫 code 規範】\n"
        "以下規範由 QwenPaw 統一派發：全域規範在前、項目規範在後，"
        "兩者有衝突時以項目規範為準；同任務指示有衝突時，"
        "以任務指示為準並指出衝突。請嚴格跟隨。\n"
        f"{content}\n\n"
        "【任務】\n"
    )
    return header + message
