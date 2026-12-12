"""판단 에이전트 조립 — deepagents.create_deep_agent를 그래프의 한 노드로.

실모델과 fixture 모델의 차이는 `model` 하나뿐이다. 도구·프롬프트·루프는 같다.
"""
from __future__ import annotations

from typing import Any

from deepagents import create_deep_agent
from deepagents.middleware.filesystem import FilesystemPermission

from ..config import Runtime
from ..sources import Sources
from ..store import Store
from .models import ScriptedChatModel, make_live_model
from .prompts import JUDGE_SYSTEM_PROMPT
from .tools import build_tools


def build_judge_agent(
    rt: Runtime,
    store: Store,
    sources: Sources,
    model_key: str,
    script: list[dict[str, Any]] | None,
):
    policy = rt.load_policy()
    if rt.offline:
        model = ScriptedChatModel(script=list(script or []), label=f"offline:reference-judge/{model_key}")
    else:
        model = make_live_model(model_key, policy)
    agent = create_deep_agent(
        model=model,
        tools=build_tools(rt, store, sources),
        system_prompt=JUDGE_SYSTEM_PROMPT,
        name="inspector-judge",
        # Deep Agents의 내장 파일시스템 도구(ls/read_file/glob/grep)를 닫는다.
        # 판단 에이전트가 쓸 수 있는 것은 build_tools의 7개뿐이다(실모델 실행에서
        # ls·read_file로 로컬 파일시스템을 뒤지는 것을 막는다). 원문 읽기는 read_source가 한다.
        permissions=[FilesystemPermission(operations=["read", "write"], paths=["/**"], mode="deny")],
    )
    return agent, model
