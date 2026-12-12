"""모델 어댑터 — (1) 오프라인 fixture 모델, (2) 실모델 팩토리.

오프라인 모델은 '녹음된 판단'을 재생하는 채팅 모델이다. 진짜 모델과 같은
인터페이스(BaseChatModel)를 쓰므로, 에이전트 루프·도구 실행·검증은 실모델과
완전히 같은 코드로 돈다. 바뀌는 것은 모델뿐이다.
"""
from __future__ import annotations

import json
import os
from typing import Any, Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class LiveModelUnavailable(RuntimeError):
    pass


class ScriptedChatModel(BaseChatModel):
    """fixture 스크립트를 순서대로 재생하는 채팅 모델(키 불필요)."""

    script: list[dict[str, Any]] = Field(default_factory=list)
    label: str = "offline:fixture-judge"
    turns: list[dict[str, Any]] = Field(default_factory=list)
    bound_tools: list[str] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "inspector-fixture"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedChatModel":  # noqa: ARG002
        names = []
        for t in tools or []:
            name = getattr(t, "name", None) or (t.get("name") if isinstance(t, dict) else None)
            if name:
                names.append(str(name))
        self.bound_tools = names
        return self

    def _generate(
        self,
        messages: Sequence[BaseMessage],
        stop: Sequence[str] | None = None,  # noqa: ARG002
        run_manager: Any = None,  # noqa: ARG002
        **kwargs: Any,  # noqa: ARG002
    ) -> ChatResult:
        step = self.script.pop(0) if self.script else {"type": "final", "decision": {"action": "silent", "reason_code": "FIXTURE_EXHAUSTED", "reason_ko": "fixture 소진", "importance": "none"}}
        self.turns.append(
            {
                "index": len(self.turns) + 1,
                "step": step.get("type"),
                "messages_in": len(messages),
                "last_message": type(messages[-1]).__name__ if messages else None,
            }
        )
        if step.get("type") == "tool_calls":
            calls = []
            for i, call in enumerate(step.get("calls", []), start=1):
                calls.append(
                    {
                        "name": call["name"],
                        "args": call.get("args", {}),
                        "id": call.get("id") or f"call_{len(self.turns)}_{i}",
                        "type": "tool_call",
                    }
                )
            msg = AIMessage(content="", tool_calls=calls)
        else:
            content = step.get("content")
            if content is None:
                content = json.dumps(step.get("decision", {}), ensure_ascii=False)
            msg = AIMessage(content=content)
        return ChatResult(generations=[ChatGeneration(message=msg)])


def model_label_for(model_key: str, policy: dict[str, Any]) -> str:
    cl = (policy or {}).get("cost_limits", {}) or {}
    return cl.get("cheap_model" if model_key == "cheap" else "strong_model", model_key)


def make_live_model(model_key: str, policy: dict[str, Any]) -> BaseChatModel:
    """실모델(선택). 키가 없으면 무엇이 필요한지 분명히 알려주고 멈춘다."""
    spec = model_label_for(model_key, policy)
    provider = spec.split(":", 1)[0]
    need = {
        "google_genai": ["GOOGLE_API_KEY", "GEMINI_API_KEY"],
        "anthropic": ["ANTHROPIC_API_KEY"],
        "openai": ["OPENAI_API_KEY"],
    }.get(provider, [])
    if need and not any(os.getenv(k) for k in need):
        raise LiveModelUnavailable(
            f"{spec} 모드에는 {' 또는 '.join(need)} 환경변수가 필요합니다. "
            "키 없이 관문·도구·검증을 검증하려면 --offline(기본)으로 실행하세요."
        )
    try:
        from langchain.chat_models import init_chat_model
    except Exception as exc:  # noqa: BLE001
        raise LiveModelUnavailable(f"init_chat_model을 쓸 수 없습니다: {exc}") from exc
    # 모델 호출 파라미터(예: thinking_budget)는 policy.yaml의 cost_limits.model_params에 둔다.
    # 모델 키별로 나눠 쓸 수 있다: {cheap: {...}, strong: {...}} 또는 평면 {...}.
    raw = ((policy or {}).get("cost_limits") or {}).get("model_params") or {}
    if isinstance(raw.get(model_key), dict):
        params = raw.get(model_key) or {}
    else:
        params = {k: v for k, v in raw.items() if k not in {"cheap", "strong"}}
    return init_chat_model(spec, **params)
