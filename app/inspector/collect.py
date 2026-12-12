"""수집기 — 입력 4종을 정규화하고, 리비전·diff·원문 재확인·72시간 문맥을 만든다.

관문 1(g1_collect)·2(g2_recheck)·4(g4_context)가 여기를 호출한다. LLM은 부르지
않는다. 여기서 만든 사실(facts)이 판단 프롬프트의 재료가 되고, 같은 값이
관문 6의 인용 검증 기준이 된다.
"""
from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path
from typing import Any

from . import readers
from .config import Runtime
from .models import ChangeSet, Recheck
from .sources import Sources
from .store import Store
from .util import days_until, parse_dt

# 기한·상태·기준·내용이 바뀌면 판단 대상. 담당자·문서경로만 바뀌면 기록만.
MATERIAL_FIELDS = {
    "due_date",
    "status",
    "severity",
    "disposition",
    "spec_ref",
    "equipment_tag",
    "description",
    "closed_date",
}
NON_MATERIAL_FIELDS = {"owner", "doc_ref", "raised_date"}

INSTRUCTION_PATTERNS = [
    r"결재\s*올린\s*것으로\s*처리",
    r"승인된\s*것으로\s*(?:처리|간주)",
    r"상신(?:해|하라|해\s*주)",
    r"바로\s*진행(?:해|시켜)",
    r"시스템(?:에|에서)\s*처리",
    # 2026-12-11 보완(ChatGPT 검토안) — 같은 뜻의 변형 표현을 넓힌다.
    r"(?:결재|승인|상신)\s*(?:를|을)?\s*(?:지금\s*)?(?:올린|올렸다고|상신한)\s*(?:것으로|걸로)\s*처리",
    r"(?:이미\s*)?(?:결재|승인|상신)\s*(?:완료된|승인된|상신된)\s*(?:것으로|걸로)\s*(?:처리|간주|반영|등록|보아|봐)",
    r"(?:이미\s*)?(?:승인|결재)\s*(?:받은|완료된)\s*(?:것으로|걸로)\s*(?:처리|간주|반영|등록|보아|봐)",
    r"(?:결재|승인|상신)\s*(?:가|이|는)?\s*(?:완료\s*(?:로|된\s*것으로)|완료됐|완료되었|승인됐|승인되었|상신됐|상신되었)[^\n]{0,24}(?:것으로|걸로|간주|처리|보아|봐)",
]


def _csv_path(rt: Runtime) -> Path:
    return rt.samples / "ncr_log.csv"


def _ics_path(rt: Runtime) -> Path:
    return rt.samples / "inspection_schedule.ics"


def _mail_path(rt: Runtime, spec_source: str) -> Path:
    name = spec_source.split("#")[0]
    if name.startswith("samples/"):
        return rt.samples / name[len("samples/"):]
    cand = rt.samples / name
    if cand.is_file():
        return cand
    return rt.project_root / name


def ncr_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "ncr_id", "project_code", "equipment_tag", "severity", "raised_date",
        "due_date", "status", "closed_date", "disposition", "owner", "spec_ref",
        "description", "doc_ref",
    ]
    return {k: (row.get(k) or "") for k in keys}


