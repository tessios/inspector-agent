"""날짜·금액·문자열 유틸. 외부 라이브러리 없이 표준 라이브러리만 쓴다."""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")

# '중요 변동'(기한 단축·검사 장소 변경)을 즉시로 올리는 지평 — 2026-12-12 사용자 결정.
# 즉시 기준을 '3일 내 마감'으로만 두면 D-9의 기한 단축·장소 변경이 묶음으로 내려가는데,
# 현장에서는 그 9일이 보수·재검사 일정과 장비 반입·출입 준비를 다시 짜는 시간이라
# 묶음으로 미루면 늦다. 그래서 중요 변동은 14일(2주) 안이면 act로 올린다.
# 값은 프로필(alert_policy.important_change_within_days)에서 읽고, 없으면 이 기본값을 쓴다.
DEFAULT_IMPORTANT_CHANGE_WITHIN_DAYS = 14


def important_change_within_days(profile: dict[str, Any] | None) -> int:
    """중요 변동을 즉시로 올리는 지평(일). 프로필 값이 우선한다."""
    ap = (profile or {}).get("alert_policy") or {}
    raw = ap.get("important_change_within_days")
    try:
        return int(raw) if raw is not None else DEFAULT_IMPORTANT_CHANGE_WITHIN_DAYS
    except (TypeError, ValueError):
        return DEFAULT_IMPORTANT_CHANGE_WITHIN_DAYS


def parse_dt(value: str | datetime | None, default: datetime | None = None) -> datetime:
    """ISO8601 / ICS 기본형(20261211T090000) / 날짜만(2026-12-11)을 모두 받는다."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=KST)
    if not value:
        if default is None:
            raise ValueError("empty datetime")
        return default
    text = str(value).strip()
    m = re.fullmatch(r"(\d{8})T(\d{6})Z?", text)
    if m:
        d, t = m.group(1), m.group(2)
        return datetime(
            int(d[:4]), int(d[4:6]), int(d[6:8]),
            int(t[:2]), int(t[2:4]), int(t[4:6]), tzinfo=KST,
        )
    m = re.fullmatch(r"(\d{8})", text)
    if m:
        d = m.group(1)
        return datetime(int(d[:4]), int(d[4:6]), int(d[6:8]), tzinfo=KST)
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:  # 마지막 시도: 날짜만
        try:
            return datetime.fromisoformat(text[:10]).replace(tzinfo=KST)
        except ValueError:
            raise exc
    return dt if dt.tzinfo else dt.replace(tzinfo=KST)


def to_date(value: str | date | None) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return parse_dt(str(value)).date()


def days_until(value: str | date | None, clock: datetime) -> int | None:
    """달력일 기준 D-day (음수 = 이미 지남)."""
    d = to_date(value)
    if d is None:
        return None
    return (d - clock.date()).days


def money(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", str(text))
    return int(digits) if digits else None


def find_amounts(text: str) -> list[int]:
    return [int(re.sub(r"[^\d]", "", m)) for m in re.findall(r"[\d][\d,]{2,}\s*원", text)]


def sha1_short(*parts: object, n: int = 12) -> str:
    h = hashlib.sha1()
    for p in parts:
        h.update(str(p).encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()[:n]


def slug(text: str) -> str:
    out = re.sub(r"[^0-9A-Za-z가-힣_.-]+", "-", str(text)).strip("-")
    return out[:80] or "item"


def is_quiet_hour(clock: datetime, quiet: list[str] | None) -> bool:
    """조용한 시간(기본 22:00–07:00) 판정."""
    if not quiet or len(quiet) != 2:
        return False
    start_s, end_s = quiet
    cur = clock.hour * 60 + clock.minute
    sh, sm = (int(x) for x in start_s.split(":"))
    eh, em = (int(x) for x in end_s.split(":"))
    start, end = sh * 60 + sm, eh * 60 + em
    if start <= end:
        return start <= cur < end
    return cur >= start or cur < end


def human_delta(days: int | None) -> str:
    if days is None:
        return "기한 미상"
    if days < 0:
        return f"D+{abs(days)} (경과)"
    return f"D-{days}"


def next_digest_slot(clock: datetime, slots: list[str]) -> datetime:
    """다음 묶음 브리핑 시각."""
    for slot in slots:
        h, m = (int(x) for x in slot.split(":"))
        cand = clock.replace(hour=h, minute=m, second=0, microsecond=0)
        if cand > clock:
            return cand
    h, m = (int(x) for x in slots[0].split(":"))
    return (clock + timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)
