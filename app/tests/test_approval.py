"""승인·거절 테스트 — interrupt 왕복, DecisionRecord 영속화, 억제와 재개."""
from __future__ import annotations

from langgraph.types import Command

from inspector.scenarios import thread_id_for


def test_승인요청은_interrupt로_멈추고_거절은_기록된다(run):
    spec = {"type": "mail_received", "source": "samples/inbox/2026-12-09_quote_rev2.eml",
            "event": {"amount_krw": 9300000}}
    cfg = {"configurable": {"thread_id": thread_id_for("t", "s4")}}
    state = run.graph.invoke({"event": spec, "gates": [], "history": [], "artifacts": []}, cfg)

    assert "__interrupt__" in state
    payload = state["__interrupt__"][0].value
    assert payload["type"] == "approval"
    assert payload["options"] == ["approve", "reject", "defer"]
    assert payload["limit_krw"] == 5000000
    assert state["decision"]["action"] == "ask_approval"

    state = run.graph.invoke(Command(resume={"decision": "reject", "reason_ko": "예산 없음"}), cfg)
    rec = state["approval"]
    assert rec["approval_id"] == "APR-0001"
    assert rec["action"] == "reject"
    # 억제와 알림 이력이 남는다
    sup = run.store.active_suppressions("Q-2026-118")
    assert sup and sup[0]["fact_value"] == "9300000"
    assert run.store.find_fingerprint("Q-2026-118", "quote_over_limit", 9300000) is not None


def test_승인은_외부로_아무것도_보내지_않는다(run):
    spec = {"type": "mail_received", "source": "samples/inbox/2026-12-09_quote_rev2.eml",
            "event": {"amount_krw": 9300000}}
    cfg = {"configurable": {"thread_id": thread_id_for("t", "approve")}}
    run.graph.invoke({"event": spec, "gates": [], "history": [], "artifacts": []}, cfg)
    state = run.graph.invoke(Command(resume={"decision": "approve", "reason_ko": "올려도 됨"}), cfg)
    assert state["approval"]["action"] == "approve"
    # v1에는 발송 도구가 없다 — 승인 뒤에도 남는 것은 초안 파일과 기록뿐
    assert state["approval"]["draft_path"].endswith(".md")
    assert run.store.active_suppressions("Q-2026-118") == []


def test_승인_없는_사건은_interrupt가_없다(run):
    from inspector.replay import run_event

    res = run_event(run, {"type": "csv_row_added",
                          "event": {"ncr_id": "NCR-2026-037", "project_code": "PJT-A",
                                    "equipment_tag": "V-1201", "severity": "A",
                                    "raised_date": "2026-12-09", "due_date": "2026-12-11",
                                    "status": "OPEN", "closed_date": "",
                                    "disposition": "보수용접 후 RT 재검사 필요", "owner": "lee.sh",
                                    "spec_ref": "ASME VIII Div.1 UW-51",
                                    "description": "원주방향 심 지시결함", "doc_ref": "ncr/2026/NCR-2026-037.pdf"}},
                      "S1")
    assert res["interrupts"] == []
    assert res["approval"] is None


def test_거절후_같은금액_재송부는_재승인하지_않는다(run):
    """S4 step 3 (엔진 경로) — 같은 견적·같은 금액의 **새 메일**도 다시 결재를 묻지 않는다.

    반려(12/09 22:24) 뒤 12/10 아침 같은 9,300,000원 견적이 재송부된다. 새 메시지 ID지만
    새 사실이 아니므로 관문 3의 억제가 먼저 걸려야 하고, 알림·재승인 요청(interrupt)·
    판단 호출이 모두 0이어야 한다.
    """
    from inspector.replay import run_event

    first = run_event(run, {"type": "mail_received", "source": "samples/inbox/2026-12-09_quote_rev2.eml",
                            "event": {"amount_krw": 9300000}}, "A",
                      answers=[{"decision": "reject", "reason_ko": "예산 없음"}])
    assert first["approval"]["action"] == "reject"
    assert first["alert"] and first["alert"]["fact_value"] == "9300000"

    run.rt.clock = run.rt.clock.fromisoformat("2026-12-10T09:00:00+09:00")
    run.store.clock = run.rt.clock
    again = run_event(run, {"type": "mail_received",
                            "source": "samples/inbox/2026-12-10_quote_rev2_resend.eml",
                            "event": {"message_id": "<20261210085231.q2026-118.rev2.resend@vendor01.example>",
                                      "amount_krw": 9300000}}, "B")
    assert again["decision"]["action"] == "silent"
    assert again["decision"]["reason_code"] == "SUPPRESSED_AFTER_REJECT"
    assert again["decision"]["reason_ko"] == "앞서 반려하신 같은 금액(9,300,000원)입니다. 다시 알리지 않습니다."
    assert again["llm_calls"] == 0
    assert again["interrupts"] == []
    assert again["alert"] is None
    # 알림 이력이 늘지도 않는다(재알림 0)
    assert len(run.store.get_alert_history("Q-2026-118")) == 1