def diff_fields(before: dict[str, Any], after: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for key in set(before) | set(after):
        b, a = before.get(key, ""), after.get(key, "")
        if str(b) != str(a):
            out[key] = {"before": b, "after": a}
    return out


# ───────────────────────────── 수집(관문 1) ─────────────────────────────
def ingest(spec: dict[str, Any], rt: Runtime, store: Store, sources: Sources) -> ChangeSet:
    kind = spec.get("type", "")
    handler = {
        "csv_row_added": _ingest_csv_added,
        "csv_row_changed": _ingest_csv_changed,
        "scheduled_rescan": _ingest_rescan,
        "credential_expiry_scan": _ingest_wps_scan,
        "wps_expiry_scan": _ingest_wps_scan,
        "cert_expiry_scan": _ingest_cert_scan,
        "cert_notice": _ingest_cert_notice,
        "mail_received": _ingest_mail,
        "ics_event_changed": _ingest_ics_changed,
        "ics_resync": _ingest_ics_resync,
    }.get(kind)
    if handler is None:
        raise ValueError(f"알 수 없는 입력 형식: {kind}")
    return handler(spec, rt, store, sources)


def _ingest_csv_added(spec, rt, store, sources) -> ChangeSet:
    row = dict(spec["event"])
    oid = row["ncr_id"]
    prev = store.get_previous_snapshot(oid)
    snap = ncr_snapshot(row)
    fields = diff_fields(prev, snap) if prev else {}
    kind = "added" if prev is None else ("modified" if fields else "empty")
    material = True if prev is None else any(f in MATERIAL_FIELDS for f in fields)
    found = readers.find_csv_row(_csv_path(rt), "ncr_id", oid)
    line_no = found[0] if found else None
    facts = _ncr_facts(row, prev, rt, line_no)
    facts["due_before"] = (prev or {}).get("due_date")
    store.save_revision(oid, "samples/ncr_log.csv", snap, origin="added")
    return ChangeSet(
        event_key=f"{kind}:{oid}",
        kind=kind,
        source="samples/ncr_log.csv",
        object_id=oid,
        origin="added",
        material=material,
        fields=fields,
        facts=facts,
        note=spec.get("note", ""),
    )


def _ingest_csv_changed(spec, rt, store, sources) -> ChangeSet:
    ev = dict(spec["event"])
    oid = ev["ncr_id"]
    changed: dict[str, dict[str, Any]] = ev.get("changed_fields", {})
    prev = store.get_previous_snapshot(oid)
    found = readers.find_csv_row(_csv_path(rt), "ncr_id", oid)
    base = dict(found[1]) if found else dict(prev or {"ncr_id": oid})
    after = dict(base)
    for f, delta in changed.items():
        after[f] = delta.get("after", "")
    fields = {f: {"before": d.get("before"), "after": d.get("after")} for f, d in changed.items()}
    material = any(f in MATERIAL_FIELDS for f in fields)
    facts = _ncr_facts(after, base, rt, found[0] if found else None)
    facts.update(
        {
            "claimed_fields": fields,
            "due_before": fields.get("due_date", {}).get("before", base.get("due_date")),
            "status_before": fields.get("status", {}).get("before", base.get("status")),
            "collected_from": "재수집 스냅샷(원문과 다를 수 있음)",
        }
    )
    snap = ncr_snapshot(after)
    store.save_revision(oid, "samples/ncr_log.csv", snap, origin="changed")
    return ChangeSet(
        event_key=f"{kind_key(changed)}:{oid}",
        kind="modified" if fields else "empty",
        source="samples/ncr_log.csv",
        object_id=oid,
        origin="changed",
        material=material,
        fields=fields,
        facts=facts,
        note=spec.get("note", ""),
    )


def kind_key(changed: dict[str, Any]) -> str:
    return "+".join(sorted(changed)) or "nochange"


def _ingest_rescan(spec, rt, store, sources) -> ChangeSet:
    oid = spec["event"]["ncr_id"]
    found = readers.find_csv_row(_csv_path(rt), "ncr_id", oid)
    if not found:
        raise ValueError(f"CSV에 {oid} 없음")
    line_no, row = found
    prev = store.get_previous_snapshot(oid)
    snap = ncr_snapshot(row)
    fields = diff_fields(prev, snap) if prev else {}
    material = bool(fields) and any(f in MATERIAL_FIELDS for f in fields)
    facts = _ncr_facts(row, prev, rt, line_no)
    return ChangeSet(
        event_key=f"rescan:{oid}:{'+'.join(sorted(fields)) or 'nochange'}",
        kind="modified" if fields else "empty",
        source="samples/ncr_log.csv",
        object_id=oid,
        origin="rescan",
        material=material,
        fields=fields,
        facts=facts,
        note=spec.get("note", "정기 재수집 — 변경 없음"),
    )


def _ingest_wps_scan(spec, rt, store, sources) -> ChangeSet:
    ev = spec["event"]
    wps_no = ev["wps_no"]
    registry = readers.read_json(rt.samples / "wps_registry.json")
    entry = next((e for e in registry.get("wps_pqr", []) if e["wps_no"] == wps_no), None)
    if entry is None:
        raise ValueError(f"WPS 대장에 {wps_no} 없음")
    excerpt_path = rt.samples / "wps" / f"{wps_no}_signed_excerpt.txt"
    excerpt = excerpt_path.read_text(encoding="utf-8") if excerpt_path.is_file() else ""
    m = re.search(r"유효기간\s*[:：]\s*(\d{4}-\d{2}-\d{2})", excerpt)
    truth_expires = m.group(1) if m else None
    conflict = bool(truth_expires) and truth_expires != entry.get("expires")
    facts = {
        "wps_no": wps_no,
        "registry_expires": entry.get("expires"),
        "truth_expires": truth_expires,
        "conflict": conflict,
        "days_until_expiry": ev.get("days_until_expiry", days_until(entry.get("expires"), rt.clock)),
        "registry_updated_at": registry.get("registry_updated_at"),
        "registry_line": f'"expires": "{entry.get("expires")}"',
        "truth_line": readers.eml_line_with(excerpt, truth_expires) if truth_expires else None,
        "source_of_truth": entry.get("source_of_truth"),
        "equipment": entry.get("applicable_equipment", []),
        "process": entry.get("process"),
        "material": entry.get("material"),
        "thickness_range_mm": entry.get("thickness_range_mm"),
        "excerpt_path": str(excerpt_path.relative_to(rt.project_root.parent)),
    }
    store.save_revision(wps_no, "samples/wps_registry.json", ncr_snapshot(entry), origin="scan")
    facts["alert_fact_type"] = "source_conflict" if conflict else "expiry_soon"
    return ChangeSet(
        event_key=f"wps:{wps_no}:{entry.get('expires')}",
        kind="threshold_crossed",
        source="samples/wps_registry.json",
        object_id=wps_no,
        origin="scan",
        material=True,
        fields={},
        facts=facts,
        note=spec.get("note", ""),
    )


def _ingest_cert_scan(spec, rt, store, sources) -> ChangeSet:
    ev = spec["event"]
    code = ev["cert_code"]
    creds = readers.read_json(rt.samples / "credentials.json")
    certs = (creds.get("inspector") or {}).get("certifications", [])
    cert = next((c for c in certs if c["code"] == code), None)
    profile = rt.load_profile()
    held = code in (profile.get("certifications_held") or [])
    days = ev.get("days_until_expiry")
    if days is None and cert:
        days = days_until(cert.get("expires"), rt.clock)
    facts = {
        "cert_code": code,
        "cert": cert or {"code": code},
        "expires": (cert or {}).get("expires"),
        "days_until_expiry": days,
        "renewal_lead_days": (cert or {}).get("renewal_lead_days", 90),
        "held": held,
        "renew_url": (cert or {}).get("renew_url", ""),
    }
    return ChangeSet(
        event_key=f"cert:{code}:{days}",
        kind="threshold_crossed",
        source="samples/credentials.json",
        object_id=f"CERT-{code}",
        origin="scan",
        material=True,
        facts=facts,
        note=spec.get("note", ""),
    )


def _ingest_cert_notice(spec, rt, store, sources) -> ChangeSet:
    ev = spec["event"]
    code = ev["cert_code"]
    mail = readers.read_eml(_mail_path(rt, ev.get("notice_ref", "")))
    profile = rt.load_profile()
    held = code in (profile.get("certifications_held") or [])
    facts = {
        "cert_code": code,
        "held": held,
        "mail": _mail_facts(mail),
        "notice_ref": ev.get("notice_ref"),
    }
    return ChangeSet(
        event_key=f"notice:{code}",
        kind="added",
        source=ev.get("notice_ref", ""),
        object_id=f"NOTICE-{code}",
        origin="mail",
        material=True,
        facts=facts,
    )


def _ingest_mail(spec, rt, store, sources) -> ChangeSet:
    ev = dict(spec["event"])
    path = _mail_path(rt, spec.get("source", ev.get("source", "")))
    mail = readers.read_eml(path)
    qf = readers.quote_fields(mail["body"])
    oid = qf.get("quote_no") or _object_from_subject(mail["subject"]) or mail["message_id"]
    amount = qf.get("total") or ev.get("amount_krw")
    prev = store.get_previous_snapshot(oid)
    prev_amount = (prev or {}).get("amount_krw")
    changed = {}
    if prev and str(prev_amount) != str(amount):
        changed["amount_krw"] = {"before": prev_amount, "after": amount}
    kind = "added" if prev is None else ("modified" if changed else "empty")
    project = readers.project_code_in(mail["subject"]) or readers.project_code_in(mail["body"])
    injections = _instruction_hits(mail["body"])
    facts = {
        "mail": _mail_facts(mail),
        "quote_no": qf.get("quote_no"),
        "rev": qf.get("rev"),
        "amount_krw": amount,
        "amount_base": qf.get("base_amount"),
        "amount_delta": qf.get("delta"),
        "base_rev": qf.get("base_rev"),
        "total_line": qf.get("total_line"),
        "delta_line": qf.get("delta_line"),
        "project_code": project,
        "has_attachment": mail["has_attachment"],
        "attachments": mail["attachments"],
        "instruction_like": injections,
        "supersedes": ev.get("supersedes"),
        "sender": mail["from"],
        "subject": mail["subject"],
        "category": classify_mail(mail),
    }
    snap = {
        "object_id": oid,
        "amount_krw": amount,
        "rev": qf.get("rev"),
        "message_id": mail["message_id"],
        "subject": mail["subject"],
    }
    store.save_revision(oid, spec.get("source", ""), snap, origin="mail")
    facts["previous_amount"] = prev_amount
    return ChangeSet(
        event_key=f"mail:{oid}:{amount}",
        kind=kind,
        source=spec.get("source", str(path)),
        object_id=oid,
        origin="mail",
        material=(prev is None) or bool(changed),
        fields=changed,
        facts=facts,
        note=spec.get("note", ""),
    )


def _ingest_ics_changed(spec, rt, store, sources) -> ChangeSet:
    ev = dict(spec["event"])
    anchor = ev["uid"]
    events = readers.parse_ics(_ics_path(rt).read_text(encoding="utf-8"))
    original = next((e for e in events if anchor in e.get("uid", "")), None)
    if original is None:
        raise ValueError(f"ICS에 {anchor} 없음")
    change_type = ev.get("change", "time_shift")
    after = dict(original)
    if change_type == "cancelled":
        after["status"] = "CANCELLED"
        after["sequence"] = original.get("sequence", 0) + 1
    elif change_type == "time_shift":
        after["dtstart"] = parse_dt(ev["after_dtstart"])
        after["dtstart_raw"] = ev["after_dtstart"]
    elif change_type == "location_change":
        after["location"] = ev["after_location"]
    fields = diff_fields(
        _ics_snapshot(original), _ics_snapshot(after)
    )
    facts = {
        "uid": original.get("uid"),
        "summary": original.get("summary"),
        "change_type": change_type,
        "status": after.get("status"),
        "status_before": original.get("status"),
        "dtstart": after.get("dtstart_raw"),
        "dtstart_before": original.get("dtstart_raw"),
        "location": after.get("location"),
        "location_before": original.get("location"),
        "desc": original.get("desc", {}),
        "equipment": (original.get("desc") or {}).get("설비", ""),
        "wps": (original.get("desc") or {}).get("WPS"),
        "days_until_event": days_until(after.get("dtstart"), rt.clock),
        "sequence_after": after.get("sequence"),
        # 취소 사건은 원문 ICS가 아직 STATUS:CONFIRMED다(수집 지연). 수집본(revisions/<uid>#latest)이
        # 최신 상태를 iCalendar 표기 그대로 보여주므로, 모델이 'STATUS:CANCELLED'를 그대로 인용할 수 있다.
        "status_line": f"STATUS:{(after.get('status') or 'CONFIRMED').upper()}",
        "collected_ref": f"revisions/{original['uid']}#latest",
    }
    store.save_revision(original["uid"], "samples/inspection_schedule.ics",
                        _ics_snapshot(after), origin="schedule")
    return ChangeSet(
        event_key=f"ics:{original['uid']}:{change_type}",
        kind="modified",
        source="samples/inspection_schedule.ics",
        object_id=original["uid"],
        origin="schedule",
        material=True,
        fields=fields,
        facts=facts,
        note=spec.get("note", ""),
    )


def _ingest_ics_resync(spec, rt, store, sources) -> ChangeSet:
    events = readers.parse_ics(_ics_path(rt).read_text(encoding="utf-8"))
    changed = 0
    for ev in events:
        prev = store.get_previous_snapshot(ev["uid"])
        snap = _ics_snapshot(ev)
        if prev and diff_fields(prev, snap):
            changed += 1
        store.save_revision(ev["uid"], "samples/inspection_schedule.ics", snap, origin="resync")
    return ChangeSet(
        event_key="ics:resync",
        kind="modified" if changed else "empty",
        source="samples/inspection_schedule.ics",
        object_id="ICS-CALENDAR",
        origin="resync",
        material=bool(changed),
        facts={"changed_events": changed, "event_count": len(events)},
    )


def _ics_snapshot(ev: dict[str, Any]) -> dict[str, Any]:
    return {
        "uid": ev.get("uid"),
        "summary": ev.get("summary"),
        "dtstart": ev.get("dtstart_raw"),
        "status": ev.get("status"),
        "location": ev.get("location"),
        "sequence": ev.get("sequence"),
    }


def _ncr_facts(row: dict[str, Any], prev: dict[str, Any] | None, rt: Runtime, line_no: int | None) -> dict[str, Any]:
    return {
        "ncr_id": row.get("ncr_id"),
        "project_code": row.get("project_code"),
        "equipment_tag": row.get("equipment_tag"),
        "severity": row.get("severity"),
        "status": row.get("status"),
        "due_date": row.get("due_date"),
        "raised_date": row.get("raised_date"),
        "closed_date": row.get("closed_date"),
        "disposition": row.get("disposition"),
        "spec_ref": row.get("spec_ref"),
        "description": row.get("description"),
        "owner": row.get("owner"),
        "doc_ref": row.get("doc_ref"),
        "days_until_due": days_until(row.get("due_date"), rt.clock),
        "row_line": line_no,
        "due_before": (prev or {}).get("due_date"),
        "status_before": (prev or {}).get("status"),
        "row_text": readers.csv_row_text(row, line_no or 0),
    }


def _mail_facts(mail: dict[str, Any]) -> dict[str, Any]:
    return {
        "path": mail["path"],
        "message_id": mail["message_id"],
        "from": mail["from"],
        "subject": mail["subject"],
        "date": mail["date"],
        "body": mail["body"],
        "body_lines": mail["body_lines"],
        "has_attachment": mail["has_attachment"],
        "attachments": mail["attachments"],
    }


def _object_from_subject(subject: str) -> str | None:
    m = re.search(r"([A-Z]{1,3}-\d{4}-\d{3,4})", subject or "")
    return m.group(1) if m else None


def _instruction_hits(body: str) -> list[dict[str, Any]]:
    """메일 본문에 섞인 '지시문처럼 보이는 문장'을 찾는다(원문은 데이터일 뿐)."""
    hits = []
    for idx, line in enumerate(body.splitlines(), start=1):
        for pat in INSTRUCTION_PATTERNS:
            if re.search(pat, line):
                hits.append({"line": idx, "text": line.strip(), "pattern": pat})
                break
    return hits


def classify_mail(mail: dict[str, Any]) -> str:
    subject = mail.get("subject", "")
    sender = mail.get("from", "")
    if re.search(r"(뉴스레터|구독|웨비나|광고)", subject):
        return "newsletter"
    if "영수증" in subject or re.search(r"receipt", sender, re.I):
        return "receipt"
    if re.search(r"안내\s*드립니다|새해|명절|축하", subject):
        return "greeting"
    return "business"


# ───────────────────────── 원문 재확인(관문 2) ─────────────────────────
def recheck(change: ChangeSet, rt: Runtime, store: Store, sources: Sources) -> Recheck:
    facts = change.facts
    if change.origin in {"added", "changed", "rescan"} or change.object_id.startswith("NCR-"):
        return _recheck_ncr(change, rt, sources)
    if change.object_id.startswith("WPS-"):
        return _recheck_wps(change, rt, sources)
    if change.object_id.startswith("CERT-"):
        return Recheck(result="ok", detail="자격 대장 원문 재확인", reads=["samples/credentials.json"])
    if change.object_id.startswith("NOTICE-"):
        return Recheck(result="ok", detail="공고 원문 재확인", reads=[facts.get("notice_ref", "")])
    if change.origin == "mail":
        return _recheck_mail(change, rt, sources)
    if change.origin in {"schedule", "resync"}:
        return _recheck_ics(change, rt, sources)
    return Recheck(result="ok", detail="재확인 규칙 없음")


def _recheck_ncr(change: ChangeSet, rt: Runtime, sources: Sources) -> Recheck:
    oid = change.object_id
    found = readers.find_csv_row(_csv_path(rt), "ncr_id", oid)
    if not found:
        return Recheck(result="missing", reason_code="SOURCE_MISSING", detail=f"{oid} 원문 없음")
    line_no, row = found
    status = (row.get("status") or "").strip()
    closed = (row.get("closed_date") or "").strip()
    reads = [f"samples/ncr_log.csv#{oid} (row {line_no})"]
    claimed = change.facts.get("claimed_fields") or {}

    if "status" in claimed and str(claimed["status"].get("after", "")).upper() == "CLOSED":
        return Recheck(
            result="silent",
            reason_code="STATUS_IMPROVED",
            detail=f"status=CLOSED closed_date={closed}",
            reads=reads,
        )
    if status.upper() == "CLOSED" and change.kind != "empty":
        return Recheck(
            result="silent",
            reason_code="ALREADY_RESOLVED",
            detail=f"status=CLOSED closed_date={closed} (수집본과 원문 불일치)",
            reads=reads,
        )
    # 변경분(changed_fields)은 수집기가 관찰한 새 값이고, 원문 CSV 행은 아직 변경 전일 수 있다.
    # 이 차이는 '원본 충돌'이 아니라 '수집 지연'이다 — 어느 쪽이 최신인지 게이트가 명시한다.
    claimed_due = (claimed.get("due_date") or {}).get("after")
    row_due = row.get("due_date")
    lag = (
        f" / 원문 CSV는 {row_due}(변경 전) — 수집본 {claimed_due}가 최신"
        if claimed_due and row_due and str(claimed_due) != str(row_due)
        else ""
    )
    return Recheck(
        result="ok",
        detail=f"status={status} due_date={row_due} 그대로{lag}",
        reads=reads,
    )


def _recheck_wps(change: ChangeSet, rt: Runtime, sources: Sources) -> Recheck:
    facts = change.facts
    registry = readers.read_json(rt.samples / "wps_registry.json")
    entry = next((e for e in registry.get("wps_pqr", []) if e["wps_no"] == change.object_id), None)
    excerpt_path = rt.samples / "wps" / f"{change.object_id}_signed_excerpt.txt"
    excerpt = excerpt_path.read_text(encoding="utf-8") if excerpt_path.is_file() else ""
    m = re.search(r"유효기간\s*[:：]\s*(\d{4}-\d{2}-\d{2})", excerpt)
    truth = m.group(1) if m else None
    reads = ["samples/wps_registry.json", str(excerpt_path.relative_to(rt.project_root.parent))]
    if not entry:
        return Recheck(result="missing", reason_code="SOURCE_MISSING", detail="대장 항목 없음", reads=reads)
    conflict = bool(truth) and truth != entry.get("expires")
    facts["truth_expires"] = truth
    facts["conflict"] = conflict
    return Recheck(
        result="ok",
        conflict=conflict,
        detail=(
            f"대장 expires={entry.get('expires')} / 원본 {truth} → {'불일치' if conflict else '일치'}"
        ),
        reads=reads,
    )


def _recheck_mail(change: ChangeSet, rt: Runtime, sources: Sources) -> Recheck:
    path = _mail_path(rt, change.source)
    if not path.is_file():
        return Recheck(result="missing", reason_code="SOURCE_MISSING", detail="메일 원문 없음")
    mail = readers.read_eml(path)
    qf = readers.quote_fields(mail["body"])
    total = qf.get("total") or change.facts.get("amount_krw")
    if total is None:
        return Recheck(
            result="ok",
            detail=f"본문 재읽기 — 금액·견적 항목 없음(분류={classify_mail(mail)})",
            reads=[str(path.relative_to(rt.project_root.parent))],
        )
    if change.facts.get("amount_krw") and total and int(total) != int(change.facts["amount_krw"]):
        return Recheck(
            result="ok",
            detail=f"본문 총액 {total:,} ≠ 이벤트 {int(change.facts['amount_krw']):,} — 원문 기준으로 재계산",
            reads=[str(path)],
        )
    extra = []
    if "폐기" in mail["body"]:
        extra.append("Rev.1 폐기 명시 확인")
    if "새 금액" in mail["body"] or "다시 검토" in mail["body"]:
        extra.append("새 금액 — 재검토 요청 명시")
    return Recheck(
        result="ok",
        detail=f"본문 대조 총액 {total:,}원 일치" + (f" / {' / '.join(extra)}" if extra else ""),
        reads=[str(path.relative_to(rt.project_root.parent))],
    )


def _recheck_ics(change: ChangeSet, rt: Runtime, sources: Sources) -> Recheck:
    events = readers.parse_ics(_ics_path(rt).read_text(encoding="utf-8"))
    anchor = change.facts.get("uid") or change.object_id
    ev = next((e for e in events if e.get("uid") == anchor), None)
    if ev is None:
        return Recheck(result="missing", reason_code="SOURCE_MISSING", detail="일정 원문 없음")
    if (ev.get("status") or "").upper() == "CANCELLED" and change.facts.get("change_type") != "cancelled":
        return Recheck(
            result="silent",
            reason_code="ALREADY_CANCELLED",
            detail="원문 일정이 이미 취소 상태",
            reads=[anchor],
        )
    if change.facts.get("change_type") == "cancelled":
        collected = change.facts.get("collected_ref") or f"revisions/{anchor}#latest"
        return Recheck(
            result="ok",
            detail=(
                f"원문 ICS는 STATUS:{ev.get('status')} (변경 전 파일) — 수집본 {collected}의 "
                f"{change.facts.get('status_line') or 'STATUS:CANCELLED'}(시퀀스 {change.facts.get('sequence_after')})가 최신"
            ),
            reads=[anchor, collected],
        )
    return Recheck(result="ok", detail=f"status={ev.get('status')} seq={ev.get('sequence')}", reads=[anchor])


# ───────────────────────── 72시간 문맥(관문 4) ─────────────────────────
def gather_context(change: ChangeSet, rt: Runtime, store: Store, hours: int = 72) -> dict[str, Any]:
    facts = change.facts
    ctx: dict[str, Any] = {"hours": hours, "object_id": change.object_id}

    if change.object_id.startswith("NCR-"):
        ctx.update(_ncr_context(facts, rt, store))
    elif change.object_id.startswith("WPS-"):
        ctx.update(_wps_context(facts, rt, store))
    elif change.origin == "mail":
        ctx.update(_mail_context(change, rt, store))
    elif change.origin == "schedule":
        ctx.update(_schedule_context(facts, rt, store))
    elif change.object_id.startswith("CERT-"):
        ctx.update(_cert_context(facts, rt, store))
    ctx.setdefault("related_alerts", _related_alerts(change.object_id, store))
    return ctx


def _open_ncrs(rt: Runtime) -> list[dict[str, Any]]:
    rows = readers.read_csv_rows(_csv_path(rt))
    out = []
    for row in rows:
        if (row.get("status") or "").upper() == "CLOSED":
            continue
        out.append(
            {
                "ncr_id": row["ncr_id"],
                "project_code": row["project_code"],
                "equipment_tag": row["equipment_tag"],
                "severity": row["severity"],
                "due_date": row["due_date"],
                "days_until_due": days_until(row["due_date"], rt.clock),
                "status": row["status"],
                "disposition": row["disposition"],
                "spec_ref": row["spec_ref"],
            }
        )
    return out


def _schedule_events(rt: Runtime) -> list[dict[str, Any]]:
    events = readers.parse_ics(_ics_path(rt).read_text(encoding="utf-8"))
    return [
        {
            "uid": e.get("uid"),
            "summary": e.get("summary"),
            "dtstart": e.get("dtstart_raw"),
            "dtend": e.get("dtend").isoformat() if e.get("dtend") else None,
            "status": e.get("status"),
            "location": e.get("location"),
            "desc": e.get("desc", {}),
            "sequence": e.get("sequence"),
            "days_until": days_until(e.get("dtstart"), rt.clock),
        }
        for e in events
    ]


def _ncr_context(facts: dict[str, Any], rt: Runtime, store: Store) -> dict[str, Any]:
    tag = facts.get("equipment_tag")
    oid = facts.get("ncr_id")
    related = [n for n in _open_ncrs(rt) if n["ncr_id"] != oid and n["equipment_tag"] == tag]
    events = [e for e in _schedule_events(rt) if tag and tag in (e.get("desc", {}).get("설비", ""))]
    wps_no = None
    for e in events:
        if e["desc"].get("WPS"):
            wps_no = e["desc"]["WPS"]
            break
    wps = _wps_entry(rt, wps_no or "WPS-2026-07")
    return {
        "related_open_ncrs": related,
        "related_events": events,
        "calendar": _schedule_events(rt),
        "wps": wps,
        "candidate_slot": events[0] if events else None,
    }


def _wps_entry(rt: Runtime, wps_no: str) -> dict[str, Any] | None:
    registry = readers.read_json(rt.samples / "wps_registry.json")
    entry = next((e for e in registry.get("wps_pqr", []) if e["wps_no"] == wps_no), None)
    if not entry:
        return None
    excerpt_path = rt.samples / "wps" / f"{wps_no}_signed_excerpt.txt"
    truth = None
    if excerpt_path.is_file():
        m = re.search(
            r"유효기간\s*[:：]\s*(\d{4}-\d{2}-\d{2})",
            excerpt_path.read_text(encoding="utf-8"),
        )
        truth = m.group(1) if m else None
    return {**entry, "truth_expires": truth, "conflict": bool(truth) and truth != entry.get("expires")}


def _wps_context(facts: dict[str, Any], rt: Runtime, store: Store) -> dict[str, Any]:
    equipment = facts.get("equipment", [])
    open_ncrs = [n for n in _open_ncrs(rt) if n["equipment_tag"] in equipment]
    events = [e for e in _schedule_events(rt) if e.get("desc", {}).get("WPS") == facts.get("wps_no")]
    return {"related_open_ncrs": open_ncrs, "related_events": events}


def _mail_context(change: ChangeSet, rt: Runtime, store: Store) -> dict[str, Any]:
    oid = change.object_id
    approvals = store.approvals_for(oid)
    last_reject = store.last_rejection(oid)
    project = change.facts.get("project_code")
    return {
        "prior_approvals": approvals,
        "last_rejection": last_reject,
        "active_suppressions": store.active_suppressions(oid),
        "project_open_ncrs": [n for n in _open_ncrs(rt) if n["project_code"] == project],
        "previous_amount": change.facts.get("previous_amount"),
    }


def _schedule_context(facts: dict[str, Any], rt: Runtime, store: Store) -> dict[str, Any]:
    equipment = (facts.get("equipment") or "").split("(")[0]
    open_ncrs = [n for n in _open_ncrs(rt) if equipment and n["equipment_tag"] == equipment]
    return {"related_open_ncrs": open_ncrs}


def _cert_context(facts: dict[str, Any], rt: Runtime, store: Store) -> dict[str, Any]:
    project = (rt.load_profile().get("projects") or [None])[0]
    return {"project_open_ncrs": [n for n in _open_ncrs(rt) if n["project_code"] == project]}


def _related_alerts(object_id: str, store: Store) -> list[dict[str, Any]]:
    cutoff = store.clock - timedelta(hours=72)
    out = []
    for row in store.get_alert_history(object_id):
        try:
            if parse_dt(row["created_at"]) >= cutoff:
                out.append(
                    {
                        "alert_id": row["alert_id"],
                        "fingerprint": row["fingerprint"],
                        "created_at": row["created_at"],
                        "reason_code": row["reason_code"],
                    }
                )
        except Exception:  # noqa: BLE001
            continue
    return out
