# -*- coding: utf-8 -*-
"""Qwen Code hosting: model dispatch env and install detection."""
from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from qwenpaw.agents.acp import qwen_code
from qwenpaw.agents.acp.qwen_code import (
    QwenCodeModelError,
    build_qwen_code_model_env,
    dispatched_model_env_for_runner,
    node_major,
    parse_version,
    wrap_windows_command,
)


def _provider(**overrides):
    values = {
        "id": "relay-openai",
        "chat_model": "OpenAIChatModel",
        "api_key": "sk-relay-secret",
        "base_url": "https://relay.example/v1",
        "require_api_key": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_build_env_openai_compatible_relay() -> None:
    env = build_qwen_code_model_env(_provider(), "gpt-6.3-sol")
    assert env == {
        "OPENAI_API_KEY": "sk-relay-secret",
        "OPENAI_BASE_URL": "https://relay.example/v1",
        "OPENAI_MODEL": "gpt-6.3-sol",
    }


def test_build_env_responses_wire_api() -> None:
    env = build_qwen_code_model_env(
        _provider(chat_model="OpenAIResponseModel"),
        "gpt-6.3-sol",
    )
    assert env["OPENAI_WIRE_API"] == "responses"


def test_build_env_rejects_unsupported_and_missing_key() -> None:
    with pytest.raises(QwenCodeModelError):
        build_qwen_code_model_env(
            _provider(chat_model="AnthropicChatModel"),
            "claude-x",
        )
    with pytest.raises(QwenCodeModelError) as excinfo:
        build_qwen_code_model_env(_provider(api_key=""), "gpt-x")
    assert "sk-" not in str(excinfo.value)
    with pytest.raises(QwenCodeModelError):
        build_qwen_code_model_env(None, "gpt-x")


def test_dispatch_only_for_qwen_code_with_model_selected(
    monkeypatch,
    caplog,
) -> None:
    config = SimpleNamespace(
        model_provider_id="relay-openai",
        model_id="gpt-6.3-sol",
    )
    monkeypatch.setattr(
        qwen_code,
        "resolve_qwen_code_model_env",
        lambda provider_id, model_id: build_qwen_code_model_env(
            _provider(),
            model_id,
        ),
    )
    with caplog.at_level(logging.INFO):
        env = dispatched_model_env_for_runner("qwen_code", config)
    assert env["OPENAI_MODEL"] == "gpt-6.3-sol"
    # The API key must never reach the log.
    assert "sk-relay-secret" not in caplog.text

    # Other runners and unconfigured qwen_code keep their own login.
    assert dispatched_model_env_for_runner("claude_code", config) == {}
    empty = SimpleNamespace(model_provider_id="", model_id="")
    assert dispatched_model_env_for_runner("qwen_code", empty) == {}


def test_version_parsing_and_windows_wrap(monkeypatch) -> None:
    assert parse_version("qwen 0.30.6\n") == "0.30.6"
    assert parse_version("no version here") == ""
    assert node_major("v22.11.0") == 22
    assert node_major("v20.19.2") == 20

    monkeypatch.setattr(qwen_code.sys, "platform", "win32")
    assert wrap_windows_command(["qwen", "--version"]) == [
        "cmd",
        "/c",
        "qwen",
        "--version",
    ]
    assert wrap_windows_command(["C:\\tools\\qwen.cmd", "--acp"]) == [
        "cmd",
        "/c",
        "C:\\tools\\qwen.cmd",
        "--acp",
    ]
    assert wrap_windows_command(["node", "--version"]) == [
        "node",
        "--version",
    ]

    monkeypatch.setattr(qwen_code.sys, "platform", "linux")
    assert wrap_windows_command(["qwen", "--version"]) == [
        "qwen",
        "--version",
    ]


@pytest.fixture(autouse=True)
def _no_bundled_runtime(monkeypatch):
    monkeypatch.delenv("QWENPAW_DESKTOP_NODE_RUNTIME", raising=False)


def test_detect_status_not_installed(monkeypatch) -> None:
    monkeypatch.setattr(
        qwen_code.shutil,
        "which",
        lambda name: "/usr/bin/node" if name == "node" else None,
    )
    monkeypatch.setattr(
        qwen_code,
        "_run_capture",
        lambda argv, timeout: (0, "v22.11.0"),
    )
    status = qwen_code.detect_qwen_code_status()
    assert status.installed is False
    assert status.node_ok is True
    assert "npm install -g @qwen-code/qwen-code@latest" in (
        status.manual_install_command
    )


def test_detect_status_installed(monkeypatch) -> None:
    monkeypatch.setattr(
        qwen_code.shutil,
        "which",
        lambda name: f"/usr/bin/{name}",
    )

    def fake_run(argv, timeout):
        if "--version" in argv and "node" in argv[0]:
            return 0, "v22.11.0"
        return 0, "0.30.6"

    monkeypatch.setattr(qwen_code, "_run_capture", fake_run)
    status = qwen_code.detect_qwen_code_status()
    assert status.installed is True
    assert status.version == "0.30.6"


def test_detect_status_bundled_windows(monkeypatch, tmp_path) -> None:
    # Desktop package layout: qwen.cmd next to node.exe in node-runtime.
    (tmp_path / "node.exe").write_text("")
    (tmp_path / "npm.cmd").write_text("")
    (tmp_path / "qwen.cmd").write_text("")
    monkeypatch.setenv("QWENPAW_DESKTOP_NODE_RUNTIME", str(tmp_path))
    monkeypatch.setattr(qwen_code.sys, "platform", "win32")
    # Nothing on PATH: detection must come from the bundled runtime.
    monkeypatch.setattr(qwen_code.shutil, "which", lambda name: None)
    seen = []

    def fake_run(argv, timeout):
        seen.append(argv[0])
        if argv[0].endswith("node.exe"):
            return 0, "v22.23.4"
        return 0, "0.30.6"

    monkeypatch.setattr(qwen_code, "_run_capture", fake_run)
    status = qwen_code.detect_qwen_code_status()
    assert status.installed is True
    assert status.bundled is True
    assert status.version == "0.30.6"
    assert status.node_ok is True
    assert status.command_path.endswith("qwen.cmd")
    assert "bundled" in status.message
    assert seen[0].endswith("node.exe")


def test_detect_status_bundled_posix_bin(monkeypatch, tmp_path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "node").write_text("")
    (bin_dir / "qwen").write_text("")
    monkeypatch.setenv("QWENPAW_DESKTOP_NODE_RUNTIME", str(tmp_path))
    monkeypatch.setattr(qwen_code.sys, "platform", "linux")
    monkeypatch.setattr(qwen_code.shutil, "which", lambda name: None)

    def fake_run(argv, timeout):
        if argv[0].endswith("/node"):
            return 0, "v22.23.4"
        return 0, "0.30.6"

    monkeypatch.setattr(qwen_code, "_run_capture", fake_run)
    status = qwen_code.detect_qwen_code_status()
    assert status.installed is True
    assert status.bundled is True
    assert status.command_path.endswith("bin/qwen")


def test_install_repairs_into_bundled_runtime(monkeypatch, tmp_path) -> None:
    # Bundled node/npm present but qwen missing (damaged bundle): the
    # install must use bundled npm with --prefix pointing at the
    # runtime root, not a system npm global install.
    (tmp_path / "node.exe").write_text("")
    (tmp_path / "npm.cmd").write_text("")
    monkeypatch.setenv("QWENPAW_DESKTOP_NODE_RUNTIME", str(tmp_path))
    monkeypatch.setattr(qwen_code.sys, "platform", "win32")
    monkeypatch.setattr(qwen_code.shutil, "which", lambda name: None)
    install_argv = []

    def fake_run(argv, timeout):
        if argv[0].endswith("node.exe"):
            return 0, "v22.23.4"
        if "install" in argv:
            install_argv.extend(argv)
            (tmp_path / "qwen.cmd").write_text("")
            return 0, "added 1 package"
        return 0, "0.30.6"

    monkeypatch.setattr(qwen_code, "_run_capture", fake_run)
    result = qwen_code.install_qwen_code()
    assert result.success is True
    assert result.status is not None
    assert result.status.installed is True
    assert result.status.bundled is True
    assert install_argv[0].endswith("npm.cmd")
    assert "--prefix" in install_argv
    assert install_argv[install_argv.index("--prefix") + 1] == str(tmp_path)
