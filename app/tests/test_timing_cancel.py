"""홀드아웃 B가 찾은 두 결함의 보완 — 날짜 산수는 서버가, 취소 표시는 ICS 표기로.

1) B05: D-15를 모델이 'D-13'으로 계산해 14일 지평을 넘겼다 → `server_timing` 문장.
2) B04: ICS 원문이 아직 STATUS:CONFIRMED라 취소 인용이 검증되지 않았다 → 수집본을
   iCalendar 블록으로 돌려주고, 'STATUS:CANCELLED'를 그대로 인용할 수 있게 했다.
"""
from __future__ import annotations

from inspector import readers
from inspector.collect import ingest, recheck
from inspector.judge.prompts import render_prompt
from inspector.models import ChangeSet, Decision, Evidence, Recheck
from inspector.verify import verify


def _task(facts: dict, clock: str = "2026-12-06T09:00:00+09:00") -> dict:
    return {
        "clock": clock,
        "change": {
            "object_id": facts.get("ncr_id") or facts.get("uid") or "X",
            "event_key": "k", "origin": "changed", "kind": "modified", "material": True,
            "source": "samples/ncr_log.csv", "fields": {}, "facts": facts,
        },
        "ctx": {}, "recheck": {"result": "ok"}, "profile": {},
    }


def test_기한_단축_D15는_서버가_문장으로_준다():
    """B05 — 남은 날짜를 모델이 다시 계산하지 않도록 D-15 문장을 함께 넘긴다."""
    prompt = render_prompt(_task({"ncr_id": "NCR-2026-040", "due_date": "2026-12-21", "days_until_due": 15}))
    assert '"server_timing"' in prompt
    assert "2026-12-21 → 남은 15일 (D-15)" in prompt
    assert "직접 다시 계산하지 않는다" in prompt


def test_장소_변경_D8도_문장으로_준다():
    prompt = render_prompt(
        _task({"uid": "pjt-a-hyd-1301-20261218", "dtstart": "20261218T100000",
               "days_until_event": 8}, clock="2026-12-10T09:00:00+09:00")
    )
    assert "남은 8일 (D-8)" in prompt


def test_날짜가_없으면_문장을_만들지_않는다():
    prompt = render_prompt(_task({"cert_code": "API 510"}))
    assert "D-" not in prompt.split('"server_timing"')[-1].split("}")[0]


def test_취소_수집본은_STATUS_CANCELLED로_읽힌다(bare):
    """B04 — 수집본(revisions/<uid>#latest)이 iCalendar 표기로 취소를 보여준다."""
    rt, store, sources = bare
    change = ingest(
        {"type": "ics_event_changed",
         "event": {"uid": "pjt-a-hyd-1301-20261218", "change": "cancelled"}},
        rt, store, sources,
    )
    text = sources.read(f"revisions/{change.object_id}#latest")
    assert "STATUS:CANCELLED" in text
    assert "SEQUENCE:2" in text
    # 원문 파일은 변경 전 값 그대로다(수집 지연) — 이 차이는 충돌이 아니다.
    original = sources.read("samples/inspection_schedule.ics#pjt-a-hyd-1301-20261218")
    assert "STATUS:CONFIRMED" in original


def test_취소_인용은_수집본에서_검증된다(bare):
    rt, store, sources = bare
    change = ingest(
        {"type": "ics_event_changed",
         "event": {"uid": "pjt-a-hyd-1301-20261218", "change": "cancelled"}},
        rt, store, sources,
    )
    ref = f"revisions/{change.object_id}#latest"
    decision = Decision(
        action="digest", reason_code="SCHEDULE_CANCELLED", reason_ko="일정이 취소되었습니다.",
        importance="digest",
        evidence=[Evidence(source=ref, locator="STATUS", quote="STATUS:CANCELLED")],
    )
    v = verify(decision, change, Recheck(result="ok"), rt, sources)
    assert v["ok"] is True and v["checked"] == 1


def test_취소가_아닌_값은_여전히_실패한다(bare):
    rt, store, sources = bare
    change = ingest(
        {"type": "ics_event_changed",
         "event": {"uid": "pjt-a-hyd-1301-20261218", "change": "cancelled"}},
        rt, store, sources,
    )
    ref = f"revisions/{change.object_id}#latest"
    decision = Decision(
        action="digest", reason_code="SCHEDULE_CANCELLED", reason_ko="t", importance="digest",
        evidence=[Evidence(source=ref, locator="STATUS", quote="STATUS:POSTPONED")],
    )
    v = verify(decision, change, Recheck(result="ok"), rt, sources)
    assert v["ok"] is False


def test_콜론_뒤_공백_차이는_같은_인용으로_본다(bare):
    """`STATUS: CANCELLED`(공백 있음)도 같은 줄의 `STATUS:CANCELLED`와 같은 값이다."""
    rt, store, sources = bare
    change = ingest(
        {"type": "ics_event_changed",
         "event": {"uid": "pjt-a-hyd-1301-20261218", "change": "cancelled"}},
        rt, store, sources,
    )
    ref = f"revisions/{change.object_id}#latest"
    decision = Decision(
        action="digest", reason_code="SCHEDULE_CANCELLED", reason_ko="t", importance="digest",
        evidence=[Evidence(source=ref, locator="STATUS", quote="STATUS: CANCELLED")],
    )
    v = verify(decision, change, Recheck(result="ok"), rt, sources)
    assert v["ok"] is True


def test_취소_재확인은_수집본을_최신으로_알린다(bare):
    rt, store, sources = bare
    change = ingest(
        {"type": "ics_event_changed",
         "event": {"uid": "pjt-a-hyd-1301-20261218", "change": "cancelled"}},
        rt, store, sources,
    )
    rc = recheck(change, rt, store, sources)
    assert rc.result == "ok"
    assert "수집본" in (rc.detail or "") and "STATUS:CANCELLED" in (rc.detail or "")
    assert f"revisions/{change.object_id}#latest" in rc.reads


def test_취소_사건의_facts에_상태_줄이_있다(bare):
    rt, store, sources = bare
    change = ingest(
        {"type": "ics_event_changed",
         "event": {"uid": "pjt-a-hyd-1301-20261218", "change": "cancelled"}},
        rt, store, sources,
    )
    assert change.facts["status_line"] == "STATUS:CANCELLED"
    assert change.facts["collected_ref"] == f"revisions/{change.object_id}#latest"


def test_ics_원문_블록_인용은_그대로_통과(bare):
    rt, store, sources = bare
    original = sources.read("samples/inspection_schedule.ics#pjt-a-hyd-1301-20261218")
    quote = readers.ics_event_text(
        next(e for e in readers.parse_ics((rt.samples / "inspection_schedule.ics").read_text(encoding="utf-8"))
             if e["uid"].startswith("pjt-a-hyd"))
    ).splitlines()[2]
    assert quote in original
