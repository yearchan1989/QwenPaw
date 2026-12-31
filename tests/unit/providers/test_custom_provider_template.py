# -*- coding: utf-8 -*-
"""Custom providers created from an official template.

A third-party relay serving the same models over an identical API differs
from the official provider only by endpoint and key, so copying the
template's protocol, thinking declarations and model catalog must bring
the reasoning-effort selector along.
"""
# pylint: disable=redefined-outer-name,unused-argument,protected-access
from __future__ import annotations

import pytest

import qwenpaw.providers.provider_manager as provider_manager_module
from qwenpaw.exceptions import ProviderError
from qwenpaw.providers.openai_provider import OpenAIProvider
from qwenpaw.providers.provider import ModelInfo, ProviderInfo
from qwenpaw.providers.provider_manager import ProviderManager
from qwenpaw.providers.thinking import ThinkingControl


@pytest.fixture
def isolated_secret_dir(monkeypatch, tmp_path):
    secret_dir = tmp_path / ".qwenpaw.secret"
    monkeypatch.setattr(provider_manager_module, "SECRET_DIR", secret_dir)
    return secret_dir


def _effort_model(model_id: str = "gpt-test") -> ModelInfo:
    return ModelInfo(
        id=model_id,
        name=model_id,
        thinking_control=ThinkingControl(
            kind="effort",
            efforts=["low", "medium", "high"],
            supports_off=True,
        ),
    )


async def test_create_custom_provider_from_official_template(
    isolated_secret_dir,
) -> None:
    manager = ProviderManager()
    template = manager.get_provider("openai")
    assert template is not None
    template.api_key = "sk-official-secret"
    template.thinking_param_style = "effort"
    template.reasoning_effort_options = ["none", "low", "high"]
    template.models = [_effort_model()]

    created = await manager.add_custom_provider(
        ProviderInfo(
            id="relay-openai",
            name="Relay OpenAI",
            base_url="https://relay.example/v1",
            api_key="sk-relay",
            chat_model="OpenAIChatModel",
        ),
        template_provider_id="openai",
    )

    assert created.is_custom is True
    assert created.base_url == "https://relay.example/v1"
    assert created.chat_model == template.chat_model
    assert created.thinking_param_style == "effort"
    assert created.reasoning_effort_options == ["none", "low", "high"]
    copied = {model.id: model for model in created.extra_models}
    assert "gpt-test" in copied
    assert copied["gpt-test"].thinking_control is not None
    assert copied["gpt-test"].thinking_control.kind == "effort"
    assert copied["gpt-test"].source == "user"

    provider = manager.get_provider("relay-openai")
    assert provider is not None
    # The template's credential is never copied.
    assert provider.api_key == "sk-relay"
    # The selector surface and the wire parameter both work against the
    # relay endpoint.
    assert provider.supports_agent_thinking("gpt-test") is True
    kwargs = provider.get_agent_thinking_kwargs("gpt-test", "high")
    assert kwargs["reasoning_effort"] == "high"

    # Thinking declarations and copied models survive a restart.
    reloaded = ProviderManager().get_provider("relay-openai")
    assert reloaded is not None
    assert reloaded.thinking_param_style == "effort"
    assert reloaded.supports_agent_thinking("gpt-test") is True
    assert reloaded.api_key == "sk-relay"


async def test_template_user_models_win_and_invalid_template_rejected(
    isolated_secret_dir,
) -> None:
    manager = ProviderManager()
    template = manager.get_provider("openai")
    assert template is not None
    template.models = [_effort_model()]

    created = await manager.add_custom_provider(
        ProviderInfo(
            id="relay-override",
            name="Relay Override",
            base_url="https://relay.example/v1",
            api_key="sk-relay",
            extra_models=[ModelInfo(id="gpt-test", name="My GPT")],
        ),
        template_provider_id="openai",
    )
    copied = {model.id: model for model in created.extra_models}
    assert copied["gpt-test"].name == "My GPT"

    with pytest.raises(ProviderError):
        await manager.add_custom_provider(
            ProviderInfo(id="relay-bad", name="Bad"),
            template_provider_id="no-such-provider",
        )
    # A custom provider is not an official template.
    with pytest.raises(ProviderError):
        await manager.add_custom_provider(
            ProviderInfo(id="relay-bad-2", name="Bad 2"),
            template_provider_id="relay-override",
        )
    # Protocols custom providers cannot run are rejected as templates.
    with pytest.raises(ProviderError):
        await manager.add_custom_provider(
            ProviderInfo(id="relay-bad-3", name="Bad 3"),
            template_provider_id="gemini",
        )


def test_provider_level_thinking_style_fallback() -> None:
    """Existing custom providers gain the selector via the style setting."""
    provider = OpenAIProvider(
        id="relay-existing",
        name="Relay Existing",
        base_url="https://relay.example/v1",
        api_key="sk-relay",
        is_custom=True,
        extra_models=[ModelInfo(id="gpt-test", name="gpt-test")],
    )
    assert provider.supports_agent_thinking("gpt-test") is False

    provider.update_config({"thinking_param_style": "effort"})
    assert provider.thinking_param_style == "effort"
    assert provider.supports_agent_thinking("gpt-test") is True
    kwargs = provider.get_agent_thinking_kwargs("gpt-test", "medium")
    assert kwargs["reasoning_effort"] == "medium"

    provider.update_config({"thinking_param_style": "none"})
    assert provider.thinking_param_style is None
    assert provider.supports_agent_thinking("gpt-test") is False

    # Built-in declarations stay immutable through update_config.
    builtin = OpenAIProvider(
        id="openai",
        name="OpenAI",
        base_url="https://api.openai.com/v1",
        is_custom=False,
    )
    builtin.update_config({"thinking_param_style": "effort"})
    assert builtin.thinking_param_style is None
