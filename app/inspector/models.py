"""「인스펙터」 데이터 모델 — 이벤트·변경·판단·기록의 단일 스키마.

설계서 §5.3 `decision.v1` 규약을 pydantic 모델로 고정했다. LLM이 내는 JSON도
이 스키마로 검증하며, 스키마를 벗어나면 관문 6이 `hold`로 낮춘다(꾸미지 않기).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field, field_validator

Action = Literal["act", "silent", "hold", "digest", "ask_approval"]
Importance = Literal["immediate", "digest", "none"]
ChangeKind = Literal["added", "modified", "threshold_crossed", "empty", "unknown"]
RecheckResult = Literal["ok", "silent", "missing"]


class Evidence(BaseModel):
    """원문 인용 한 건. quote는 원문 그대로(부분일치 검사 대상)여야 한다."""

    source: str
    locator: str = ""
    quote: str


class OutputSpec(BaseModel):
    type: str
    path: str


class Decision(BaseModel):
    """decision.v1 — 판단 노드의 출력이자, 배치·전달의 입력."""

    action: Action
    reason_code: str
    reason_ko: str
    importance: Importance = "none"
    evidence: list[Evidence] = Field(default_factory=list)
    output: OutputSpec | None = None
    not_claimed: list[str] = Field(default_factory=list)
    side_observations: list[str] = Field(default_factory=list)
    # 시나리오·검증에서 쓰는 부가 필드(설계서 예시에도 등장)
    next_step_for_user: str | None = None
    approval_tool: str | None = None

    model_config = {"extra": "allow"}

    @field_validator("reason_code")
    @classmethod
    def _upper_snake(cls, v: str) -> str:
        if not v or not v.replace("_", "").isalnum():
            raise ValueError("reason_code must be UPPER_SNAKE")
        return v


class ChangeSet(BaseModel):
    """관문 1의 정규화 결과 — 바뀐 것만 담는다."""

    event_key: str
    kind: ChangeKind
    source: str
    object_id: str
    origin: str = ""                      # added | changed | rescan | scan | mail | schedule
    material: bool = False
    fields: dict[str, dict[str, Any]] = Field(default_factory=dict)  # field -> {before, after}
    facts: dict[str, Any] = Field(default_factory=dict)              # 정규화된 사실 묶음
    note: str = ""

    @property
    def field_names(self) -> list[str]:
        return list(self.fields)


class Recheck(BaseModel):
    """관문 2 — 판단 직전 원문 재확인 결과."""

    result: RecheckResult
    reason_code: str | None = None
    detail: str = ""
    conflict: bool = False
    reads: list[str] = Field(default_factory=list)


class GateLog(BaseModel):
    gate: str
    result: str
    reason_code: str | None = None
    detail: str = ""
    llm_calls: int = 0
    model: str | None = None
    elapsed_ms: int = 0

    # 노드 id → 로그용 짧은 이름 (시나리오 기대 로그와 같은 표기)
    SHORT: ClassVar[dict[str, str]] = {
        "g1_collect": "collect",
        "g2_recheck": "recheck",
        "g3_prefilter": "prefilter",
        "g4_context": "context",
        "g5_judge": "judge",
        "g6_verify": "verify",
        "g7_deliver": "deliver",
        "g_approval": "approval",
    }

    def line(self) -> str:
        """표준 로그 한 줄 — 대회 제출물의 '침묵 로그'와 같은 형식."""
        parts = [f"gate={self.SHORT.get(self.gate, self.gate)}", f"result={self.result}"]
        if self.reason_code:
            parts.append(f"reason={self.reason_code}")
        if self.model:
            parts.append(f"model={self.model}")
        parts.append(f"llm_calls={self.llm_calls}")
        return " ".join(parts)


class Delivery(BaseModel):
    when: Literal["immediate", "digest", "none"]
    channel: str = "in_app_report"
    due_at: str | None = None
    quiet_hours: bool = False
    override: str | None = None
    note: str = ""


class ApprovalRecord(BaseModel):
    approval_id: str
    object_id: str
    action: str                       # approve | reject | defer
    reason_ko: str = ""
    draft_path: str | None = None
    fingerprint: str | None = None
    decided_at: datetime
    actor: str = "user"


class TimedFact(BaseModel):
    """알림 이력(중복 판정)의 한 행."""

    alert_id: str
    object_id: str
    fact_type: str
    fact_value: str
    fingerprint: str
    created_at: datetime
    action: str
    reason_code: str
    importance: str
    channel: str
