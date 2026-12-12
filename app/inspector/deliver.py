"""관문 7: 전달(앱 내 리포트)과 알림 이력 저장.

v1은 외부 채널이 없다. 채널은 '앱 내 리포트' 하나이고, 전달은 알림 이력
한 행을 남기는 일이다. 이 행이 곧 다음 번 중복 억제의 근거가 된다.
"""
from __future__ import annotations

from typing import Any

from .models import ChangeSet, Decision, Delivery
from .policy import alert_fact
from .store import Store


def sink(
    change: ChangeSet, decision: Decision, delivery: Delivery, store: Store
) -> dict[str, Any] | None:
    if decision.action == "silent" or delivery.when == "none":
        return None
    fact_type, fact_value = alert_fact(change, decision)
    alert_id = store.add_alert(
        object_id=change.object_id,
        fact_type=fact_type,
        fact_value=fact_value,
        action=decision.action,
        reason_code=decision.reason_code,
        importance=decision.importance,
        channel=delivery.channel,
        when=delivery.when,
        payload={
            "reason_ko": decision.reason_ko,
            "output": (decision.output.model_dump() if decision.output else None),
            "due_at": delivery.due_at,
            "override": delivery.override,
        },
    )
    return {
        "alert_id": alert_id,
        "fingerprint": store.fingerprint(change.object_id, fact_type, fact_value),
        "fact_type": fact_type,
        "fact_value": str(fact_value),
        "channel": delivery.channel,
        "when": delivery.when,
    }


def report_line(decision: Decision, delivery: Delivery, artifacts: list[dict[str, Any]]) -> str:
    """앱 내 리포트에 실제로 보이는 한 줄(터미널 요약용)."""
    if decision.action == "silent":
        return f"(침묵) {decision.reason_code}: {decision.reason_ko}"
    tag = {"immediate": "지금", "digest": "묶음", "none": "-"}[delivery.when]
    extra = ""
    if delivery.override:
        extra = f" [{delivery.override}]"
    if artifacts:
        extra += " → " + ", ".join(a["path"].split("/")[-1] for a in artifacts)
    return f"[{tag}] {decision.reason_code}: {decision.reason_ko}{extra}"
