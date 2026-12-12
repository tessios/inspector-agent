"""시나리오 로더 — scenarios/*.json을 '실행할 이벤트 목록'으로 바꾼다.

시나리오 파일은 사람이 읽는 사양서다(기대 결과·심사 포인트·재생 명령). 여기서는
그중 입력과 사람 응답만 꺼내 실행 가능한 형태로 정규화한다.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from . import readers
from .config import Runtime
from .util import slug


def load_scenario(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def normalize_input(spec: dict[str, Any], rt: Runtime) -> dict[str, Any]:
    """`row` 축약 표기를 실제 이벤트로 채운다."""
    inp = copy.deepcopy(spec.get("input", spec))
    t = inp.get("type")
    row_id = inp.get("row")
    if row_id and "event" not in inp:
        found = readers.find_csv_row(rt.samples / "ncr_log.csv", "ncr_id", row_id)
        if not found:
            raise ValueError(f"CSV에 {row_id} 없음")
        _line, row = found
        if t == "csv_row_added":
            inp["event"] = row
        elif t == "csv_row_changed":
            inp["event"] = {
                "ncr_id": row_id,
                "changed_fields": inp.get("changed_fields", {}),
            }
        elif t == "scheduled_rescan":
            inp["event"] = {"ncr_id": row_id, "observed_at": rt.clock.isoformat()}
    return inp


def events_from_scenario(sc: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(이벤트 목록, 사람 응답 목록). S4처럼 단계 사이에 사람 응답이 있는 경우."""
    events: list[dict[str, Any]] = []
    answers: list[dict[str, Any]] = []
    if "input" in sc:
        events.append({"event_id": sc["scenario_id"], "input": sc["input"]})
    for case in sc.get("cases", []) or []:
        events.append({"event_id": case["case_id"], "input": case["input"], "note": case.get("note")})
    for step in sc.get("steps", []) or []:
        if "human_action" in step:
            answers.append(step["human_action"])
        if "input" in step:
            events.append(
                {
                    "event_id": f"{sc['scenario_id']}-step{step['step']}",
                    "input": step["input"],
                    "clock": step.get("clock"),
                }
            )
    return events, answers


def apply_profile_patch(profile: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    p = copy.deepcopy(profile)
    for key, value in (patch or {}).items():
        if "." in key:
            head, tail = key.split(".", 1)
            p.setdefault(head, {})[tail] = value
        else:
            p[key] = value
    return p


def personalization_events(rt: Runtime) -> list[dict[str, Any]]:
    """S5 고정 사건 묶음 — 프로필만 바꿔 네 번 돌린다."""

    def row(ncr_id: str) -> dict[str, Any]:
        found = readers.find_csv_row(rt.samples / "ncr_log.csv", "ncr_id", ncr_id)
        if not found:
            raise ValueError(ncr_id)
        return found[1]

    return [
        {
            "event_id": "quote_rev2",
            "input": {
                "type": "mail_received",
                "source": "samples/inbox/2026-12-09_quote_rev2.eml",
                "event": {"amount_krw": 9300000},
            },
        },
        {
            "event_id": "NCR-2026-037",
            "input": {"type": "csv_row_added", "source": "samples/ncr_log.csv", "event": row("NCR-2026-037")},
        },
        {
            "event_id": "NCR-2026-041",
            "input": {"type": "csv_row_added", "source": "samples/ncr_log.csv", "event": row("NCR-2026-041")},
        },
        {
            "event_id": "API-570 renewal",
            "input": {
                "type": "cert_expiry_scan",
                "source": "samples/credentials.json",
                "event": {"cert_code": "API 570", "days_until_expiry": 42},
            },
        },
    ]


def thread_id_for(scenario_id: str, event_id: str) -> str:
    return f"{slug(scenario_id)}::{slug(event_id)}"
