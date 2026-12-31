# -*- coding: utf-8 -*-
"""Windows stdio MCP commands that are .cmd shims need ``cmd /c``."""

import pytest

from plugins.protocol.mcp.connection import windows_stdio_command


@pytest.mark.parametrize(
    "command",
    ["npx", "npm", "yarn", "pnpm", "bunx", "NPX", r"C:\Program Files\nodejs\npx.cmd", "run.bat"],
)
def test_windows_wraps_cmd_shims(command):
    wrapped, args = windows_stdio_command(
        command, ["-y", "figma-developer-mcp", "--stdio"], platform="win32"
    )
    assert wrapped == "cmd"
    assert args == ["/c", command, "-y", "figma-developer-mcp", "--stdio"]


@pytest.mark.parametrize(
    "command",
    ["node", "uvx", "python", "cmd", "cmd.exe", r"C:\tools\server.exe"],
)
def test_windows_passes_real_executables_through(command):
    assert windows_stdio_command(command, ["--stdio"], platform="win32") == (
        command,
        ["--stdio"],
    )


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_non_windows_never_wraps(platform):
    assert windows_stdio_command("npx", ["-y", "x"], platform=platform) == (
        "npx",
        ["-y", "x"],
    )
