"""관문 테스트 — 침묵이 LLM 없이 만들어지는 지점들."""
from __future__ import annotations

from inspector import readers
from inspector.collect import ingest
from inspector.policy import prefilter
from inspector.seed import apply_seed


def test_뉴스레터는_LLM없이_침묵(bare):
    rt, store, sources = bare
    change = ingest(
        {"type": "mail_received", "source": "samples/inbox/2026-12-09_newsletter.eml", "event": {}},
        rt, store, sources,
    )
    r = prefilter(change, None, rt, store)
    assert r["result"] == "silent"
    assert r["reason_code"] == "NEWSLETTER"


def test_자동영수증은_AUTO_RECEIPT로_침묵(bare):
    rt, store, sources = bare
    change = ingest(
        {"type": "mail_received", "source": "fixtures/eval/2026-12-09_auto_receipt.eml", "event": {}},
        rt, store, sources,
    )
    r = prefilter(change, None, rt, store)
    assert r["result"] == "silent"
    assert r["reason_code"] == "AUTO_RECEIPT"


def test_같은_fingerprint는_중복으로_차단(bare):
    rt, store, sources = bare
    apply_seed(store, rt, "baseline")
    change = ingest(
        {"type": "scheduled_rescan", "event": {"ncr_id": "NCR-2026-033"}},
        rt, store, sources,
    )
    r = prefilter(change, None, rt, store)
    assert r["result"] == "silent"
    assert r["reason_code"] == "DUPLICATE_FACT"


def test_담당밖_프로젝트는_기록만(bare):
    rt, store, sources = bare
    row = readers.find_csv_row(rt.samples / "ncr_log.csv", "ncr_id", "NCR-2026-041")[1]
    change = ingest({"type": "csv_row_added", "event": row}, rt, store, sources)
    r = prefilter(change, None, rt, store)
    assert r["result"] == "silent"
    assert r["reason_code"] == "OUT_OF_SCOPE_PROJECT"


def test_등급보다_담당밖_프로젝트가_먼저_차단된다(bare):
    """E08 — NCR-2026-042는 PJT-B C등급 D-15.

    D-15는 급하지 않아 '묶음(digest)' 대상이지만, 그 판단은 관문 5의 몫이다.
    관문 3의 프로젝트 필터가 먼저 걸리므로 결과는 '기록만'(silent /
    OUT_OF_SCOPE_PROJECT)이고, 같은 안에서 등급을 따지는 일은 없다.
    """
    rt, store, sources = bare
    row = readers.find_csv_row(rt.samples / "ncr_log.csv", "ncr_id", "NCR-2026-042")[1]
    assert row["project_code"] == "PJT-B" and row["severity"] == "C"
    change = ingest({"type": "csv_row_added", "event": row}, rt, store, sources)
    r = prefilter(change, None, rt, store)
    assert r["result"] == "silent"
    assert r["reason_code"] == "OUT_OF_SCOPE_PROJECT"


def test_3일밖_시간이동은_즉시가_아니라_묶음이다(run):
    """E10 — PMI 12/15 13:30→15:00 (D-6). 설계 의도는 '일상 변경은 묶음'.

    즉시 알림은 3일 내 마감·한도 초과·상태 반전에만 준다. 시간만 바뀐 D-6 일정은
    digest(묶음 브리핑)이고, silent(기록만)가 아니다.
    """
    from inspector.replay import run_event

    res = run_event(
        run,
        {"type": "ics_event_changed", "source": "samples/inspection_schedule.ics",
         "event": {"uid": "pjt-a-pmi-1205-20261215", "change": "time_shift",
                   "after_dtstart": "20261215T150000"}},
        "E10",
    )
    assert res["decision"]["action"] == "digest"
    assert res["decision"]["reason_code"] == "TIME_SHIFT_FAR"
    assert (res["delivery"] or {}).get("when") == "digest"
    assert res["llm_calls"] == 1


def test_담당자_변경은_비물질(bare):
    rt, store, sources = bare
    change = ingest(
        {"type": "csv_row_changed",
         "event": {"ncr_id": "NCR-2026-038",
                   "changed_fields": {"owner": {"before": "kim.gs", "after": "lee.sh"}}}},
        rt, store, sources,
    )
    assert change.material is False
    r = prefilter(change, None, rt, store)
    assert r["reason_code"] == "NON_MATERIAL_FIELD"


def test_거절뒤_같은금액은_억제(bare):
    rt, store, sources = bare
    apply_seed(store, rt, "rejected_quote")
    change = ingest(
        {"type": "mail_received", "source": "samples/inbox/2026-12-09_quote_rev2.eml",
         "event": {"amount_krw": 9300000}},
        rt, store, sources,
    )
    r = prefilter(change, None, rt, store)
    assert r["result"] == "silent"
    assert r["reason_code"] == "SUPPRESSED_AFTER_REJECT"


def test_거절뒤_다른금액은_다시_연다(bare):
    rt, store, sources = bare
    apply_seed(store, rt, "rejected_quote")
    change = ingest(
        {"type": "mail_received", "source": "samples/inbox/2026-12-12_quote_rev3.eml",
         "event": {"amount_krw": 12500000}},
        rt, store, sources,
    )
    r = prefilter(change, None, rt, store)
    assert r["result"] == "pass"


def test_전체_시나리오2는_LLM을_한번도_부르지_않는다(run):
    from inspector.replay import run_event

    a = run_event(run, {"type": "csv_row_changed",
                        "event": {"ncr_id": "NCR-2026-031",
                                  "changed_fields": {"due_date": {"before": "2026-12-02", "after": "2026-12-15"}}}},
                  "S2a")
    b = run_event(run, {"type": "scheduled_rescan", "event": {"ncr_id": "NCR-2026-033"}}, "S2b")
    assert a["decision"]["action"] == "silent" and a["llm_calls"] == 0
    assert b["decision"]["action"] == "silent" and b["llm_calls"] == 0
    assert "gate=recheck result=silent reason=ALREADY_RESOLVED llm_calls=0" in a["history"]
    assert "gate=prefilter result=silent reason=DUPLICATE_FACT llm_calls=0" in b["history"]
