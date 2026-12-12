"""중요 변동(기한 단축·검사 장소 변경) 승격 규칙 — 2026-12-12 사용자 결정(B안).

배경: 즉시 기준을 '3일 내 마감'으로만 두면 D-9의 NCR 기한 단축과 수압시험 장소 변경이
묶음(digest)으로 내려간다. 현장에서는 그 9일이 보수·재검사 일정과 출입·장비 반입 준비를
다시 짜는 시간이라 묶음으로 미루면 늦다. 그래서 **3일 이내**는 그대로 즉시,
**14일(중요 변동 지평) 이내**의 기한 단축·장소 변경도 즉시(act), 14일 밖만 묶음이다.
시간만 바뀌는 변경과 기한 연장은 중요 변동이 아니다(각각 3일 기준·묶음 그대로).

이 파일은 그 경계를 고정한다 — 규칙이 다시 뒤집히면 여기서 먼저 깨진다.
"""
from __future__ import annotations

from inspector.judge import reference
from inspector.policy import alert_fact, canonical_reason_code, decide_delivery
from inspector.models import ChangeSet, Decision


# ─────────────────────────── 참조 판단기(규칙 기준선) ───────────────────────────
def _ncr_task(days: int, before: str = "2026-12-20", after: str = "2026-12-18", profile=None):
    return {
        "change": {
            "object_id": "NCR-2026-039",
            "origin": "changed",
            "kind": "modified",
            "source": "samples/ncr_log.csv",
            "fields": {"due_date": {"before": before, "after": after}},
            "facts": {
                "ncr_id": "NCR-2026-039",
                "severity": "B",
                "due_date": after,
                "days_until_due": days,
                "due_before": before,
                "spec_ref": "ASME VIII Div.1 UW-51",
            },
        },
        "ctx": {},
        "profile": profile or {},
        "clock": "2026-12-09T09:00:00+09:00",
    }


def _schedule_task(change_type: str, days: int, profile=None):
    return {
        "change": {
            "object_id": "pjt-a-hyd-1301-20261218",
            "origin": "schedule",
            "kind": "modified",
            "source": "samples/inspection_schedule.ics",
            "fields": {},
            "facts": {
                "uid": "pjt-a-hyd-1301-20261218@inspector.sample",
                "summary": "[수압시험] T-1301 저장탱크",
                "change_type": change_type,
                "days_until_event": days,
                "dtstart": "20261218T100000",
                "dtstart_before": "20261218T100000",
                "location": "PJT-A 야드 2구역",
                "location_before": "PJT-A 탱크파크",
                "desc": {},
            },
        },
        "ctx": {},
        "profile": profile or {},
        "clock": "2026-12-09T09:00:00+09:00",
    }


def _decision(task) -> dict:
    return reference.script_for(task)[-1]["decision"]


def test_D9_기한단축은_즉시다():
    d = _decision(_ncr_task(days=9))
    assert d["action"] == "act"
    assert d["reason_code"] == "NCR_DUE_CHANGED_CRITICAL"
    assert d["importance"] == "immediate"
    assert d["output"]["type"] == "ncr_action_plan"


def test_D3_이내_기한단축은_기존_코드_그대로():
    d = _decision(_ncr_task(days=2, before="2026-12-20", after="2026-12-11"))
    assert d["action"] == "act"
    assert d["reason_code"] == "NCR_DUE_CHANGED_SOON"


def test_14일_밖_기한단축은_묶음이다():
    d = _decision(_ncr_task(days=20))
    assert d["action"] == "digest"
    assert d["reason_code"] == "NCR_DUE_CHANGED"


def test_기한연장은_중요_변동이_아니다():
    d = _decision(_ncr_task(days=20, before="2026-12-18", after="2026-12-29"))
    assert d["action"] == "digest"
    assert d["reason_code"] == "NCR_DUE_EXTENDED"


def test_D9_장소변경은_즉시다():
    d = _decision(_schedule_task("location_change", days=9))
    assert d["action"] == "act"
    assert d["reason_code"] == "LOCATION_CHANGED_CRITICAL"
    assert d["importance"] == "immediate"
    assert "PJT-A 탱크파크" in d["reason_ko"]


def test_D3_이내_장소변경은_기존_코드_그대로():
    d = _decision(_schedule_task("location_change", days=2))
    assert d["action"] == "act"
    assert d["reason_code"] == "LOCATION_CHANGED_TODAY"


def test_14일_밖_장소변경은_묶음이다():
    d = _decision(_schedule_task("location_change", days=20))
    assert d["action"] == "digest"
    assert d["reason_code"] == "LOCATION_CHANGED"


