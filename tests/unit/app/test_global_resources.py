# -*- coding: utf-8 -*-
"""Global connectors/standards: share scope, override, opt-out, merge."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from qwenpaw.app import global_resources as gr
from qwenpaw.agents.acp.dispatch import dispatch_standards_prompt


def _card(name="connector-figma", share=None, managed=False):
    config = {}
    if share is not None:
        config[gr.SHARE_KEY] = share
    if managed:
        config[gr.MANAGED_KEY] = {"source": name, "fingerprint": "x"}
    return SimpleNamespace(name=name, config=config, enabled=True)


def test_share_allows_all_and_agents() -> None:
    assert gr.share_allows({"mode": "all", "agents": []}, "anyone")
    share = {"mode": "agents", "agents": ["proj-a", "proj-b"]}
    assert gr.share_allows(share, "proj-a")
    assert not gr.share_allows(share, "proj-c")
    # New agents are not auto-added to an explicit list.
    assert not gr.share_allows(share, "brand-new")


def test_classify_priority_override_optout_share() -> None:
    card = _card(share={"mode": "agents", "agents": ["proj-a"]})
    # Not in share list -> not inherited.
    assert (
        gr.classify_global_card(
            card,
            agent_id="proj-c",
            agent_cards_by_name={},
            opt_outs=[],
        )
        == "not_shared"
    )
    # In list -> inherited.
    assert (
        gr.classify_global_card(
            card,
            agent_id="proj-a",
            agent_cards_by_name={},
            opt_outs=[],
        )
        == "inherited"
    )
    # Opt-out beats share.
    assert (
        gr.classify_global_card(
            card,
            agent_id="proj-a",
            agent_cards_by_name={},
            opt_outs=["connector-figma"],
        )
        == "opted_out"
    )
    # Agent-owned same-name card overrides everything.
    assert (
        gr.classify_global_card(
            card,
            agent_id="proj-c",
            agent_cards_by_name={"connector-figma": _card()},
            opt_outs=["connector-figma"],
        )
        == "overridden"
    )
    # Managed copy does not count as override.
    assert (
        gr.classify_global_card(
            card,
            agent_id="proj-a",
            agent_cards_by_name={"connector-figma": _card(managed=True)},
            opt_outs=[],
        )
        == "inherited"
    )


def test_desired_managed_cards() -> None:
    cards = [
        _card("connector-a", share={"mode": "all", "agents": []}),
        _card("connector-b", share={"mode": "agents", "agents": ["x"]}),
        _card("connector-c", share={"mode": "all", "agents": []}),
    ]
    desired = gr.desired_managed_cards(
        cards,
        agent_id="proj-a",
        agent_cards_by_name={"connector-c": _card("connector-c")},
        opt_outs=[],
    )
    assert sorted(desired) == ["connector-a"]


def test_opt_out_round_trip(tmp_path) -> None:
    assert gr.read_opt_outs(tmp_path) == []
    gr.write_opt_outs(tmp_path, ["connector-b", "connector-a"])
    assert gr.read_opt_outs(tmp_path) == ["connector-a", "connector-b"]


@pytest.fixture()
def global_home(tmp_path, monkeypatch):
    monkeypatch.setattr(gr, "WORKING_DIR", tmp_path)
    return tmp_path


def test_global_standards_share(global_home) -> None:
    gr.write_global_standards(
        "全域規則",
        {"mode": "agents", "agents": ["proj-a"]},
    )
    assert gr.global_standards_for_agent("proj-a") == "全域規則"
    assert gr.global_standards_for_agent("proj-b") == ""
    assert gr.global_standards_for_agent(None) == ""


def test_standards_merge_order_and_empty_global(
    global_home,
    tmp_path,
    monkeypatch,
) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    (project / "AGENTS.md").write_text("項目規則", encoding="utf-8")

    # Empty global: previous behaviour (project only).
    prompt = dispatch_standards_prompt(project, "做嘢", agent_id="proj-a")
    assert "項目規則" in prompt
    assert "全域寫 code 規範開始" not in prompt

    gr.write_global_standards("全域規則", {"mode": "all", "agents": []})
    prompt = dispatch_standards_prompt(project, "做嘢", agent_id="proj-a")
    assert prompt.index("全域規則") < prompt.index("項目規則")
    assert "以項目規範為準" in prompt

    # Agent outside share list: project only.
    gr.write_global_standards(
        "全域規則",
        {"mode": "agents", "agents": ["other"]},
    )
    prompt = dispatch_standards_prompt(project, "做嘢", agent_id="proj-a")
    assert "全域規則" not in prompt
    assert "項目規則" in prompt


def test_global_standards_truncation(global_home, tmp_path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    gr.write_global_standards(
        "全" * 20000,
        {"mode": "all", "agents": []},
    )
    prompt = dispatch_standards_prompt(project, "做嘢", agent_id="proj-a")
    assert "已截斷至 16KB" in prompt
