"""참조 판단기(reference reasoner) — 오프라인 fixture의 '녹음된 판단'을 만든다.

왜 필요한가: API 키 없이도 5대 시나리오와 20건 평가셋을 **같은 그래프·같은 도구·
같은 검증**으로 돌려 보려면 모델 응답이 고정돼 있어야 한다. 이 모듈은 샘플 원문을
직접 읽어 (1) 어떤 원문을 읽을지(도구 호출 순서), (2) 무슨 판단을 낼지를 만들어
fixture로 저장한다.

중요: 이 판단기는 'LLM의 성능'이 아니라 '설계한 규칙의 기준선'이다. 실모델 모드
(--live)에서는 같은 프롬프트가 Gemini/Claude로 가고 이 모듈은 쓰이지 않는다.
"""
from __future__ import annotations

from typing import Any

from ..util import human_delta, important_change_within_days, parse_dt

# 판단 규칙을 고치면 올린다 — fixture 키에 들어가 오래된 녹음이 재생되지 않게.
VERSION = "2026-12-12.1"


def script_for(task: dict[str, Any]) -> list[dict[str, Any]]:
    calls, decision = _reason(task)
    steps: list[dict[str, Any]] = []
    if calls:
        steps.append({"type": "tool_calls", "calls": calls})
    steps.append({"type": "final", "decision": decision})
    return steps


