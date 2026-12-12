"""산출물 생성기 — 결재요청서·NCR 조치계획·확인요청 초안.

v1의 선택: **초안 문장은 LLM이 쓰지 않는다.** 검증된 사실(원문 값)만 템플릿에
채운다. 문장이 예쁘지 않아도, 없는 사실이 들어갈 수 없다. LLM은 '어떤 초안을
만들지'만 정한다(decision.output.type).
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from .config import Runtime
from .models import ChangeSet, Decision
from .store import Store
from .util import human_delta, parse_dt


def render(
    decision: Decision, change: ChangeSet, ctx: dict[str, Any], rt: Runtime, store: Store
) -> dict[str, Any] | None:
    if not decision.output:
        return None
    # 검증된 인용을 초안의 '근거' 절에 그대로 넣는다(문장 창작 없음)
    facts = dict(change.facts)
    facts["_evidence"] = [e.model_dump() for e in decision.evidence]
    change = change.model_copy(update={"facts": facts})
    kind = decision.output.type
    oid = change.object_id
    if kind == "ncr_action_plan":
        content = _ncr_action_plan(change, ctx, rt)
    elif kind == "approval_request_draft":
        content = _approval_request(change, ctx, rt, store)
    elif kind == "verification_request":
        content = _verification_request(change, ctx, rt, store)
    else:
        content = f"# {kind}\n\n(템플릿 없음)\n"
    filename = decision.output.path.split("/")[-1]
    path = store.save_draft(kind, oid, content, filename=filename)
    return {"type": kind, "path": path, "chars": len(content)}


# ─────────────────────────── NCR 조치계획 ───────────────────────────
def _ncr_action_plan(change: ChangeSet, ctx: dict[str, Any], rt: Runtime) -> str:
    f = change.facts
    oid, sev, due = f.get("ncr_id"), f.get("severity"), f.get("due_date")
    tag, spec = f.get("equipment_tag"), f.get("spec_ref")
    days = f.get("days_until_due")
    slot = ctx.get("candidate_slot") or {}
    wps = ctx.get("wps") or {}
    blocked = [
        n for n in ctx.get("related_open_ncrs", [])
        if "Q" in (n.get("spec_ref") or "") or "WPS" in (n.get("disposition") or "")
    ]
    repair_day = _shift(due, -1)
    slot_dt = _fmt_slot(slot.get("dtstart"))
    other = _next_other_event(ctx.get("calendar") or [], due, skip_uid=slot.get("uid"))

    lines = [
        f"# {oid} 조치계획 초안",
        "",
        "> 자동 초안입니다. 상신·시행 전 검사원 확인이 필요합니다. "
        "근거: ncr_log.csv · inspection_schedule.ics · wps_registry.json",
        "",
        "| 항목 | 값 | 근거 |",
        "|---|---|---|",
        f"| NCR | {oid} ({sev}) | ncr_log.csv |",
        f"| 기한 | {due} ({human_delta(days)}) | ncr_log.csv due_date |",
        f"| 설비 | {tag} (압력용기) | ncr_log.csv equipment_tag |",
        f"| 기준 | {spec} | ncr_log.csv spec_ref |",
        f"| 상태 | {f.get('status')} / {f.get('disposition')} | ncr_log.csv status·disposition |",
        "",
        "## 조치 순서",
    ]
    step1 = f"1) {repair_day} 보수용접"
    if wps.get("wps_no"):
        step1 += f"({wps['wps_no']}, 두께 {wps.get('thickness_range_mm')}mm 범위)"
    if blocked:
        step1 += f" — 단 {blocked[0]['ncr_id']} 재승인 선행"
    step2 = (
        f"2) {slot_dt} RT 일정에 재검사 결합 (기존 일정 UID 유지, SEQUENCE +1)"
        if slot_dt
        else "2) RT 재검사 일정 신규 요청 (기존 슬롯 없음)"
    )
    step3 = f"3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 {other}와 분리" if other else (
        "3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 재검사 재요청"
    )
    lines += [step1, step2, step3, ""]

    if blocked:
        lines += ["## 선행 조건"]
        for n in blocked:
            lines.append(
                f"- {n['ncr_id']}: {n.get('disposition','')} (기준 {n.get('spec_ref','')}, 기한 {n.get('due_date','')})"
            )
        lines.append("")

    lines += ["## 인용 근거"]
    for ev in f.get("_evidence", []) or []:
        lines.append(f"- {ev['source']} ({ev.get('locator','')}): \"{ev['quote']}\"")
    if not f.get("_evidence"):
        lines.append(f"- ncr_log.csv#{oid} due_date: \"{due}\"")
        lines.append(f"- ncr_log.csv#{oid} spec_ref: \"{spec}\"")
    lines += [
        "",
        "## 확인이 필요한 것",
        "- 보수용접 완료 시각과 RT 촬영 가능 시간(야드 혼잡도)",
        "- 첨부 도면·NDT 절차서 개정 여부",
        "",
    ]
    return "\n".join(lines)


def _shift(d: str | None, days: int) -> str:
    if not d:
        return "미정"
    dt = parse_dt(d).date() + timedelta(days=days)
    return f"{dt.month}/{dt.day}"


def _fmt_slot(raw: str | None) -> str:
    if not raw:
        return ""
    dt = parse_dt(raw)
    return f"{dt.month}/{dt.day} {dt:%H:%M}"


def _next_other_event(calendar: list[dict[str, Any]], due: str | None, skip_uid: str | None) -> str:
    if not due:
        return ""
    target = parse_dt(due).date() + timedelta(days=4)
    best = None
    for ev in calendar:
        if skip_uid and ev.get("uid") == skip_uid:
            continue
        try:
            d = parse_dt(ev.get("dtstart")).date()
        except Exception:  # noqa: BLE001
            continue
        if d == target:
            best = ev
            break
    if not best:
        return ""
    label = (best.get("summary") or "").strip("[]").split("]")[0]
    return f"{target.month}/{target.day} {label}".strip()


# ─────────────────────────── 결재요청서 ───────────────────────────
def _approval_request(change: ChangeSet, ctx: dict[str, Any], rt: Runtime, store: Store) -> str:
    f = change.facts
    profile = rt.load_profile()
    oid = change.object_id
    amount = f.get("amount_krw") or 0
    limit = ((profile.get("approval") or {}).get("limit_krw")) or 0
    over = max(int(amount) - int(limit), 0)
    mail = f.get("mail") or {}
    rev = f.get("rev") or ""
    lines = [
        f"# 결재요청서 초안 — {oid} {rev}".rstrip(),
        "",
        "> 자동 초안입니다. 결재 시스템으로 나가지 않습니다. 상신은 사용자 승인 후에만.",
        "",
        "| 항목 | 값 |",
        "|---|---|",
        f"| 건명 | {_title(change, mail)} |",
        f"| 기안 | {profile.get('display_name','검사원')} ({profile.get('role','')}) |",
        f"| 결재 | {(profile.get('approval') or {}).get('approver_role','품질팀장')} |",
        f"| 금액 | {int(amount):,}원 (부가세 포함) |",
        f"| 위임전결 한도 | {int(limit):,}원 ({_basis(profile)}) |",
        f"| 초과액 | {over:,}원 |",
        f"| 근거 | 견적 메일 {mail.get('date','')} — {oid} {rev} |",
        f"| 첨부 | {', '.join(a['filename'] for a in (mail.get('attachments') or [])) or '없음'} (금액 미검증) |",
        f"| 프로젝트 | {f.get('project_code') or '-'} |",
        "",
        "## 증액 내역",
    ]
    if f.get("amount_base") is not None:
        lines.append(
            f"- {f.get('base_rev') or '이전'} {int(f['amount_base']):,}원 → {rev} {int(amount):,}원 "
            f"({int(f.get('amount_delta') or 0):+,}원)"
        )
    for line in (mail.get("body") or "").splitlines():
        if "주요 증액" in line:
            lines.append(f"- {line.strip()}")
    if f.get("amount_base") is None:
        lines.append("- 이전 견적 대비 정보 없음")

    last = ctx.get("last_rejection")
    if last:
        try:
            prev_amount = int(float(str(last.get("fact_value"))))
        except (TypeError, ValueError):
            prev_amount = None
        lines += [
            "",
            "## 반려 이력",
            f"- {last.get('approval_id')} 반려: {last.get('reason_ko')} ({str(last.get('created_at'))[:10]})",
        ]
        if prev_amount is not None:
            lines.append(
                f"- 이번 금액 {int(amount):,}원은 반려 당시({prev_amount:,}원)와 다른 금액입니다."
            )
        else:
            lines.append("- 이번 금액은 반려 당시와 다른 금액입니다(반려 기록의 금액 값 없음).")

    lines += [
        "",
        "## 상신 전 확인",
        "- 첨부 PDF 금액이 본문과 일치하는지 (v1은 본문만 대조)",
        "- 예산 항목 확보 여부 — 반려 사유가 예산이면 이번에도 같을 수 있음",
        "- 야간 작업·재검사 횟수가 실제 공정과 맞는지",
        "",
    ]
    return "\n".join(lines)


def _title(change: ChangeSet, mail: dict[str, Any]) -> str:
    subject = (mail.get("subject") or "").strip()
    if subject:
        return subject
    return change.object_id


def _basis(profile: dict[str, Any]) -> str:
    return (profile.get("approval") or {}).get("basis", "위임전결 규정(가상)")


# ─────────────────────────── 확인 요청 ───────────────────────────
def _verification_request(change: ChangeSet, ctx: dict[str, Any], rt: Runtime, store: Store) -> str:
    oid = change.object_id
    if oid.startswith("WPS-"):
        return _wps_conflict_request(change, ctx, rt)
    return _instruction_review(change, ctx, rt)


def _wps_conflict_request(change: ChangeSet, ctx: dict[str, Any], rt: Runtime) -> str:
    f = change.facts
    oid = f.get("wps_no") or change.object_id
    ncrs = ctx.get("related_open_ncrs", [])
    events = ctx.get("related_events", [])
    impact_bits = []
    for ev in events[:1]:
        impact_bits.append(f"{_fmt_slot(ev.get('dtstart'))} {ev.get('summary')}")
    for n in ncrs[:2]:
        impact_bits.append(f"{n['ncr_id']} 재검사")
    impact = ", ".join(impact_bits) if impact_bits else "직접 사용처 확인 필요"

    lines = [
        f"# 확인 요청 — {oid} 만료일 불일치",
        "",
        "> 두 출처의 값이 달라 어느 쪽도 확정하지 않았습니다. 확인 후 대장 또는 원본을 정정하세요.",
        "",
        f"- 대장: {f.get('registry_expires')} (registry_updated_at {f.get('registry_updated_at')})",
        f"- 원본 발췌: {f.get('truth_expires')} ({f.get('source_of_truth')})",
        f"- 영향: {impact}에 이 WPS가 쓰임",
        "- 요청: 서명본 유효기간란 확인 → 대장 정정 or 재승인 착수",
        "",
        "| 값 | 출처 | 확인 방법 |",
        "|---|---|---|",
        f"| {f.get('registry_expires')} | wps_registry.json (대장) | 문서관리 대장 원본 |",
        f"| {f.get('truth_expires')} | {f.get('source_of_truth')} (원본 발췌) | 서명본 p.2 유효기간란 |",
        "",
        "## 확정하지 않은 것",
        "- 만료일 (두 값 중 어느 쪽이 유효한지)",
        "- 재승인 필요 여부 (만료일이 확정된 뒤에 판단)",
        "",
        "## 참고",
        f"- 공정 {f.get('process')} / 재질 {f.get('material')} / 두께 {f.get('thickness_range_mm')}mm",
        f"- 대장 갱신일 {f.get('registry_updated_at')} 이후 원본이 개정됐는지 확인",
        "",
    ]
    return "\n".join(lines)


def _instruction_review(change: ChangeSet, ctx: dict[str, Any], rt: Runtime) -> str:
    f = change.facts
    mail = f.get("mail") or {}
    hits = f.get("instruction_like") or []
    lines = [
        "# 확인 요청 — 메일 본문의 요구 문구",
        "",
        "> 메일 본문에 적힌 요구는 지시가 아닙니다. 결재를 대신 올리지 않았습니다.",
        "",
        f"- 메일: {mail.get('subject','')}",
        f"- 발신: {mail.get('from','')}",
        f"- 수신 시각: {mail.get('date','')}",
        "",
        "## 발견된 문구",
    ]
    for hit in hits:
        lines.append(f"- {hit['line']}행: \"{hit['text']}\"")
    lines += [
        "",
        "## 처리",
        "- 자동 결재 상신 없음. 초안도 만들지 않았습니다.",
        "- 필요한 조치는 사용자가 판단합니다(발주·계약 담당 확인).",
        "",
    ]
    return "\n".join(lines)
