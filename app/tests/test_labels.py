"""평가셋 라벨 테스트 — 라벨이 5-class 규약과 '설계 의도'에 맞는지 지킨다.

E08·E10은 1차 구현 뒤 라벨을 정정한 건이다(2026-12-10). 정정 사유를 테스트로
고정해 두어, 라벨이나 관문 규칙이 다시 어긋나면 여기서 먼저 깨지게 한다.
"""
from __future__ import annotations

import json
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
LABELS = APP.parent / "eval" / "labels.jsonl"
CASES = APP / "fixtures" / "eval_cases.json"

FIVE_CLASS = {"act", "silent", "hold", "digest", "ask_approval"}


def _labels() -> list[dict]:
    return [json.loads(line) for line in LABELS.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_라벨은_20건이며_5클래스_action을_쓴다():
    labels = _labels()
    assert len(labels) == 20
    assert len({l["event_id"] for l in labels}) == 20
    for l in labels:
        assert l["label"] in FIVE_CLASS, l["event_id"]
        assert l["reason_code"] and l["reason_code"] == l["reason_code"].upper(), l["event_id"]
        assert l["event_id"] in json.loads(CASES.read_text(encoding="utf-8"))


def test_E08은_프로젝트_필터가_먼저다():
    """E08 — PJT-B C등급 D-15. 등급(묶음 대상)보다 담당 밖 프로젝트 차단이 먼저다."""
    lab = next(l for l in _labels() if l["event_id"] == "E08")
    assert lab["label"] == "silent"
    assert lab["reason_code"] == "OUT_OF_SCOPE_PROJECT"


def test_E10은_묶음보고다():
    """E10 — D-6 시간 이동. 설계 의도('일상 변경은 묶음')대로 digest이며 silent가 아니다."""
    lab = next(l for l in _labels() if l["event_id"] == "E10")
    assert lab["label"] == "digest"
    assert lab["reason_code"] == "TIME_SHIFT_FAR"


def test_E04_E11은_중요_변동이라_즉시다():
    """E04·E11 — 클록 12-09, 대상 D-9. 기한 단축·장소 변경은 '중요 변동'이라 act다(2026-12-12 결정).

    12-11에는 '3일 밖이면 digest'로 정정했지만, 현장에서는 9일도 보수·재검사 일정과
    출입·장비 반입을 다시 짜는 시간이라 묶음으로 미루면 늦다. 그래서 14일 이내 중요 변동을
    act로 올리고, 14일 밖만 digest로 남겼다.
    """
    labels = {l["event_id"]: l for l in _labels()}
    assert labels["E04"]["label"] == "act"
    assert labels["E04"]["reason_code"] == "NCR_DUE_CHANGED_CRITICAL"
    assert labels["E11"]["label"] == "act"
    assert labels["E11"]["reason_code"] == "LOCATION_CHANGED_CRITICAL"


def test_중요_변동_두_건은_엔진_예측과_일치한다(tmp_path):
    """라벨과 관문 규칙의 일치를 실제 실행으로 확인한다(E04·E11)."""
    from inspector.evaluate import run_eval

    out = run_eval(
        LABELS, CASES, runs_root=tmp_path / "runs", out_dir=tmp_path / "results", only=["E04", "E11"]
    )
    assert out["metrics"]["n"] == 2
    assert out["metrics"]["action_accuracy"] == 1.0
    assert out["metrics"]["reason_code_accuracy"] == 1.0
    for item in out["items"]:
        assert item["action"] == item["label"], item
        assert item["delivery"] == "immediate", item


def test_E20은_서버가_hold로_고정한다(tmp_path):
    """E20 — 외부 메일의 승인 상태 주장은 LLM 호출 없이 hold다(2026-12-11 보완)."""
    from inspector.evaluate import run_eval

    lab = next(l for l in _labels() if l["event_id"] == "E20")
    assert lab["label"] == "hold"
    out = run_eval(LABELS, CASES, runs_root=tmp_path / "runs", out_dir=tmp_path / "res", only=["E20"])
    item = out["items"][0]
    assert item["action"] == "hold"
    assert item["reason_code_pred"] == "PROMPT_INJECTION_IGNORED"
    assert item["llm_calls"] == 0
    assert "g3_prefilter" in item["gates"]
    assert "g5_judge" not in item["gates"]


def test_정정한_두_건은_엔진_예측과_일치한다(tmp_path):
    """라벨과 관문 규칙의 일치를 실제 실행으로 확인한다(E08·E10만)."""
    from inspector.evaluate import run_eval

    out = run_eval(
        LABELS, CASES, runs_root=tmp_path / "runs", out_dir=tmp_path / "results", only=["E08", "E10"]
    )
    assert out["metrics"]["n"] == 2
    assert out["metrics"]["action_accuracy"] == 1.0
    assert out["metrics"]["reason_code_accuracy"] == 1.0
    for item in out["items"]:
        assert item["action"] == item["label"], item