def test_시간만_바뀌는_변경은_중요_변동이_아니다():
    d = _decision(_schedule_task("time_shift", days=9))
    assert d["action"] == "digest"
    assert d["reason_code"] == "TIME_SHIFT_FAR"


def test_중요변동_지평은_프로필로_바뀐다():
    """프로필 한 줄(important_change_within_days=7)로 D-9가 묶음으로 내려간다."""
    strict = {"alert_policy": {"important_change_within_days": 7}}
    d = _decision(_ncr_task(days=9, profile=strict))
    assert d["action"] == "digest"
    loc = _decision(_schedule_task("location_change", days=9, profile=strict))
    assert loc["action"] == "digest"


# ─────────────────────────── 이유코드·fingerprint·전달 ───────────────────────────
def test_새_이유코드의_별칭이_표준어로_정규화된다():
    for raw in ("DEADLINE_CRITICAL", "NCR_DUE_ADVANCED_CRITICAL"):
        assert canonical_reason_code(raw) == ("NCR_DUE_CHANGED_CRITICAL", raw)
    for raw in ("SCHEDULE_LOCATION_CHANGE_CRITICAL", "LOCATION_CHANGE_CRITICAL"):
        assert canonical_reason_code(raw) == ("LOCATION_CHANGED_CRITICAL", raw)


def test_기한단축은_D9이든_D2이든_같은_사실로_묶인다():
    """같은 대상·같은 기한 변경은 재알림 판정에서 한 사실이다(코드가 달라도)."""
    change = ChangeSet(
        event_key="due_date:NCR-2026-039", kind="modified", source="samples/ncr_log.csv",
        object_id="NCR-2026-039", origin="changed",
        facts={"due_before": "2026-12-20", "due_date": "2026-12-18"},
    )
    for code in ("NCR_DUE_CHANGED_SOON", "NCR_DUE_CHANGED_CRITICAL", "NCR_DUE_CHANGED"):
        d = Decision(action="act", reason_code=code, reason_ko="기한 단축")
        assert alert_fact(change, d) == ("due_changed", "2026-12-20->2026-12-18")


def test_조용한_시간에도_중요변동은_미루지_않는다(tmp_path, samples):
    """밤 23시에 D-9 장소 변경이 들어와도 07시로 미루지 않는다(즉시)."""
    from inspector.config import make_runtime

    rt = make_runtime(tmp_path / "night", "2026-12-09T23:10:00+09:00", samples=samples)
    rt.prepare(clean=True)
    rt.write_effective_profile()
    from inspector.store import Store

    store = Store(rt.state_db, rt.out_dir, rt.clock)
    change = ChangeSet(
        event_key="ics:uid:location_change", kind="modified",
        source="samples/inspection_schedule.ics", object_id="pjt-a-hyd-1301-20261218",
        origin="schedule", facts={"uid": "pjt-a-hyd-1301-20261218", "days_until_event": 9,
                                  "location": "PJT-A 야드 2구역"},
    )
    for code, word in (("LOCATION_CHANGED_CRITICAL", "중요 변동"), ("LOCATION_CHANGED_TODAY", None)):
        d = Decision(action="act", reason_code=code, reason_ko="장소 변경", importance="immediate")
        delivery = decide_delivery(d, change, rt, store, {})
        assert delivery.when == "immediate"
        if word:
            assert word in (delivery.override or "")


# ─────────────────────────── 그래프 전체 경로 ───────────────────────────
def test_E04_D9_기한단축이_즉시로_전달된다(run):
    from inspector.replay import run_event

    res = run_event(
        run,
        {"type": "csv_row_changed", "source": "samples/ncr_log.csv", "row": "NCR-2026-039",
         "changed_fields": {"due_date": {"before": "2026-12-20", "after": "2026-12-18"}}},
        "E04",
    )
    assert res["decision"]["action"] == "act"
    assert res["decision"]["reason_code"] == "NCR_DUE_CHANGED_CRITICAL"
    assert (res["delivery"] or {}).get("when") == "immediate"
    assert res["llm_calls"] == 1


def test_E11_D9_장소변경이_즉시로_전달된다(run):
    from inspector.replay import run_event

    res = run_event(
        run,
        {"type": "ics_event_changed", "source": "samples/inspection_schedule.ics",
         "event": {"uid": "pjt-a-hyd-1301-20261218", "change": "location_change",
                   "after_location": "PJT-A 야드 2구역"}},
        "E11",
    )
    assert res["decision"]["action"] == "act"
    assert res["decision"]["reason_code"] == "LOCATION_CHANGED_CRITICAL"
    assert (res["delivery"] or {}).get("when") == "immediate"
    assert res["llm_calls"] == 1
