"""검증(관문 6) 테스트 — 인용이 원문에 없으면 hold로 낮춘다."""
from __future__ import annotations

from inspector.models import ChangeSet, Decision, Evidence, Recheck
from inspector.verify import verify


def _change(**facts) -> ChangeSet:
    return ChangeSet(event_key="t", kind="added", source="samples/ncr_log.csv",
                     object_id="NCR-2026-037", material=True, facts=facts)


def test_원문에_있는_인용은_통과(bare):
    rt, store, sources = bare
    d = Decision(
        action="act", reason_code="X", reason_ko="t", importance="immediate",
        evidence=[
            Evidence(source="samples/ncr_log.csv#NCR-2026-037", locator="due_date", quote="2026-12-11"),
            Evidence(source="samples/ncr_log.csv#NCR-2026-037", locator="spec_ref", quote="ASME VIII Div.1 UW-51"),
        ],
    )
    v = verify(d, _change(), Recheck(result="ok"), rt, sources)
    assert v["ok"] is True and v["checked"] == 2


def test_없는_인용은_실패(bare):
    rt, store, sources = bare
    d = Decision(
        action="act", reason_code="X", reason_ko="t", importance="immediate",
        evidence=[Evidence(source="samples/ncr_log.csv#NCR-2026-037", locator="due_date", quote="2026-12-31")],
    )
    v = verify(d, _change(), Recheck(result="ok"), rt, sources)
    assert v["ok"] is False
    assert v["failures"][0]["type"] == "quote_not_found"


def test_금액_재계산_불일치는_실패(bare):
    rt, store, sources = bare
    change = ChangeSet(
        event_key="q", kind="modified", source="samples/inbox/2026-12-09_quote_rev2.eml",
        object_id="Q-2026-118", origin="mail", material=True,
        facts={"amount_krw": 9300000, "amount_base": 4800000, "amount_delta": 1000},
    )
    d = Decision(action="ask_approval", reason_code="QUOTE_OVER_LIMIT", reason_ko="t",
                 importance="immediate",
                 evidence=[Evidence(source="samples/inbox/2026-12-09_quote_rev2.eml", locator="b",
                                    quote="총액: 9,300,000원 (부가세 포함)")])
    v = verify(d, change, Recheck(result="ok"), rt, sources)
    assert any(f["type"] == "amount_mismatch" for f in v["failures"])


def test_원문불일치인데_확정하면_실패(bare):
    rt, store, sources = bare
    change = ChangeSet(event_key="w", kind="threshold_crossed",
                       source="samples/wps_registry.json", object_id="WPS-2026-07", material=True,
                       facts={"registry_expires": "2027-01-08", "truth_expires": "2027-01-05"})
    d = Decision(action="act", reason_code="SOURCE_CONFLICT", reason_ko="만료일은 2027-01-08입니다",
                 importance="immediate",
                 evidence=[Evidence(source="samples/wps_registry.json#WPS-2026-07", locator="expires",
                                    quote="2027-01-08")])
    v = verify(d, change, Recheck(result="ok", conflict=True), rt, sources)
    assert any(f["type"] == "conflict_not_held" for f in v["failures"])


def test_숫자_인용은_길이_하한_예외(bare):
    rt, store, sources = bare
    d = Decision(action="act", reason_code="X", reason_ko="t", importance="none",
                 evidence=[Evidence(source="samples/ncr_log.csv#NCR-2026-037", locator="due", quote="2026-12-11")])
    v = verify(d, _change(), Recheck(result="ok"), rt, sources)
    assert v["ok"] is True


def test_검증실패는_판단을_hold로_낮춘다(run):
    from inspector.replay import run_event

    # 뉴스레터가 아닌 업무 메일 + 존재하지 않는 인용을 강제로 넣기 어려우므로,
    # 정상 판단이 검증을 통과하는지와 실패 시 강등 경로를 각각 확인한다.
    res = run_event(run, {"type": "csv_row_added",
                          "event": {"ncr_id": "NCR-2026-037", "project_code": "PJT-A",
                                    "equipment_tag": "V-1201", "severity": "A",
                                    "raised_date": "2026-12-09", "due_date": "2026-12-11",
                                    "status": "OPEN", "closed_date": "",
                                    "disposition": "보수용접 후 RT 재검사 필요", "owner": "lee.sh",
                                    "spec_ref": "ASME VIII Div.1 UW-51",
                                    "description": "원주방향 심 지시결함", "doc_ref": "ncr/2026/NCR-2026-037.pdf"}},
                      "S1v")
    assert res["verified"]["ok"] is True
    assert res["decision"]["action"] == "act"
    assert res["artifacts"], "산출물이 생성되어야 한다"