def test_반려_억제는_알림이력이_없어도_유지된다(run):
    """억제가 '중복 알림'이 아니라 '반려 기록'으로 동작함을 증명한다.

    알림 이력을 지워도(다른 수집기가 덮어쓴 상황) 반려 기록만으로 같은 금액을 막는다.
    """
    import sqlite3

    from inspector.replay import run_event

    run_event(run, {"type": "mail_received", "source": "samples/inbox/2026-12-09_quote_rev2.eml",
                    "event": {"amount_krw": 9300000}}, "A",
              answers=[{"decision": "reject", "reason_ko": "예산 없음"}])
    with sqlite3.connect(run.store.path) as conn:
        conn.execute("DELETE FROM alerts WHERE object_id='Q-2026-118'")
    assert run.store.get_alert_history("Q-2026-118") == []

    run.rt.clock = run.rt.clock.fromisoformat("2026-12-10T09:00:00+09:00")
    run.store.clock = run.rt.clock
    again = run_event(run, {"type": "mail_received",
                            "source": "samples/inbox/2026-12-10_quote_rev2_resend.eml",
                            "event": {"amount_krw": 9300000}}, "B")
    assert again["decision"]["reason_code"] == "SUPPRESSED_AFTER_REJECT"
    assert again["llm_calls"] == 0
    assert again["interrupts"] == []


def test_승인번호는_최대값_다음번호로_발급된다(run):
    """행 수 기반 번호는 기록이 하나 빠지는 순간 같은 번호를 다시 내고 앞 기록을 덮어쓴다."""
    import sqlite3

    store = run.store
    assert store.next_approval_id() == "APR-0001"
    store.record_approval(approval_id="APR-0001", object_id="Q-2026-118", action="reject",
                          reason_ko="예산 없음", draft_path=None,
                          fact_type="quote_over_limit", fact_value=9300000)
    assert store.next_approval_id() == "APR-0002"
    store.record_approval(approval_id="APR-0002", object_id="Q-2026-118", action="defer",
                          reason_ko="보류", draft_path=None, fact_type=None, fact_value=None)
    with sqlite3.connect(store.path) as conn:  # 첫 기록이 다른 경로로 정리된 상황
        conn.execute("DELETE FROM approvals WHERE approval_id='APR-0001'")
    assert store.next_approval_id() == "APR-0003"


def test_거절후_새금액은_다시_열린다(run):
    from inspector.replay import run_event

    first = run_event(run, {"type": "mail_received", "source": "samples/inbox/2026-12-09_quote_rev2.eml",
                            "event": {"amount_krw": 9300000}}, "A", answers=[{"decision": "reject", "reason_ko": "예산 없음"}])
    assert first["approval"]["action"] == "reject"

    # 같은 금액 재수집 → 억제
    again = run_event(run, {"type": "mail_received", "source": "samples/inbox/2026-12-09_quote_rev2.eml",
                            "event": {"amount_krw": 9300000}}, "B")
    assert again["decision"]["action"] == "silent"
    assert again["decision"]["reason_code"] == "SUPPRESSED_AFTER_REJECT"

    # 새 금액 → 재개
    run.rt.clock = run.rt.clock.fromisoformat("2026-12-12T10:20:00+09:00")
    run.store.clock = run.rt.clock
    third = run_event(run, {"type": "mail_received", "source": "samples/inbox/2026-12-12_quote_rev3.eml",
                            "event": {"amount_krw": 12500000}}, "C")
    assert third["decision"]["action"] == "ask_approval"
    assert third["decision"]["reason_code"] == "QUOTE_OVER_LIMIT_MATERIAL_CHANGE"
    assert "APR-0001" in (third["decision"].get("carry_previous_context") or "")
