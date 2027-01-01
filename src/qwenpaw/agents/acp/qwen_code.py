# -*- coding: utf-8 -*-
"""Qwen Code hosting: model dispatch and install management.

QwenPaw can host Qwen Code so the user configures the execution model
once in QwenPaw (e.g. QwenPaw plans with one model, Qwen Code executes
with another) instead of running ``/auth`` inside Qwen Code. At runner
launch the selected provider/model is injected through process
environment variables only: the API key is never written to a Qwen Code
config file, never logged, and never echoed back to the UI.

Only OpenAI-compatible providers are dispatched this way
(``OPENAI_API_KEY`` / ``OPENAI_BASE_URL`` / ``OPENAI_MODEL``, plus
``OPENAI_WIRE_API=responses`` for the Responses protocol), which covers
official OpenAI and third-party relays alike. Anthropic/Gemini-protocol
providers keep using Qwen Code's own configuration.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

logger = logging.getLogger(__name__)

QWEN_CODE_RUNNER = "qwen_code"
QWEN_CODE_NPM_PACKAGE = "@qwen-code/qwen-code@latest"
MANUAL_INSTALL_COMMAND = f"npm install -g {QWEN_CODE_NPM_PACKAGE}"
MIN_NODE_MAJOR = 22


class QwenCodeModelError(ValueError):
    """The configured dispatch model cannot be resolved."""


def build_qwen_code_model_env(provider: Any, model_id: str) -> dict[str, str]:
    """Build env vars dispatching a QwenPaw provider/model to Qwen Code.

    Raises QwenCodeModelError with a user-facing reason (never containing
    the API key) when the provider cannot be dispatched.
    """
    model_id = (model_id or "").strip()
    if provider is None:
        raise QwenCodeModelError(
            "Qwen Code model dispatch: provider not found in QwenPaw.",
        )
    if not model_id:
        raise QwenCodeModelError(
            "Qwen Code model dispatch: no model selected.",
        )
    chat_model = getattr(provider, "chat_model", "")
    if chat_model not in ("OpenAIChatModel", "OpenAIResponseModel"):
        raise QwenCodeModelError(
            "Qwen Code model dispatch only supports OpenAI-compatible "
            f"providers; '{provider.id}' uses {chat_model or 'unknown'}. "
            "Pick an OpenAI-compatible provider or clear the dispatched "
            "model to use Qwen Code's own login.",
        )
    api_key = (getattr(provider, "api_key", "") or "").strip()
    if not api_key and getattr(provider, "require_api_key", True):
        raise QwenCodeModelError(
            f"Qwen Code model dispatch: provider '{provider.id}' has no "
            "API key configured in QwenPaw.",
        )
    base_url = (getattr(provider, "base_url", "") or "").strip()
    if not base_url:
        raise QwenCodeModelError(
            f"Qwen Code model dispatch: provider '{provider.id}' has no "
            "base URL configured in QwenPaw.",
        )
    env = {
        "OPENAI_API_KEY": api_key,
        "OPENAI_BASE_URL": base_url,
        "OPENAI_MODEL": model_id,
    }
    if chat_model == "OpenAIResponseModel":
        env["OPENAI_WIRE_API"] = "responses"
    return env


def resolve_qwen_code_model_env(
    provider_id: str,
    model_id: str,
) -> dict[str, str]:
    """Resolve the dispatched model from QwenPaw's provider registry."""
    from ...providers.provider_manager import ProviderManager

    manager = ProviderManager.get_instance()
    provider = manager.get_provider(provider_id)
    return build_qwen_code_model_env(provider, model_id)


class QwenCodeStatus(BaseModel):
    """Install status of the Qwen Code CLI on this machine."""

    installed: bool = False
    bundled: bool = False
    version: str = ""
    command_path: str = ""
    node_version: str = ""
    node_ok: bool = False
    manual_install_command: str = MANUAL_INSTALL_COMMAND
    message: str = ""


class QwenCodeInstallResult(BaseModel):
    success: bool = False
    message: str = ""
    manual_install_command: str = MANUAL_INSTALL_COMMAND
    status: QwenCodeStatus | None = None


def _is_windows() -> bool:
    return sys.platform.startswith("win")


def _bundled_runtime_dir() -> Path | None:
    """Desktop-bundled Node runtime root, if the shell provided one.

    The Tauri shell sets QWENPAW_DESKTOP_NODE_RUNTIME to the bundled
    ``node-runtime`` directory (see node_runtime.py). The Windows
    desktop package installs Qwen Code into that same directory, so
    ``qwen.cmd`` sits next to ``node.exe`` and the ACP PATH prepend
    finds it without any user install step.
    """
    root = os.environ.get("QWENPAW_DESKTOP_NODE_RUNTIME", "").strip()
    if not root:
        return None
    path = Path(os.path.expandvars(root)).expanduser()
    if path.is_file():
        # Tolerate being handed the node executable itself.
        path = path.parent
        if path.name == "bin":
            path = path.parent
    return path


def _bundled_tool(name: str) -> Path | None:
    """Path of a tool inside the bundled runtime, or None."""
    root = _bundled_runtime_dir()
    if root is None:
        return None
    if _is_windows():
        candidates = [root / f"{name}.exe", root / f"{name}.cmd"]
    else:
        candidates = [root / "bin" / name]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def wrap_windows_command(argv: list[str]) -> list[str]:
    """Wrap .cmd/.bat shims (npm/qwen on Windows) with ``cmd /c``."""
    if not argv or not _is_windows():
        return argv
    head = argv[0].lower()
    if head.endswith((".cmd", ".bat")) or head in ("npm", "npx", "qwen"):
        return ["cmd", "/c", *argv]
    return argv


