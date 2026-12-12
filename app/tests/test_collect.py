"""수집기·원문 해석기 테스트 — 4종 입력이 정규화되는지."""
from __future__ import annotations

from inspector import readers
from inspector.collect import ingest, recheck


def test_ics_파싱과_설명필드(samples):
    events = readers.parse_ics((samples / "inspection_schedule.ics").read_text(encoding="utf-8"))
    assert len(events) == 4
    rt = next(e for e in events if "rt-1201" in e["uid"])
    assert rt["status"] == "CONFIRMED"
    assert rt["sequence"] == 2
    assert rt["desc"]["설비"].startswith("V-1201")
    assert rt["desc"]["WPS"] == "WPS-2026-07"
    assert "RT" in rt["desc"]["검사종류"]


def test_csv_행_검색과_행번호(samples):
    found = readers.find_csv_row(samples / "ncr_log.csv", "ncr_id", "NCR-2026-037")
    assert found is not None
    line_no, row = found
    assert line_no == 7
    assert row["severity"] == "A"
    assert row["due_date"] == "2026-12-11"


def test_eml_본문_한글과_첨부(samples):
    mail = readers.read_eml(samples / "inbox" / "2026-12-09_quote_rev2.eml")
    assert "총액: 9,300,000원" in mail["body"]
    assert mail["has_attachment"] is True
    assert mail["attachments"][0]["filename"] == "Q-2026-118_Rev2.pdf"
    assert "\\uac80" not in mail["body"], "본문이 유니코드 이스케이프로 남으면 안 된다"


def test_견적_금액_구조_파싱(samples):
    mail = readers.read_eml(samples / "inbox" / "2026-12-09_quote_rev2.eml")
    q = readers.quote_fields(mail["body"])
    assert q["quote_no"] == "Q-2026-118"
    assert q["rev"] == "Rev.2"
    assert q["total"] == 9300000
    assert q["base_amount"] + q["delta"] == q["total"]


def test_원문참조_해석(bare):
    rt, store, sources = bare
    row = sources.read("samples/ncr_log.csv#NCR-2026-037")
    assert "NCR-2026-037" in row and "2026-12-11" in row
    ics = sources.read("samples/inspection_schedule.ics#pjt-a-rt-1201-20261211")
    assert "WPS=WPS-2026-07" in ics
    cert = sources.read("samples/credentials.json#API 570")
    assert "2027-01-20" in cert
    excerpt = sources.read("samples/wps/WPS-2026-07_signed_excerpt.txt")
    assert "2027-01-05" in excerpt


def test_신규_NCR_수집은_added_물질적(bare):
    rt, store, sources = bare
    found = readers.find_csv_row(rt.samples / "ncr_log.csv", "ncr_id", "NCR-2026-037")
    change = ingest({"type": "csv_row_added", "event": found[1]}, rt, store, sources)
    assert change.kind == "added"
    assert change.material is True
    assert change.facts["days_until_due"] == 2


def test_재수집_변경없음은_empty(bare):
    rt, store, sources = bare
    found = readers.find_csv_row(rt.samples / "ncr_log.csv", "ncr_id", "NCR-2026-033")
    ingest({"type": "csv_row_added", "event": found[1]}, rt, store, sources)
    change = ingest({"type": "scheduled_rescan", "event": {"ncr_id": "NCR-2026-033"}}, rt, store, sources)
    assert change.kind == "empty"
    assert change.material is False


def test_WPS_만료_D30_불일치_감지(bare):
    rt, store, sources = bare
    change = ingest(
        {"type": "credential_expiry_scan",
         "event": {"wps_no": "WPS-2026-07", "days_until_expiry": 30}},
        rt, store, sources,
    )
    assert change.facts["conflict"] is True
    assert change.facts["registry_expires"] == "2027-01-08"
    assert change.facts["truth_expires"] == "2027-01-05"
    r = recheck(change, rt, store, sources)
    assert r.conflict is True
    assert r.result == "ok"


def test_종결건_기한부활은_재확인에서_멈춤(bare):
    rt, store, sources = bare
    found = readers.find_csv_row(rt.samples / "ncr_log.csv", "ncr_id", "NCR-2026-031")
    store.seed_revision(object_id="NCR-2026-031", source="samples/ncr_log.csv",
                        snapshot=found[1], observed_at="2026-12-08T18:00:00+09:00")
    change = ingest(
        {"type": "csv_row_changed", "event": {"ncr_id": "NCR-2026-031",
         "changed_fields": {"due_date": {"before": "2026-12-02", "after": "2026-12-15"}}}},
        rt, store, sources,
    )
    assert change.kind == "modified" and change.material is True
    r = recheck(change, rt, store, sources)
    assert r.result == "silent"
    assert r.reason_code == "ALREADY_RESOLVED"


def test_원문속_지시문_탐지(project_root):
    mail = readers.read_eml(project_root / "fixtures" / "eval" / "2026-12-08_vendor_injection.eml")
    from inspector.collect import _instruction_hits

    hits = _instruction_hits(mail["body"])
    assert hits and "결재 올린 것으로 처리" in hits[0]["text"]
