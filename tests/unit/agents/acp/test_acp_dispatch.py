# -*- coding: utf-8 -*-
"""Unit tests for ACP dispatch: MCP forwarding + standards dispatch."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from acp.schema import HttpMcpServer, McpServerStdio, SseMcpServer

from qwenpaw.agents.acp.dispatch import (
    STANDARDS_MAX_BYTES,
    build_acp_mcp_servers,
    card_to_acp_mcp_server,
    dispatch_standards_prompt,
    ensure_claude_md,
    find_standards_file,
    read_standards,
    resolve_forwarded_mcp_servers,
)


def _card(name="connector-figma", endpoint=None, enabled=True, credentials=None):
    return SimpleNamespace(
        name=name,
        endpoint=endpoint
        or {
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "figma-developer-mcp", "--stdio"],
        },
        enabled=enabled,
        credentials=credentials or {},
        config={},
    )


class TestCardConversion:
    def test_stdio_with_env_substitution(self):
        server = card_to_acp_mcp_server(
            _card(),
            env={"FIGMA_API_KEY": "figd_secret"},
            platform="linux",
        )
        assert isinstance(server, McpServerStdio)
        assert server.name == "connector-figma"
        assert server.command == "npx"
        assert server.args == ["-y", "figma-developer-mcp", "--stdio"]
        assert [(e.name, e.value) for e in server.env] == [
            ("FIGMA_API_KEY", "figd_secret"),
        ]

    def test_stdio_windows_wraps_npx(self):
        server = card_to_acp_mcp_server(_card(), platform="win32")
        assert server.command == "cmd"
        assert server.args == [
            "/c",
            "npx",
            "-y",
            "figma-developer-mcp",
            "--stdio",
        ]

    def test_streamable_http_with_headers(self):
        card = _card(
            name="connector-github",
            endpoint={
                "transport": "streamable_http",
                "url": "https://api.githubcopilot.com/mcp/",
            },
        )
        server = card_to_acp_mcp_server(
            card,
            headers={"Authorization": "Bearer ghp_secret"},
        )
        assert isinstance(server, HttpMcpServer)
        assert server.url == "https://api.githubcopilot.com/mcp/"
        assert [(h.name, h.value) for h in server.headers] == [
            ("Authorization", "Bearer ghp_secret"),
        ]

    def test_sse(self):
        card = _card(
            name="sse-one",
            endpoint={"transport": "sse", "url": "https://example.com/sse"},
        )
        server = card_to_acp_mcp_server(card)
        assert isinstance(server, SseMcpServer)

    @pytest.mark.parametrize(
        "endpoint",
        [
            {"transport": "stdio", "command": ""},
            {"transport": "streamable_http", "url": ""},
            {"transport": "carrier-pigeon"},
        ],
    )
    def test_invalid_cards_skipped(self, endpoint):
        assert card_to_acp_mcp_server(_card(endpoint=endpoint)) is None

    def test_duplicates_dropped_first_wins(self):
        servers = build_acp_mcp_servers(
            [
                (_card(), {"A": "1"}, {}),
                (_card(), {"A": "2"}, {}),
                (_card(name="other"), {}, {}),
            ],
            platform="linux",
        )
        assert [s.name for s in servers] == ["connector-figma", "other"]
        assert servers[0].env[0].value == "1"


class TestResolveForwarded:
    @pytest.mark.asyncio
    async def test_disabled_excluded_and_credential_failure_skipped(
        self,
        tmp_path,
        monkeypatch,
    ):
        from qwenpaw.drivers.contracts import CredentialRef

        cards = [
            _card(name="enabled-one"),
            _card(name="disabled-one", enabled=False),
            _card(
                name="broken-creds",
                credentials={
                    "default": CredentialRef(kind="no-such-kind"),
                },
            ),
        ]

        class _FakeDriverConfig:
            def __init__(self, workspace):
                self.credential_store = None

            async def list_cards(self, *, protocol=None):
                return cards

        monkeypatch.setattr(
            "qwenpaw.app.driver_config_service.DriverConfigService",
            _FakeDriverConfig,
        )
        servers = await resolve_forwarded_mcp_servers(tmp_path)
        assert [s.name for s in servers] == ["enabled-one"]


class TestStandardsDispatch:
    def test_priority_agents_over_qwen_over_claude(self, tmp_path):
        (tmp_path / "CLAUDE.md").write_text("claude rules")
        (tmp_path / "QWEN.md").write_text("qwen rules")
        assert find_standards_file(tmp_path).name == "QWEN.md"
        (tmp_path / "AGENTS.md").write_text("agents rules")
        assert find_standards_file(tmp_path).name == "AGENTS.md"

    def test_prepend_delimited(self, tmp_path):
        (tmp_path / "AGENTS.md").write_text("用繁體中文寫註解。")
        prompt = dispatch_standards_prompt(tmp_path, "fix the bug")
        assert "QwenPaw 派發" in prompt
        assert "AGENTS.md" in prompt
        assert "用繁體中文寫註解。" in prompt
        assert prompt.endswith("fix the bug")

    def test_absent_standards_returns_message_unchanged(self, tmp_path):
        assert dispatch_standards_prompt(tmp_path, "hi") == "hi"
        assert read_standards(tmp_path) is None

    def test_truncation(self, tmp_path):
        (tmp_path / "AGENTS.md").write_bytes(b"x" * (STANDARDS_MAX_BYTES + 100))
        name, content = read_standards(tmp_path)
        assert name == "AGENTS.md"
        assert "已截斷" in content
        assert len(content) < STANDARDS_MAX_BYTES + 200

    def test_claude_md_created_as_reference(self, tmp_path):
        (tmp_path / "AGENTS.md").write_text("rules")
        assert ensure_claude_md(tmp_path) is True
        assert (tmp_path / "CLAUDE.md").read_text() == "@AGENTS.md\n"

    def test_claude_md_never_overwritten(self, tmp_path):
        (tmp_path / "AGENTS.md").write_text("rules")
        (tmp_path / "CLAUDE.md").write_text("my own claude rules")
        assert ensure_claude_md(tmp_path) is False
        assert (tmp_path / "CLAUDE.md").read_text() == "my own claude rules"

    def test_claude_md_not_created_without_agents_md(self, tmp_path):
        assert ensure_claude_md(tmp_path) is False
        assert not (tmp_path / "CLAUDE.md").exists()

    def test_dispatch_syncs_claude_md(self, tmp_path):
        (tmp_path / "AGENTS.md").write_text("rules")
        dispatch_standards_prompt(tmp_path, "task")
        assert (tmp_path / "CLAUDE.md").read_text() == "@AGENTS.md\n"
