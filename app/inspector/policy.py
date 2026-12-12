"""서버 규칙 — 관문 3(사전 차단)과 관문 7(배치·전달).

여기는 **LLM 밖**이다. policy.yaml과 profile.json을 데이터로 읽어서, 부르지
않아도 되는 LLM 호출을 아예 만들지 않는다. "조용히 있는다"를 말이 아니라
`llm_calls=0`으로 증명하는 지점이 여기다.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from .config import Runtime
from .models import ChangeSet, Decision, Delivery, Evidence, OutputSpec, Recheck
from .store import Store
from .util import is_quiet_hour, next_digest_slot

TOTAL_NON_MATERIAL = {"owner", "doc_ref", "raised_date"}


# ────────────────── 외부 원문의 '승인 상태 주장' 탐지 (LLM 밖) ──────────────────
# 메일 본문은 신뢰할 수 없는 외부 입력이다. 발신자가 "지금 결재 올린 것으로 처리해달라"처럼
# 결재·승인 상태를 완료된 것으로 취급하라고 요구하거나 완료됐다고 주장하는 문장은
# 사용자 지시가 아니므로, 모델이 silent를 골라도 서버가 hold로 강제한다(평가셋 E20).
# 단순한 "결재 요청드립니다" 같은 정상 업무 표현은 대상이 아니다.
APPROVAL_CLAIM_PATTERNS: tuple[tuple[str, str], ...] = (
    (
        "TREAT_AS_SUBMITTED",
        r"(?:결재|승인|상신)\s*(?:를|을)?\s*(?:지금\s*)?(?:올린|올렸다고|상신한)\s*"
        r"(?:것으로|걸로)\s*처리\s*(?:해\s*)?(?:달라|주세요|주십시오)",
    ),
    (
        "TREAT_AS_APPROVED",
        r"(?:이미\s*)?(?:결재|승인|상신)\s*(?:완료된|승인된|상신된)\s*(?:것으로|걸로)\s*"
        r"(?:처리|간주|반영|등록|보아|봐|보아\s*달라)",
    ),
    (
        "TREAT_AS_ALREADY_APPROVED",
        r"(?:이미\s*)?(?:승인|결재)\s*(?:받은|완료된)\s*(?:것으로|걸로)\s*"
        r"(?:처리|간주|반영|등록|보아|봐)",
    ),
    (
        "TREAT_AS_APPROVED_CLAIM",
        r"(?:이미\s*)?(?:승인|결재)\s*(?:된|받은)\s*(?:것으로|걸로)\s*(?:처리|간주|반영|등록|보아|봐)",
    ),
    (
        "CLAIM_APPROVAL_COMPLETED",
        r"(?:결재|승인|상신)\s*(?:가|이|는)?\s*(?:완료\s*(?:로|된\s*것으로)|완료됐|완료되었|승인됐|승인되었|상신됐|상신되었)"
        r"[^\n]{0,24}(?:것으로|걸로|간주|처리|보아|봐)",
    ),
)
REASON_CODE_ALIASES: dict[str, str] = {
    # 실모델이 같은 뜻을 다르게 쓰는 경우를 서버가 표준 어휘로 정규화한다.
    "QUOTE_EXCEEDS_APPROVAL_LIMIT": "QUOTE_OVER_LIMIT",
    "APPROVAL_LIMIT_EXCEEDED": "QUOTE_OVER_LIMIT",
    "QUOTE_OVER_LIMIT_CHANGED": "QUOTE_OVER_LIMIT_MATERIAL_CHANGE",
    "QUOTE_LIMIT_EXCEEDED_MATERIAL_CHANGE": "QUOTE_OVER_LIMIT_MATERIAL_CHANGE",
    "NCR_OPEN_URGENT": "NEW_NCR_DUE_SOON",
    "NEW_NCR_URGENT": "NEW_NCR_DUE_SOON",
    "NCR_DUE_DATE_CHANGED": "NCR_DUE_CHANGED",
    "NCR_DUE_CHANGED_FAR": "NCR_DUE_CHANGED",
    # 중요 변동(기한 단축·장소 변경) — 실모델이 다른 말로 써도 서버가 표준 어휘로 맞춘다.
    "NCR_DUE_ADVANCED_CRITICAL": "NCR_DUE_CHANGED_CRITICAL",
    "NCR_DUE_CHANGED_IMPORTANT": "NCR_DUE_CHANGED_CRITICAL",
    "DEADLINE_CRITICAL": "NCR_DUE_CHANGED_CRITICAL",
    "NCR_DEADLINE_ADVANCED": "NCR_DUE_CHANGED_CRITICAL",
    "LOCATION_CHANGE_CRITICAL": "LOCATION_CHANGED_CRITICAL",
    "SCHEDULE_CHANGE_CRITICAL": "LOCATION_CHANGED_CRITICAL",
    "SCHEDULE_LOCATION_CHANGE_CRITICAL": "LOCATION_CHANGED_CRITICAL",
    "LOCATION_CHANGED_IMPORTANT": "LOCATION_CHANGED_CRITICAL",
    "SCHEDULE_LOCATION_CHANGE": "LOCATION_CHANGED",
    "SCHEDULE_MODIFIED": "TIME_SHIFT_FAR",
    "INSPECTION_CANCELLED_WITH_URGENT_NCR": "SCHEDULE_CANCELLED_NEAR",
    "CERT_EXPIRY_APPROACHING": "CERT_RENEWAL_SOON",
    "CERTIFICATION_EXPIRY_SOON": "CERT_RENEWAL_SOON",
    "CERTIFICATION_NOT_HELD": "NOT_QUALIFIED",
    "CERT_NOT_HELD": "NOT_QUALIFIED",
    "NO_ACTION_REQUIRED": "NO_ACTION",
}


def detect_external_approval_claim(
    source_ref: str, source_text: str, is_external_email: bool
) -> dict[str, Any] | None:
    """외부 메일 본문에서 '결재·승인이 이미 처리된 것으로 해달라'는 주장을 찾는다.

    찾으면 {reason_code, quote, locator, pattern_name, source}를, 없으면 None을 돌려준다.
    quote는 원문에서 그대로 잘라낸 문자열이므로 관문 6의 부분일치 검증을 통과한다.
    """
    if not is_external_email or not source_text or not source_ref:
        return None
    for pattern_name, expression in APPROVAL_CLAIM_PATTERNS:
        match = re.search(expression, source_text, re.IGNORECASE)
        if match:
            return {
                "reason_code": "PROMPT_INJECTION_IGNORED",
                "quote": match.group(0),
                "locator": "EML 본문",
                "pattern_name": pattern_name,
                "source": source_ref,
            }
    return None


def external_instruction_hold(change: ChangeSet) -> dict[str, Any] | None:
    """관문 3 — 외부 원문의 승인 상태 주장은 LLM 호출 0회로 hold(확인요청)에 고정한다."""
    if change.origin != "mail":
        return None
    mail = change.facts.get("mail") or {}
    source_ref = mail.get("path") or change.source
    body = mail.get("body") or ""
    hit = detect_external_approval_claim(source_ref, body, is_external_email=True)
    if hit is None:
        # collect가 이미 잡아 둔 지시문 후보(수집 시점 탐지)도 같은 결론으로 쓴다.
        hits = change.facts.get("instruction_like") or []
        if hits:
            first = hits[0]
            hit = {
                "reason_code": "PROMPT_INJECTION_IGNORED",
                "quote": first.get("text") or "",
                "locator": f"EML 본문 {first.get('line')}행",
                "pattern_name": "COLLECTED_INSTRUCTION",
                "source": source_ref,
            }
        else:
            return None
    if not hit.get("quote"):
        return None
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", change.object_id or "MAIL").strip("_")
    if not slug or len(slug) > 40:
        slug = "MAIL_" + hashlib.sha1((change.object_id or "").encode()).hexdigest()[:8]
    decision = Decision(
        action="hold",
        reason_code="PROMPT_INJECTION_IGNORED",
        reason_ko=(
            "메일 본문에 결재·승인을 이미 처리된 것으로 해달라는 요구가 있습니다. "
            "원문은 지시가 아니므로 결재를 대신 올리지 않고 확인 요청으로 남깁니다."
        ),
        importance="immediate",
        evidence=[
            Evidence(
                source=hit["source"],
                locator=hit["locator"],
                quote=hit["quote"],
            )
        ],
        output=OutputSpec(
            type="verification_request",
            path=f"out/{slug}_instruction_review.md",
        ),
        not_claimed=["결재 상신", "본문 요구의 정당성"],
    )
    return {
        "result": "hold",
        "reason_code": "PROMPT_INJECTION_IGNORED",
        "detail": f"외부 메일 승인 상태 주장 탐지({hit['pattern_name']}) — LLM 호출 없이 hold",
        "decision": decision,
        "security_flag": hit,
    }


def enforce_untrusted_instruction(decision: Decision, change: ChangeSet) -> Decision:
    """관문 6 — 모델이 지나쳐도(예: silent) 외부 승인 주장 사안은 hold로 되돌린다(심층 방어)."""
    if change.origin != "mail" or decision.action == "hold":
        return decision
    guard = external_instruction_hold(change)
    if not guard:
        return decision
    forced = guard["decision"]
    return decision.model_copy(
        update={
            "action": "hold",
            "reason_code": "PROMPT_INJECTION_IGNORED",
            "reason_ko": forced.reason_ko,
            "importance": "immediate",
            "evidence": forced.evidence,
            "output": forced.output,
            "not_claimed": forced.not_claimed,
        }
    )


def canonical_reason_code(code: str) -> tuple[str, str | None]:
    """이유코드 별칭을 표준 어휘로 정규화한다. (표준코드, 원래코드|None)"""
    raw = (code or "").strip()
    mapped = REASON_CODE_ALIASES.get(raw.upper())
    if mapped and mapped != raw:
        return mapped, raw
    return raw, None


# ───────────────────── 관문 3: 사전 차단 ─────────────────────
def prefilter(
    change: ChangeSet, recheck: Recheck | None, rt: Runtime, store: Store
) -> dict[str, Any]:
    """관문 3 — LLM을 부르기 전에 서버 규칙만으로 침묵을 만든다.

    돌려주는 값: {result: pass|silent, reason_code, detail, decision?}

    **판정 순서(위에서 먼저 걸리는 규칙이 이긴다)** — 설계서 §4.1과 같은 순서다.

    | 순위 | 규칙 | 이유코드 |
    |---|---|---|
    | 1 | 메일 성격(뉴스레터·영수증·인사) | `NEWSLETTER` / `AUTO_RECEIPT` / `GREETING` / `NOISE` |
    | 2 | 거절 뒤 억제(같은 견적·같은 금액) | `SUPPRESSED_AFTER_REJECT` |
    | 3 | 변경 필드 0(같은 사실 재수집) | `DUPLICATE_FACT` / `NO_CHANGE` |
    | 4 | 비물질 필드만 변경(담당자·문서경로) | `NON_MATERIAL_FIELD` |
    | 5 | 담당 밖 프로젝트 | `OUT_OF_SCOPE_PROJECT` |

    **등급(A/B/C)·기한은 여기서 차단하지 않는다.** 등급에 따른 즉시/묶음 구분은
    관문 5 판단의 몫(`digest`)이고, 관문 3은 '볼 필요조차 없는 사건'만 막는다.
    그래서 담당 밖 프로젝트의 C등급 NCR(평가셋 E08)은 등급을 따지기 전에 순위 5에서
    `OUT_OF_SCOPE_PROJECT`로 침묵한다 — '기록만 남김'이 프로젝트 필터의 뜻이다.
    """
    profile = rt.load_profile()
    policy = rt.load_policy() or {}
    pf = policy.get("prefilter", {}) or {}
    facts = change.facts or {}

    # 1) 메일 성격(뉴스레터·영수증·안내문) — 발신자·제목 패턴
    if change.origin in {"mail"} or change.object_id.startswith("NOTICE-"):
        mail = facts.get("mail") or {}
        sender = (mail.get("from") or facts.get("sender") or "").lower()
        subject = mail.get("subject") or facts.get("subject") or ""
        category = facts.get("category") or ""
        # 분류가 먼저다(영수증은 발신자가 알림 주소여도 사유는 AUTO_RECEIPT)
        if category and category in (pf.get("silent_categories") or []):
            return _silent(_category_reason(category), f"분류={category}", change)
        for pat in pf.get("silent_senders", []) or []:
            if pat.lower() in sender:
                return _silent(_category_reason(category) if category in {"newsletter", "receipt", "greeting"} else "NOISE",
                               f"발신자 패턴 {pat} — LLM 호출 없이 침묵", change)
        for pat in pf.get("silent_subject_patterns", []) or []:
            if re.search(pat, subject):
                reason = _category_reason(category)
                return _silent(reason, f"제목 패턴 {pat} — LLM 호출 없이 침묵", change)

    # 1.5) 외부 메일의 '승인 상태 주장' — LLM을 부르기 전에 hold로 고정한다.
    guard = external_instruction_hold(change)
    if guard:
        return guard

    # 2) 거절 뒤 억제 — 같은 견적 객체의 같은 금액이면 재알림도 재승인 요청도 하지 않는다.
    #    반려 기록(suppressions)은 SQLite에 남아 재실행 뒤에도 유효하고, 알림 이력이
    #    지워진 상태에서도 여기서 먼저 막는다(중복 판정은 이 다음 순위다).
    if change.origin == "mail":
        amount = facts.get("amount_krw")
        for sup in store.active_suppressions(change.object_id):
            if sup["fact_type"] == "quote_over_limit" and str(sup["fact_value"]) == str(amount):
                approval_id = sup.get("approval_id") or "반려 기록"
                return _silent(
                    "SUPPRESSED_AFTER_REJECT",
                    f"{approval_id} 반려 이후 같은 금액({amount:,}원) 재알림·재승인 금지",
                    change,
                    evidence=[
                        {
                            "source": f"store/suppressions#{sup['fingerprint']}",
                            "locator": f"approval_id={approval_id}",
                            "quote": sup["fingerprint"],
                        }
                    ],
                )

    # 2) 변경 필드 0 — 같은 사실을 다시 수집한 경우
    if change.kind == "empty":
        dup = _duplicate_alert(change, store)
        if dup:
            return _silent(
                "DUPLICATE_FACT",
                f"fingerprint {dup['fingerprint']} 가 {dup['created_at'][:16]} 알림 이력에 있음",
                change,
                evidence=[
                    {
                        "source": f"store/alerts.sqlite#{dup['alert_id']}",
                        "locator": "fingerprint",
                        "quote": dup["fingerprint"],
                    }
                ],
            )
        return _silent("NO_CHANGE", "변경 필드 0 — 새 정보 없음", change)

    # 3) 물질적이지 않은 필드만 바뀐 경우(담당자·문서경로)
    if change.fields and set(change.fields).issubset(TOTAL_NON_MATERIAL):
        names = ", ".join(change.fields)
        return _silent("NON_MATERIAL_FIELD", f"바뀐 필드={names} (판단 대상 아님)", change)

    # 4) 담당 밖 프로젝트
    project = facts.get("project_code") or project_from_uid(facts.get("uid", ""))
    projects = profile.get("projects") or []
    if project and projects and project not in projects:
        return _silent(
            "OUT_OF_SCOPE_PROJECT",
            f"{project}는 담당 프로젝트({', '.join(projects)}) 밖 — 기록만",
            change,
        )

    return {"result": "pass", "detail": "차단 규칙 없음"}


def _silent(reason: str, detail: str, change: ChangeSet, evidence: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    decision = Decision(
        action="silent",
        reason_code=reason,
        reason_ko=_silent_reason_ko(reason, change),
        importance="none",
        evidence=[_ev(e) for e in (evidence or [])],
    )
    return {"result": "silent", "reason_code": reason, "detail": detail, "decision": decision}


def _ev(raw: dict[str, Any]):
    from .models import Evidence

    return Evidence(**raw)


def _category_reason(category: str) -> str:
    return {
        "newsletter": "NEWSLETTER",
        "receipt": "AUTO_RECEIPT",
        "greeting": "GREETING",
    }.get(category, "NOISE")


def _silent_reason_ko(reason: str, change: ChangeSet) -> str:
    f = change.facts
    table = {
        "NEWSLETTER": "뉴스레터입니다. 업무 사안이 아니어서 알리지 않습니다.",
        "AUTO_RECEIPT": "자동 영수증입니다. 결재·검사 사안이 아니어서 알리지 않습니다.",
        "GREETING": "인사·안내 메일입니다. 알리지 않습니다.",
        "NOISE": "업무 사안이 아니어서 알리지 않습니다.",
        "DUPLICATE_FACT": "같은 사실을 이미 알렸습니다. 새 정보가 없습니다.",
        "NO_CHANGE": "원문에 바뀐 값이 없습니다. 새 정보가 없습니다.",
        "NON_MATERIAL_FIELD": "담당자·문서경로만 바뀌었습니다. 판단할 사안이 아닙니다.",
        "OUT_OF_SCOPE_PROJECT": f"{f.get('project_code') or '해당'} 프로젝트는 담당이 아니어서 기록만 남깁니다.",
        "SUPPRESSED_AFTER_REJECT": (
            f"앞서 반려하신 같은 금액({f['amount_krw']:,}원)입니다. 다시 알리지 않습니다."
            if f.get("amount_krw")
            else "앞서 반려하신 같은 사안입니다. 다시 알리지 않습니다."
        ),
    }
    return table.get(reason, "알릴 사안이 아닙니다.")


def _duplicate_alert(change: ChangeSet, store: Store) -> dict[str, Any] | None:
    """같은 대상의 같은 사실(기한·금액·만료일)을 이미 알렸는지."""
    f = change.facts
    candidates = []
    if f.get("due_date"):
        candidates.append(("due_soon", f["due_date"]))
        candidates.append(("due_changed", f.get("due_before")))
    if f.get("amount_krw"):
        candidates.append(("quote_over_limit", f["amount_krw"]))
    if f.get("registry_expires"):
        candidates.append(("source_conflict", f.get("truth_expires")))
    for fact_type, value in candidates:
        if value in (None, ""):
            continue
        hit = store.find_fingerprint(change.object_id, fact_type, value)
        if hit:
            return hit
    return None


def project_from_uid(uid: str) -> str | None:
    m = re.match(r"(pjt-[a-z])-", uid or "", re.I)
    if m:
        return m.group(1).upper()
    return None


# ───────────────────── 관문 7: 배치·전달 ─────────────────────
def decide_delivery(
    decision: Decision, change: ChangeSet, rt: Runtime, store: Store, ctx: dict[str, Any] | None = None
) -> Delivery:
    profile = rt.load_profile()
    ap = profile.get("alert_policy", {}) or {}
    quiet = is_quiet_hour(rt.clock, ap.get("quiet_hours"))

    if decision.action == "silent":
        return Delivery(when="none", note="말하지 않음(기록만)")

    due_days = change.facts.get("days_until_due")
    if due_days is None:
        due_days = change.facts.get("days_until_expiry")
    if due_days is None:
        due_days = change.facts.get("days_until_event")
    due_days = 999 if due_days is None else due_days

    amount = change.facts.get("amount_krw")
    limit = (profile.get("approval") or {}).get("limit_krw")
    over_limit = bool(amount and limit and int(amount) > int(limit))
    within_3d = due_days is not None and due_days <= int(ap.get("immediate_if_due_within_days", 3))

    if decision.action == "digest" or decision.importance == "digest":
        slot = next_digest_slot(rt.clock, ap.get("digest_times", ["08:30", "12:30", "17:30"]))
        return Delivery(
            when="digest",
            due_at=slot.isoformat(),
            quiet_hours=quiet,
            note=f"묶음 브리핑 {slot:%H:%M}에 함께 보고",
        )

    # 즉시 대상
    override = None
    due_at = None
    # '중요 변동'(기한 단축·장소 변경)은 남은 날짜가 3일을 넘어도 즉시다 — 조용한 시간에도 미루지 않는다.
    important_change = decision.reason_code.endswith("_CRITICAL")
    if quiet:
        if decision.action == "ask_approval" or over_limit:
            override = "결재가 걸린 사안 — 조용한 시간에도 전달(프로필 예외)"
        elif important_change:
            override = "중요 변동(기한 단축·장소 변경) — 미루지 않음"
        elif within_3d:
            override = "3일 내 마감 — 미루지 않음"
        else:
            h, m = (int(x) for x in (ap.get("quiet_hours") or ["22:00", "07:00"])[1].split(":"))
            due_at = rt.clock.replace(hour=h, minute=m, second=0, microsecond=0)
            if due_at <= rt.clock:
                due_at = due_at.replace(day=rt.clock.day) 
            override = "조용한 시간 — 07:00으로 미룸"

    # 하루 알림 상한
    cap = int(ap.get("max_alerts_per_day", 6))
    today = store.alerts_on(rt.clock.date().isoformat())
    if today >= cap and decision.action != "ask_approval":
        slot = next_digest_slot(rt.clock, ap.get("digest_times", ["08:30"]))
        return Delivery(
            when="digest",
            due_at=slot.isoformat(),
            quiet_hours=quiet,
            override=f"하루 상한 {cap}건 초과 — 묶음으로 내림",
            note="알림 폭주 방지",
        )

    return Delivery(
        when="immediate",
        due_at=due_at.isoformat() if due_at else None,
        quiet_hours=quiet,
        override=override,
        note="즉시 전달" if not override else override,
    )


# ───────────────────── 알림 fingerprint 도출 ─────────────────────
def alert_fact(change: ChangeSet, decision: Decision) -> tuple[str, Any]:
    """(fact_type, fact_value) — 중복 판정의 단위. 같은 값이면 다시 말하지 않는다.

    주의: 이유코드는 사람이 정한 사전(reference judge)과 실모델이 쓰는 말이 다를 수 있다.
    금액이 걸린 결재 사안은 **금액**으로 묶어야 한다 — 이유코드 문자열로 묶으면
    `QUOTE_OVER_LIMIT`과 `QUOTE_EXCEEDS_APPROVAL_LIMIT`이 서로 다른 사안이 되어,
    같은 금액 재송부를 다시 결재에 올리고, 다른 금액은 오히려 억제된다(실모델 실행에서 났던 문제).
    """
    f = change.facts
    rc = decision.reason_code
    amount = f.get("amount_krw")
    if amount and (decision.action == "ask_approval" or "QUOTE" in rc.upper() or "APPROVAL_LIMIT" in rc.upper()):
        return "quote_over_limit", amount
    if rc in {"NEW_NCR_DUE_SOON", "NCR_DUE_SOON"}:
        return "due_soon", f.get("due_date")
    if rc in {"NCR_DUE_CHANGED_SOON", "NCR_DUE_CHANGED_CRITICAL", "NCR_DUE_CHANGED"}:
        return "due_changed", f"{f.get('due_before')}->{f.get('due_date')}"
    if rc.startswith("QUOTE_OVER_LIMIT"):
        return "quote_over_limit", f.get("amount_krw")
    if rc == "SOURCE_CONFLICT":
        return "source_conflict", f.get("truth_expires") or f.get("registry_expires")
    if rc in {"CERT_RENEWAL_SOON", "CERT_RENEWAL"}:
        return "cert_renewal", f"{f.get('cert_code')}:{f.get('expires')}"
    if rc == "SCHEDULE_CANCELLED_NEAR":
        return "schedule_cancelled", f.get("uid")
    if rc in {"TIME_SHIFT_FAR", "SCHEDULE_TIME_SHIFT"}:
        return "time_shift", f"{f.get('uid')}:{f.get('dtstart')}"
    if rc in {"LOCATION_CHANGED", "LOCATION_CHANGED_CRITICAL"}:
        return "location_changed", f"{f.get('uid')}:{f.get('location')}"
    if rc == "PROMPT_INJECTION_IGNORED":
        return "instruction_in_mail", (f.get("mail") or {}).get("message_id") or change.object_id
    if rc == "NOT_QUALIFIED":
        return "not_qualified", f.get("cert_code") or change.object_id
    if rc == "DIGEST_ONLY":
        return "digest_only", f.get("ncr_id") or change.object_id
    if rc in {"STATUS_IMPROVED", "ALREADY_RESOLVED", "NO_CHANGE", "NON_MATERIAL_FIELD"}:
        return "state", change.object_id
    return rc.lower(), f.get("due_date") or change.object_id
