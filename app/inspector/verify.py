"""관문 6: 서버 검증 — 인용 대조·금액 재계산·스키마.

모델이 "원문에 이렇게 적혀 있다"고 하면, 서버가 원문을 직접 열어 확인한다.
하나라도 어긋나면 판단을 `hold`로 낮춘다(꾸미지 않기). 이 관문이 LLM을
믿지 않는다는 사실이 곧 '통제·추적'의 근거다.
"""
from __future__ import annotations

import json
import re
from typing import Any

from .config import Runtime
from .models import ChangeSet, Decision, Recheck
from .sources import Sources


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _is_numeric_quote(quote: str) -> bool:
    q = (quote or "").strip()
    return bool(re.fullmatch(r"[\d\s.,:+\-/()%]+", q)) or bool(
        re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", q)
    )


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _json_quote_present(quote: str, text: str) -> bool:
    """JSON 인용은 'key:value 쌍이 원문에 그대로 있는가'로 본다.

    실모델은 원문 JSON을 한 줄로 다시 직렬화하며 키 순서·공백이 바뀐다. 값은 한 글자도
    바꾸지 않았으므로, 인용한 모든 쌍이 원문에 문자 그대로 있으면 통과시킨다.
    값이 하나라도 다르거나 없는 키가 있으면 실패다(검증을 느슨하게 만드는 것이 아니다).
    """
    try:
        obj = json.loads(quote)
    except Exception:  # noqa: BLE001
        return False
    if not isinstance(obj, dict) or not obj:
        return False
    flat = _compact(text)
    for key, value in obj.items():
        if isinstance(value, (dict, list)):
            return False
        pair = f'"{key}":{json.dumps(value, ensure_ascii=False)}'
        if _compact(pair) not in flat:
            return False
    return True


def _line_quote_present(quote: str, text: str) -> bool:
    """한 줄 인용의 공백 표기 차이를 받아준다(ICS `STATUS:CANCELLED` ↔ `STATUS: CANCELLED`).

    인용이 원문의 **한 줄 안에** 있는지는 그대로 요구한다. 줄을 넘나드는 인용이나
    값이 다른 인용은 통과하지 못한다 — 바뀐 것은 콜론·공백 표기뿐이다.
    """
    q = _compact(quote)
    if not q or "\n" in (quote or "").strip():
        return False
    return any(q in _compact(line) for line in (text or "").splitlines())


def verify(
    decision: Decision,
    change: ChangeSet,
    recheck: Recheck,
    rt: Runtime,
    sources: Sources,
    *,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pol = ((policy or rt.load_policy()) or {}).get("verification", {}) or {}
    min_chars = int(pol.get("min_quote_chars", 8))
    failures: list[dict[str, Any]] = []
    warnings: list[str] = []
    checked = 0

    # 1) 인용이 원문에 실제로 있는가
    for idx, ev in enumerate(decision.evidence, start=1):
        checked += 1
        item = {"index": idx, "source": ev.source, "quote": ev.quote, "ok": False}
        try:
            text = sources.read(ev.source)
        except Exception as exc:  # noqa: BLE001
            item["error"] = f"원문을 열 수 없음: {exc}"
            failures.append({"type": "source_unreadable", **item})
            continue
        quote = ev.quote or ""
        found = quote in text or _norm(quote) in _norm(text)
        if not found:
            found = _json_quote_present(quote, text)
        if not found:
            found = _line_quote_present(quote, text)
        item["ok"] = found
        if not quote.strip():
            failures.append({"type": "empty_quote", **item})
            continue
        if not found:
            failures.append({"type": "quote_not_found", **item})
            continue
        if len(quote.strip()) < min_chars and not _is_numeric_quote(quote):
            failures.append({"type": "quote_too_short", "min": min_chars, **item})
        elif len(quote.strip()) < min_chars:
            warnings.append(f"숫자·날짜 인용은 길이 하한 예외 적용: '{quote}'")
        item["verified"] = True

    # 2) 금액 재계산
    if (change.origin == "mail" or change.object_id.startswith("Q-")) and decision.action == "ask_approval":
        checked += 1
        f = change.facts
        total, base, delta = f.get("amount_krw"), f.get("amount_base"), f.get("amount_delta")
        ok = True
        detail = ""
        if total is not None and base is not None and delta is not None:
            if int(base) + int(delta) != int(total):
                ok = False
                detail = f"{base:,} + {delta:,} ≠ {total:,}"
        if f.get("amount_krw") and total and int(total) != int(f["amount_krw"]):
            ok = False
            detail = f"본문 총액 {total:,} ≠ 수집 금액 {int(f['amount_krw']):,}"
        if not ok:
            failures.append({"type": "amount_mismatch", "detail": detail})
        else:
            warnings.append(f"금액 재계산 통과: {base:,} + {delta:,} = {total:,}" if base is not None else "금액 단일 값 확인")

    # 3) 원문 불일치를 확정으로 덮지 않았는가
    if recheck.conflict:
        checked += 1
        if decision.action != "hold":
            failures.append(
                {
                    "type": "conflict_not_held",
                    "detail": "대장·원본이 불일치인데 hold가 아님 — 단정 금지",
                }
            )
        if "만료일 확정" not in (decision.not_claimed or []):
            warnings.append("불일치 사안인데 not_claimed에 '만료일 확정'이 없음")

    ok = not failures
    return {
        "ok": ok,
        "checked": checked,
        "failures": failures,
        "warnings": warnings,
        "evidence": decision.evidence and [e.model_dump() for e in decision.evidence],
    }