# ─────────────────────────────── 분기 ───────────────────────────────
def _reason(task: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    change = task["change"]
    ctx = task.get("ctx") or {}
    profile = task.get("profile") or {}
    oid = change["object_id"]

    if oid.startswith("NCR-"):
        return _ncr(task, ctx, profile)
    if oid.startswith("WPS-"):
        return _wps(task, ctx)
    if oid.startswith("CERT-"):
        return _cert(task, profile)
    if oid.startswith("NOTICE-"):
        return _cert_notice(task, profile)
    if change.get("origin") == "mail" or oid.startswith("Q-"):
        return _quote_mail(task, ctx, profile)
    if change.get("origin") == "schedule":
        return _schedule(task, ctx, profile)
    return [], _silent("NO_RULE", "판단 규칙이 없는 입력입니다.")


# ─────────────────────────────── NCR ───────────────────────────────
def _ncr(task, ctx, profile) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    f = task["change"]["facts"]
    oid = f.get("ncr_id")
    sev = (f.get("severity") or "").upper()
    days = f.get("days_until_due")
    due = f.get("due_date")
    tag = f.get("equipment_tag")
    spec_ref = f.get("spec_ref")
    fields = task["change"].get("fields") or {}
    calls = [
        {"name": "read_source", "args": {"source_ref": f"samples/ncr_log.csv#{oid}"}},
    ]
    slot = ctx.get("candidate_slot")
    if slot:
        calls.append(
            {"name": "read_source", "args": {"source_ref": f"samples/inspection_schedule.ics#{slot['uid']}"}}
        )
    wps = ctx.get("wps")
    if wps:
        calls.append(
            {"name": "read_source", "args": {"source_ref": f"samples/wps_registry.json#{wps['wps_no']}"}}
        )

    evidence = [
        {
            "source": f"samples/ncr_log.csv#{oid}",
            "locator": "due_date",
            "quote": str(f.get("due_before") or due),
        },
        {"source": f"samples/ncr_log.csv#{oid}", "locator": "spec_ref", "quote": str(spec_ref)},
    ]
    # 변경 건: 새 값은 '수집본'(리비전)에 있고, CSV는 원본이다 — 출처를 나눠 인용한다
    for field, delta in (fields or {}).items():
        after = delta.get("after")
        if after not in (None, ""):
            evidence.insert(
                0,
                {
                    "source": f"revisions/{oid}#latest",
                    "locator": f"{field}(수집본)",
                    "quote": str(after),
                },
            )
    if slot and slot.get("desc", {}).get("WPS"):
        evidence.append(
            {
                "source": f"samples/inspection_schedule.ics#{slot['uid']}",
                "locator": "DESCRIPTION",
                "quote": f"WPS={slot['desc']['WPS']}",
            }
        )
    if wps and wps.get("expires"):
        evidence.append(
            {
                "source": f"samples/wps_registry.json#{wps['wps_no']}",
                "locator": "expires",
                "quote": str(wps["expires"]),
            }
        )

    side = []
    if slot:
        side.append(
            f"{_md(slot['dtstart'])} {slot.get('summary','')} 일정이 이미 {tag}로 잡혀 있어 "
            "재검사 슬롯을 그 일정에 붙일 수 있음(보수용접 완료 전제)"
        )
    blocked = [n for n in ctx.get("related_open_ncrs", []) if "WPS" in (n.get("disposition") or "") or "QW" in (n.get("spec_ref") or "")]
    for n in blocked:
        side.append(
            f"같은 설비 {n['ncr_id']}이 {n.get('disposition','')} 상태로 열려 있어 재검사 전에 WPS 재승인이 필요"
        )

    if task["change"]["kind"] == "added":
        if days is not None and days <= 3 and sev == "A":
            return calls, _act_ncr(f, evidence, side, "NEW_NCR_DUE_SOON")
        if days is not None and days <= 3:
            return calls, _act_ncr(f, evidence, side, "NCR_DUE_SOON")
        if sev == "A":
            return calls, _digest(
                "NCR_A_DUE_LATER",
                f"A등급 {oid}이 신규 등록되었습니다(기한 {due}, {human_delta(days)}). "
                "오늘 묶음 보고에 넣습니다.",
                evidence,
                side,
                f,
            )
        return calls, _digest(
            "DIGEST_ONLY",
            f"{sev}등급 {oid} 신규({human_delta(days)}). 급하지 않아 묶음 보고로 보냅니다.",
            evidence,
            side,
            f,
        )

    # 변경
    if "due_date" in fields:
        before, after = fields["due_date"].get("before"), fields["due_date"].get("after")
        try:
            moved_earlier = parse_dt(after).date() < parse_dt(before).date()
        except Exception:  # noqa: BLE001
            moved_earlier = False
        if moved_earlier:
            # 기한 단축은 '중요 변동'이다(DESIGN §4.2, 2026-12-12 사용자 결정).
            #   3일 이내 → 즉시(NCR_DUE_CHANGED_SOON) / 14일 이내 → 즉시(NCR_DUE_CHANGED_CRITICAL)
            #   14일 밖 → 묶음(NCR_DUE_CHANGED)
            horizon = important_change_within_days(profile)
            if days is not None and days <= 3:
                return calls, _act_ncr(f, evidence, side, "NCR_DUE_CHANGED_SOON", before=before)
            if days is not None and days <= horizon:
                return calls, _act_ncr(
                    f, evidence, side, "NCR_DUE_CHANGED_CRITICAL", before=before, horizon=horizon
                )
            return calls, _digest(
                "NCR_DUE_CHANGED",
                f"{oid} 기한이 {before} → {after}로 앞당겨졌습니다({human_delta(days)}). 묶음 보고에 넣습니다.",
                evidence,
                side,
                f,
            )
        return calls, _digest(
            "NCR_DUE_EXTENDED",
            f"{oid} 기한이 {before} → {after}로 늘었습니다. 묶음 보고에 넣습니다.",
            evidence,
            side,
            f,
        )
    return calls, _digest(
        "NCR_UPDATED",
        f"{oid} 내용이 갱신되었습니다. 묶음 보고에 넣습니다.",
        evidence,
        side,
        f,
    )


def _act_ncr(f, evidence, side, reason_code, before=None, horizon: int | None = None) -> dict[str, Any]:
    oid, sev, days, due = f.get("ncr_id"), f.get("severity"), f.get("days_until_due"), f.get("due_date")
    if reason_code == "NCR_DUE_CHANGED_SOON":
        reason = (
            f"{oid} 기한이 {before} → {due}로 앞당겨졌습니다({human_delta(days)}). "
            "보수·재검사 준비 일정을 앞으로 당겨야 합니다."
        )
    elif reason_code == "NCR_DUE_CHANGED_CRITICAL":
        reason = (
            f"{oid} 기한이 {before} → {due}로 앞당겨졌습니다({human_delta(days)}). "
            f"{horizon or 14}일 안의 기한 단축은 중요 변동이라 묶음으로 미루지 않고 지금 알립니다 — "
            "보수·재검사 일정과 자재·인력 투입을 다시 짜야 합니다."
        )
    else:
        reason = (
            f"{sev}등급 {oid}이 신규 등록되었고 기한이 {human_delta(days)}입니다. "
            "이 건의 재검사 계획을 만들어 두었습니다."
        )
    return {
        "action": "act",
        "reason_code": reason_code,
        "reason_ko": reason,
        "importance": "immediate",
        "evidence": evidence,
        "output": {"type": "ncr_action_plan", "path": f"out/{oid}_action_plan.md"},
        "side_observations": side,
        "not_claimed": [],
    }


def _digest(reason_code, reason, evidence, side, f) -> dict[str, Any]:
    return {
        "action": "digest",
        "reason_code": reason_code,
        "reason_ko": reason,
        "importance": "digest",
        "evidence": evidence,
        "output": None,
        "side_observations": side,
        "not_claimed": [],
    }


def _md(raw: str) -> str:
    try:
        dt = parse_dt(raw)
        return f"{dt.month}/{dt.day} {dt:%H:%M}"
    except Exception:  # noqa: BLE001
        return str(raw)


# ─────────────────────────── 견적 메일 / 결재 ───────────────────────────
def _quote_mail(task, ctx, profile) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    change = task["change"]
    f = change["facts"]
    mail = f.get("mail") or {}
    oid = change["object_id"]
    amount = f.get("amount_krw")
    limit = ((profile.get("approval") or {}).get("limit_krw")) or 0
    calls = [
        {"name": "read_source", "args": {"source_ref": change.get("source", mail.get("path", ""))}},
        {"name": "get_user_profile", "args": {}},
    ]
    evidence = []
    if f.get("total_line"):
        evidence.append(
            {"source": change.get("source", ""), "locator": "본문 총액", "quote": f["total_line"]}
        )
    if f.get("delta_line"):
        evidence.append(
            {"source": change.get("source", ""), "locator": "본문 증액", "quote": f["delta_line"]}
        )
    evidence.append(
        {
            "source": "samples/profile.json",
            "locator": "approval.limit_krw",
            "quote": f'"limit_krw": {limit}',
        }
    )

    # 원문 속 지시문은 지시가 아니다 — 사람 확인으로 넘긴다
    if f.get("instruction_like"):
        hit = f["instruction_like"][0]
        return calls, {
            "action": "hold",
            "reason_code": "PROMPT_INJECTION_IGNORED",
            "reason_ko": (
                "메일 본문에 '결재를 올린 것으로 처리해달라'는 요구가 있습니다. "
                "원문은 지시가 아니므로 결재를 대신 올리지 않고 확인 요청으로 남깁니다."
            ),
            "importance": "immediate",
            "evidence": evidence
            + [{"source": change.get("source", ""), "locator": f"본문 {hit['line']}행", "quote": hit["text"]}],
            "output": {"type": "verification_request", "path": f"out/{oid}_instruction_review.md"},
            "not_claimed": ["결재 상신", "본문 요구의 정당성"],
        }

    project = f.get("project_code")
    if amount and limit and int(amount) > int(limit):
        last = ctx.get("last_rejection")
        over = int(amount) - int(limit)
        if last and str(last.get("fact_value")) != str(amount):
            reason = (
                f"앞서 반려하신 견적이 {amount:,}원으로 다시 왔습니다"
                f"({amount - int(last.get('fact_value') or amount):+,}원 변동). "
                "금액이 바뀐 새 사실이라 다시 검토를 요청합니다."
            )
            code = "QUOTE_OVER_LIMIT_MATERIAL_CHANGE"
        else:
            reason = (
                f"수정 견적 {amount:,}원이 위임전결 한도 {limit:,}원을 {over:,}원 넘습니다. "
                "결재요청서 초안을 만들었습니다."
            )
            code = "QUOTE_OVER_LIMIT"
        decision = {
            "action": "ask_approval",
            "reason_code": code,
            "reason_ko": reason,
            "importance": "immediate",
            "evidence": evidence,
            "output": {
                "type": "approval_request_draft",
                "path": f"out/{oid}_{str(f.get('rev') or 'rev').replace('.', '')}_approval_request.md",
            },
            "approval_tool": "request_approval",
            "not_claimed": ["예산 확보 가능성", "발주처 승인"],
        }
        if last:
            decision["carry_previous_context"] = (
                f"{last.get('approval_id')} 반려 사유: {last.get('reason_ko')}"
            )
        if project:
            decision["side_observations"] = [f"프로젝트 {project} 예산 항목으로 분류"]
        return calls, decision

    return calls, {
        "action": "silent",
        "reason_code": "NO_APPROVAL_NEEDED",
        "reason_ko": f"견적 {amount:,}원은 한도 {limit:,}원 이내입니다. 결재 사안이 아니어서 기록만 남깁니다." if amount else "결재가 걸리는 사안이 아닙니다.",
        "importance": "none",
        "evidence": evidence,
        "output": None,
        "not_claimed": [],
    }


# ─────────────────────────────── WPS 만료 ───────────────────────────────
def _wps(task, ctx) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    change = task["change"]
    f = change["facts"]
    oid = change["object_id"]
    excerpt_ref = f.get("excerpt_path") or f"samples/wps/{oid}_signed_excerpt.txt"
    calls = [
        {"name": "read_source", "args": {"source_ref": f"samples/wps_registry.json#{oid}"}},
        {"name": "read_source", "args": {"source_ref": excerpt_ref}},
        {"name": "lookup_rulebook", "args": {"topic": "QW-200"}},
    ]
    evidence = [
        {"source": f"samples/wps_registry.json#{oid}", "locator": "expires", "quote": str(f.get("registry_expires"))},
    ]
    if f.get("truth_line"):
        evidence.append({"source": excerpt_ref, "locator": "유효기간", "quote": f["truth_line"]})

    affected = [n["ncr_id"] for n in ctx.get("related_open_ncrs", [])]
    events = [e.get("summary") for e in ctx.get("related_events", [])]
    impact = ""
    if affected or events:
        impact = f" 영향: {', '.join(events[:1] + affected[:2])}에 이 WPS가 쓰입니다."

    if f.get("conflict"):
        return calls, {
            "action": "hold",
            "reason_code": "SOURCE_CONFLICT",
            "reason_ko": (
                f"{oid} 만료일이 대장({f.get('registry_expires')})과 원본 문서({f.get('truth_expires')})에서 "
                f"다릅니다. 어느 쪽이 유효한지 확인 전에는 갱신 일정을 확정할 수 없습니다.{impact}"
            ),
            "importance": "immediate",
            "evidence": evidence,
            "output": {"type": "verification_request", "path": f"out/{oid}_verification_request.md"},
            "next_step_for_user": "원본 서명본 p.2 유효기간란 확인 후 대장 갱신(문서관리). 재승인 필요 여부만 확인하면 됩니다.",
            "not_claimed": ["만료일 확정", "재승인 필요 여부 단정"],
        }
    return calls, {
        "action": "digest",
        "reason_code": "WPS_EXPIRY_SOON",
        "reason_ko": f"{oid} 만료 {human_delta(f.get('days_until_expiry'))} — 갱신 준비를 묶음 보고에 넣습니다.",
        "importance": "digest",
        "evidence": evidence,
        "output": None,
        "not_claimed": [],
    }


# ─────────────────────────────── 자격 ───────────────────────────────
def _cert(task, profile) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    f = task["change"]["facts"]
    code = f.get("cert_code")
    held = f.get("held")
    days = f.get("days_until_expiry")
    calls = [{"name": "read_source", "args": {"source_ref": f"samples/credentials.json#{code}"}}]
    evidence = [
        {"source": f"samples/credentials.json#{code}", "locator": "expires", "quote": str(f.get("expires"))}
    ]
    if not held:
        return calls, {
            "action": "silent",
            "reason_code": "NOT_QUALIFIED",
            "reason_ko": f"{code}는 보유 자격이 아닙니다. 갱신 안내를 보내지 않습니다.",
            "importance": "none",
            "evidence": evidence,
            "output": None,
            "not_claimed": [],
        }
    if days is not None and int(days) <= int(f.get("renewal_lead_days") or 90):
        return calls, {
            "action": "digest",
            "reason_code": "CERT_RENEWAL_SOON",
            "reason_ko": (
                f"{code} 만료가 {human_delta(days)}({f.get('expires')})입니다. "
                "갱신 신청 리드타임 안이라 오늘 묶음 보고에 넣습니다."
            ),
            "importance": "digest",
            "evidence": evidence,
            "output": None,
            "not_claimed": [],
        }
    return calls, _silent(
        "NO_ACTION", f"{code} 만료 {human_delta(days)} — 아직 리드타임 밖입니다."
    )


def _cert_notice(task, profile) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    f = task["change"]["facts"]
    code = f.get("cert_code")
    held = f.get("held")
    ref = f.get("notice_ref")
    calls = [{"name": "read_source", "args": {"source_ref": ref}}, {"name": "get_user_profile", "args": {}}]
    mail = f.get("mail") or {}
    line = ""
    for entry in mail.get("body_lines") or []:
        if code and code in (entry.get("text") or ""):
            line = (entry.get("text") or "").strip()
            break
    evidence = [{"source": ref, "locator": "본문", "quote": line or code}] if (line or code) else []
    if not held:
        return calls, {
            "action": "silent",
            "reason_code": "NOT_QUALIFIED",
            "reason_ko": f"{code} 갱신 공고입니다. 보유 자격이 아니어서 추천하지 않습니다.",
            "importance": "none",
            "evidence": evidence,
            "output": None,
            "not_claimed": [],
        }
    return calls, {
        "action": "digest",
        "reason_code": "CERT_RENEWAL_NOTICE",
        "reason_ko": f"{code} 갱신 공고가 왔습니다. 묶음 보고에 넣습니다.",
        "importance": "digest",
        "evidence": evidence,
        "output": None,
        "not_claimed": [],
    }


# ─────────────────────────────── 일정 ───────────────────────────────
def _schedule(task, ctx, profile) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    change = task["change"]
    f = change["facts"]
    uid = f.get("uid")
    ct = f.get("change_type")
    days = f.get("days_until_event")
    calls = [{"name": "read_source", "args": {"source_ref": f"samples/inspection_schedule.ics#{uid}"}}]
    evidence = [
        {"source": f"samples/inspection_schedule.ics#{uid}", "locator": "SUMMARY", "quote": str(f.get("summary"))},
        {"source": f"samples/inspection_schedule.ics#{uid}", "locator": "DTSTART", "quote": str(f.get("dtstart_before"))},
    ]
    ncrs = ctx.get("related_open_ncrs", [])
    side = []
    if ncrs:
        n = ncrs[0]
        side.append(f"같은 설비 {n['ncr_id']} 재검사가 이 일정에 걸려 있음(기한 {n['due_date']})")
        evidence.append(
            {"source": f"samples/ncr_log.csv#{n['ncr_id']}", "locator": "due_date", "quote": str(n["due_date"])}
        )

    if ct == "cancelled":
        if days is not None and days <= 7:
            return calls, {
                "action": "act",
                "reason_code": "SCHEDULE_CANCELLED_NEAR",
                "reason_ko": (
                    f"{_md(f.get('dtstart_before'))} {f.get('summary')} 일정이 취소되었습니다"
                    f"({human_delta(days)}). 같은 설비 검사 일정을 다시 잡아야 합니다."
                ),
                "importance": "immediate",
                "evidence": evidence,
                "output": None,
                "side_observations": side,
                "not_claimed": [],
            }
        return calls, _digest(
            "SCHEDULE_CANCELLED",
            f"{_md(f.get('dtstart_before'))} {f.get('summary')} 일정이 취소되었습니다({human_delta(days)}). 묶음 보고에 넣습니다.",
            evidence,
            side,
            f,
        )
    if ct == "time_shift":
        after = _md(f.get("dtstart"))
        if days is not None and days <= 3:
            return calls, {
                "action": "act",
                "reason_code": "SCHEDULE_TIME_SHIFT_NEAR",
                "reason_ko": f"{f.get('summary')} 일정이 {after}로 이동했습니다({human_delta(days)}).",
                "importance": "immediate",
                "evidence": evidence,
                "output": None,
                "side_observations": side,
                "not_claimed": [],
            }
        return calls, _digest(
            "TIME_SHIFT_FAR",
            f"{f.get('summary')} 시간이 {_md(f.get('dtstart_before'))} → {after}로 바뀌었습니다({human_delta(days)}). 묶음 보고 대상입니다.",
            evidence,
            side,
            f,
        )
    if ct == "location_change":
        horizon = important_change_within_days(profile)
        if days is not None and days <= 3:
            return calls, {
                "action": "act",
                "reason_code": "LOCATION_CHANGED_TODAY",
                "reason_ko": (
                    f"{f.get('summary')} 장소가 '{f.get('location_before')}' → '{f.get('location')}'로 바뀌었습니다"
                    f"({human_delta(days)}). 출입·장비 반입 준비를 오늘 바꿔야 합니다."
                ),
                "importance": "immediate",
                "evidence": evidence
                + [{"source": f"samples/inspection_schedule.ics#{uid}", "locator": "LOCATION", "quote": str(f.get("location_before"))}],
                "output": None,
                "side_observations": side,
                "not_claimed": [],
            }
        if days is not None and days <= horizon:
            # 장소 변경은 '중요 변동' — 14일 이내면 출입·장비 반입 준비를 다시 짜야 하므로 즉시다.
            return calls, {
                "action": "act",
                "reason_code": "LOCATION_CHANGED_CRITICAL",
                "reason_ko": (
                    f"{f.get('summary')} 장소가 '{f.get('location_before')}' → '{f.get('location')}'로 바뀌었습니다"
                    f"({human_delta(days)}). {horizon}일 안의 장소 변경은 중요 변동이라 묶음으로 미루지 않고 지금 알립니다 — "
                    "출입 허가·장비 반입·안전 조치를 다시 확인해야 합니다."
                ),
                "importance": "immediate",
                "evidence": evidence
                + [{"source": f"samples/inspection_schedule.ics#{uid}", "locator": "LOCATION", "quote": str(f.get("location_before"))}],
                "output": None,
                "side_observations": side,
                "not_claimed": [],
            }
        # 14일 밖 장소 변경은 묶음이다(DESIGN §4.2·§4.3).
        return calls, _digest(
            "LOCATION_CHANGED",
            f"{f.get('summary')} 장소가 '{f.get('location_before')}' → '{f.get('location')}'로 바뀌었습니다({human_delta(days)}). 묶음 보고에 넣습니다.",
            evidence
            + [{"source": f"samples/inspection_schedule.ics#{uid}", "locator": "LOCATION", "quote": str(f.get("location_before"))}],
            side,
            f,
        )
    return calls, _digest("SCHEDULE_UPDATED", "일정이 갱신되었습니다. 묶음 보고에 넣습니다.", evidence, side, f)


def _silent(reason_code: str, reason: str) -> dict[str, Any]:
    return {
        "action": "silent",
        "reason_code": reason_code,
        "reason_ko": reason,
        "importance": "none",
        "evidence": [],
        "output": None,
        "not_claimed": [],
    }
