"""모델 어댑터 테스트 — fixture 모델이 실제 에이전트 루프에서 도구를 부르는가.

키 없이도 'Deep Agents 판단 노드'가 진짜로 돌아간다는 것을 이 테스트가 증명한다:
에이전트가 도구를 호출하고, ToolMessage가 돌아오고, 그 다음 턴에서 판단이 나온다.
"""
from __future__ import annotations

import json

import pytest

from inspector.judge.agents import build_judge_agent
from inspector.judge.models import LiveModelUnavailable, ScriptedChatModel, make_live_model
from inspector.judge.reference import script_for
from inspector.judge.tools import build_tools


def test_fixture_모델이_도구호출_후_판단을_낸다(run):
    tools = build_tools(run.rt, run.store, run.sources)
    model = ScriptedChatModel(
        script=[
            {"type": "tool_calls", "calls": [{"name": "read_source", "args": {"source_ref": "samples/ncr_log.csv#NCR-2026-037"}}]},
            {"type": "final", "decision": {"action": "act", "reason_code": "X", "reason_ko": "테스트", "importance": "none"}},
        ]
    )
    from deepagents import create_deep_agent

    agent = create_deep_agent(model=model, tools=tools, system_prompt="테스트 판단자", name="t")
    out = agent.invoke({"messages": [{"role": "user", "content": "판단하라"}]})
    kinds = [m.__class__.__name__ for m in out["messages"]]
    assert "ToolMessage" in kinds
    tool_msg = next(m for m in out["messages"] if m.__class__.__name__ == "ToolMessage")
    assert "NCR-2026-037" in tool_msg.content
    assert model.turns and len(model.turns) == 2
    assert "read_source" in model.bound_tools


def test_7개_도구만_노출되고_발송도구가_없다(run):
    tools = build_tools(run.rt, run.store, run.sources)
    names = {t.name for t in tools}
    assert names == {
        "read_source", "previous_snapshot", "get_user_profile",
        "alert_history", "lookup_rulebook", "write_draft", "request_approval",
    }
    assert not any(n in names for n in ("send_email", "submit", "delete", "post"))


def test_판단_에이전트가_실제_도구를_실행한다(run):
    script = script_for(
        {
            "change": {
                "object_id": "NCR-2026-037",
                "event_key": "added:NCR-2026-037",
                "kind": "added",
                "origin": "added",
                "material": True,
                "fields": {},
                "facts": {
                    "ncr_id": "NCR-2026-037", "severity": "A", "due_date": "2026-12-11",
                    "days_until_due": 2, "spec_ref": "ASME VIII Div.1 UW-51",
                    "equipment_tag": "V-1201", "status": "OPEN",
                },
                "source": "samples/ncr_log.csv",
            },
            "ctx": {},
            "profile": run.rt.load_profile(),
            "clock": run.rt.clock.isoformat(),
            "recheck": {},
        }
    )
    agent, model = build_judge_agent(run.rt, run.store, run.sources, "cheap", script)
    out = agent.invoke({"messages": [{"role": "user", "content": "판단하라"}]})
    assert model.turns and model.turns[0]["step"] == "tool_calls"
    final = [m for m in out["messages"] if m.__class__.__name__ == "AIMessage"][-1]
    decision = json.loads(final.content)
    assert decision["action"] == "act"
    assert decision["reason_code"] == "NEW_NCR_DUE_SOON"


def test_실모델_키가_없으면_이유를_알려준다():
    with pytest.raises(LiveModelUnavailable) as exc:
        make_live_model("strong", {"cost_limits": {"strong_model": "anthropic:claude-sonnet-4-6"}})
    assert "ANTHROPIC_API_KEY" in str(exc.value)


def test_fixture_키가_프로필에_따라_달라진다():
    from inspector.judge.fixtures import key_for

    base = {"change": {"event_key": "mail:Q-1:9300000", "object_id": "Q-1", "facts": {}}}
    p1 = {"projects": ["PJT-A"], "approval": {"limit_krw": 5000000}, "certifications_held": ["API 570"]}
    p2 = {"projects": ["PJT-A"], "approval": {"limit_krw": 15000000}, "certifications_held": ["API 570"]}
    assert key_for({**base, "profile": p1}, "cheap") != key_for({**base, "profile": p2}, "cheap")


def test_에이전트_내부_interrupt_on_왕복도_가능하다(run):
    """설계서 §5.1의 interrupt_on 방식이 이 버전에서 실제로 동작함을 확인한다.

    제품 흐름은 '검증(g6)·초안(g7) 뒤 승인' 순서를 지키려고 외곽 그래프의
    g_approval 노드에서 interrupt를 건다. 두 방식 모두 같은 체크포인터 스레드로
    재개된다는 사실을 여기서 증명해 둔다.
    """
    from deepagents import create_deep_agent
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.types import Command
    from langchain_core.tools import tool

    @tool
    def request_approval(draft_path: str, summary: str) -> str:
        """결재요청서 초안을 사람에게 올린다."""
        return "queued"

    model = ScriptedChatModel(
        script=[
            {"type": "tool_calls", "calls": [{"name": "request_approval",
                                              "args": {"draft_path": "out/x.md", "summary": "9.3M"}}]},
            {"type": "final", "decision": {"action": "ask_approval", "reason_code": "X",
                                           "reason_ko": "t", "importance": "immediate"}},
        ]
    )
    agent = create_deep_agent(
        model=model, tools=[request_approval], system_prompt="t",
        interrupt_on={"request_approval": {"allowed_decisions": ["approve", "reject"]}},
        checkpointer=MemorySaver(),
    )
    cfg = {"configurable": {"thread_id": "agent-approval"}}
    out = agent.invoke({"messages": [{"role": "user", "content": "go"}]}, cfg)
    assert "__interrupt__" in out
    payload = out["__interrupt__"][0].value
    assert payload["action_requests"][0]["name"] == "request_approval"
    out2 = agent.invoke(Command(resume={"decisions": [{"type": "reject", "message": "예산 없음"}]}), cfg)
    assert out2["messages"][-1].__class__.__name__ == "AIMessage"


def test_실모델_팩토리가_policy의_모델명을_그대로_쓴다(monkeypatch):
    """라이브 경로의 배선만 검증한다(키 없이): policy.yaml의 모델명이 그대로 전달되는가."""
    import langchain.chat_models as cm

    from inspector.judge import models as M

    seen: dict = {}

    def fake_init(spec, **kwargs):
        seen["spec"] = spec
        seen["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(cm, "init_chat_model", fake_init)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy-for-wiring-test")
    M.make_live_model("strong", {"cost_limits": {"strong_model": "anthropic:claude-sonnet-4-6"}})
    assert seen["spec"] == "anthropic:claude-sonnet-4-6"

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-for-wiring-test")
    M.make_live_model("cheap", {"cost_limits": {"cheap_model": "google_genai:gemini-flash-latest"}})
    assert seen["spec"] == "google_genai:gemini-flash-latest"