def parse_version(text: str) -> str:
    """Extract the first semver-looking token from CLI output."""
    match = re.search(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", text or "")
    return match.group(0) if match else ""


def node_major(version_text: str) -> int:
    match = re.search(r"v?(\d+)\.", version_text or "")
    return int(match.group(1)) if match else 0


def _run_capture(
    argv: list[str],
    timeout: float,
) -> tuple[int, str]:
    try:
        completed = subprocess.run(
            wrap_windows_command(argv),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    output = (completed.stdout or "") + (completed.stderr or "")
    return completed.returncode, output.strip()


def detect_qwen_code_status() -> QwenCodeStatus:
    """Detect `qwen --version` and Node availability. Read-only.

    The desktop-bundled runtime wins over PATH: the Windows package
    ships Qwen Code inside it, so a bundled copy must be reported as
    installed instead of prompting the user to npm-install another.
    """
    status = QwenCodeStatus()
    bundled_node = _bundled_tool("node")
    node_path = str(bundled_node) if bundled_node else shutil.which("node")
    if node_path:
        _, node_out = _run_capture([node_path, "--version"], timeout=10)
        status.node_version = parse_version(node_out) or node_out
        status.node_ok = node_major(node_out) >= MIN_NODE_MAJOR
    bundled_qwen = _bundled_tool("qwen")
    qwen_path = str(bundled_qwen) if bundled_qwen else shutil.which("qwen")
    if not qwen_path:
        status.message = "Qwen Code CLI (qwen) not found on PATH."
        return status
    status.command_path = qwen_path
    status.bundled = bundled_qwen is not None
    code, out = _run_capture([qwen_path, "--version"], timeout=15)
    if code == 0:
        status.installed = True
        status.version = parse_version(out)
        status.message = (
            "Qwen Code is installed (bundled with QwenPaw Desktop)."
            if status.bundled
            else "Qwen Code is installed."
        )
    else:
        status.message = (
            "qwen was found but `qwen --version` failed: "
            + out[-300:]
        )
    return status


def install_qwen_code(timeout: float = 600) -> QwenCodeInstallResult:
    """Install Qwen Code via the official npm package.

    Chosen over the standalone PowerShell script because it does not
    download-and-execute a remote script; npm verifies package
    integrity. Requires Node 22+. Callers must confirm with the user
    before invoking this.
    """
    status = detect_qwen_code_status()
    if status.installed:
        return QwenCodeInstallResult(
            success=True,
            message=(
                f"Qwen Code {status.version} is already installed"
                + (" (bundled with QwenPaw Desktop)." if status.bundled else ".")
            ),
            status=status,
        )
    bundled_npm = _bundled_tool("npm")
    npm_path = str(bundled_npm) if bundled_npm else shutil.which("npm")
    if not npm_path:
        return QwenCodeInstallResult(
            success=False,
            message=(
                "npm not found. Install Node.js 22+ first, then run: "
                + MANUAL_INSTALL_COMMAND
            ),
            status=status,
        )
    if not status.node_ok:
        return QwenCodeInstallResult(
            success=False,
            message=(
                f"Node.js {MIN_NODE_MAJOR}+ is required "
                f"(found: {status.node_version or 'unknown'}). "
                "Upgrade Node.js, then run: " + MANUAL_INSTALL_COMMAND
            ),
            status=status,
        )
    logger.info("Installing Qwen Code via npm (user confirmed)")
    install_argv = [npm_path, "install", "-g"]
    if bundled_npm:
        # Repair into the bundled runtime so qwen stays next to the
        # bundled node.exe and the ACP PATH prepend keeps finding it.
        root = _bundled_runtime_dir()
        if root is not None:
            install_argv += ["--prefix", str(root)]
    install_argv.append(QWEN_CODE_NPM_PACKAGE)
    code, out = _run_capture(install_argv, timeout=timeout)
    tail = out[-500:] if out else ""
    if code != 0:
        return QwenCodeInstallResult(
            success=False,
            message=(
                "npm install failed. Try manually: "
                + MANUAL_INSTALL_COMMAND
                + (f"\n{tail}" if tail else "")
            ),
            status=detect_qwen_code_status(),
        )
    # npm global bin may not be on this process PATH yet on Windows;
    # detection reports whatever is visible now.
    new_status = detect_qwen_code_status()
    return QwenCodeInstallResult(
        success=True,
        message=(
            "Qwen Code installed."
            if new_status.installed
            else "npm install finished; if `qwen` is not found yet, "
            "restart QwenPaw so PATH refreshes."
        ),
        status=new_status,
    )


def dispatched_model_env_for_runner(
    agent: str,
    agent_config: Any,
) -> dict[str, str]:
    """Env to inject for this runner launch, or {} for own-config mode."""
    if agent != QWEN_CODE_RUNNER:
        return {}
    provider_id = (getattr(agent_config, "model_provider_id", "") or "").strip()
    model_id = (getattr(agent_config, "model_id", "") or "").strip()
    if not provider_id or not model_id:
        return {}
    env = resolve_qwen_code_model_env(provider_id, model_id)
    # Log the dispatch target only; the key must never reach the log.
    logger.info(
        "Dispatching QwenPaw model %s/%s to Qwen Code via env",
        provider_id,
        model_id,
    )
    return env


__all__ = [
    "MANUAL_INSTALL_COMMAND",
    "QWEN_CODE_RUNNER",
    "QwenCodeInstallResult",
    "QwenCodeModelError",
    "QwenCodeStatus",
    "build_qwen_code_model_env",
    "detect_qwen_code_status",
    "dispatched_model_env_for_runner",
    "install_qwen_code",
    "node_major",
    "parse_version",
    "resolve_qwen_code_model_env",
    "wrap_windows_command",
]
