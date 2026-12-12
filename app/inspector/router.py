"""모델 라우터 — 사건의 모양으로 저가/고가 모델을 고른다(설계서 §4).

부르기 전에 고르므로, 부른 뒤에 비용을 알게 되는 일이 없다.
"""
from __future__ import annotations

from typing import Any

from .config import Runtime
from .models import ChangeSet


def choose_model(change: ChangeSet, ctx: dict[str, Any], rt: Runtime) -> tuple[str, dict[str, Any]]:
    policy = rt.load_policy() or {}
    escalate = ((policy.get("cost_limits") or {}).get("escalate_if")) or []
    f = change.facts or {}
    mail = f.get("mail") or {}
    body = (mail.get("body") or "") + " " + (mail.get("subject") or "")
    signals = {
        "has_attachment": bool(f.get("has_attachment") or mail.get("has_attachment")),
        "has_link": "http://" in body or "https://" in body,
        "asks_for_review": "검토" in body or "확인 부탁" in body,
        "money_amount_present": bool(f.get("amount_krw")),
        "document_review": change.object_id.startswith("WPS-") or change.object_id.startswith("NOTICE-"),
        "ambiguous_decision": False,
    }
    hit = [k for k, v in signals.items() if v and (k in escalate or k == "document_review")]
    return ("strong" if hit else "cheap"), {**signals, "matched": hit}
