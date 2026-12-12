"""fixture 저장·재생 — 모델 응답을 파일로 고정한다.

fixture 키는 (이벤트, 실행 날짜, 프로필 핵심값, 모델 등급)의 해시다. 프로필
한도를 바꾸면 키가 달라져 **다른 fixture**가 재생된다 — 개인화가 프롬프트 문구가
아니라 입력 데이터라는 사실이 파일 이름에서도 보인다.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from ..util import KST, sha1_short
from . import reference


def profile_core(profile: dict[str, Any]) -> dict[str, Any]:
    return {
        "projects": profile.get("projects"),
        "limit": (profile.get("approval") or {}).get("limit_krw"),
        "certs": profile.get("certifications_held"),
        "due_within": (profile.get("alert_policy") or {}).get("immediate_if_due_within_days"),
        "important_change": (profile.get("alert_policy") or {}).get("important_change_within_days"),
    }


def facts_digest(change: dict[str, Any]) -> str:
    """정규화된 사실의 지문 — 원문 파싱이 바뀌면 fixture도 다시 만들어지게 한다."""
    facts = change.get("facts") or {}
    return sha1_short(json.dumps(facts, ensure_ascii=False, sort_keys=True, default=str), n=8)


def key_for(task: dict[str, Any], model_key: str) -> str:
    change = task["change"]
    clock = task.get("clock") or ""
    return sha1_short(
        reference.VERSION,
        change.get("event_key"),
        change.get("object_id"),
        clock[:10],
        facts_digest(change),
        json.dumps(profile_core(task.get("profile") or {}), ensure_ascii=False, sort_keys=True),
        model_key,
    )


def path_for(fixtures_dir: Path, key: str) -> Path:
    return Path(fixtures_dir) / f"{key}.json"


def load_or_build(
    task: dict[str, Any],
    model_key: str,
    fixtures_dir: Path,
    *,
    allow_build: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    key = key_for(task, model_key)
    path = path_for(fixtures_dir, key)
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        data["source"] = "fixture"
        return data["script"], data
    if not allow_build:
        raise FileNotFoundError(f"fixture가 없습니다: {path}")
    steps = reference.script_for(task)
    data = {
        "key": key,
        "model_label": f"offline:reference-judge/{model_key}",
        "event_key": task["change"].get("event_key"),
        "object_id": task["change"].get("object_id"),
        "clock": task.get("clock"),
        "profile_core": profile_core(task.get("profile") or {}),
        "frozen_at": datetime.now(KST).isoformat(timespec="seconds"),
        "script": steps,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    data["source"] = "built-now"
    return steps, data
