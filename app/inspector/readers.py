"""입력 4종 리더 — ICS · CSV · JSON · EML.

설계서 §2의 '실시간 연동 없이 로컬 재생'을 그대로 구현한다. 파서는 표준
라이브러리만 쓴다(재현 검증에 유리): `csv`, `json`, `email`, 수제 ICS 파서.
"""
from __future__ import annotations

import csv
import email
import io
import json
import re
from email import policy
from pathlib import Path
from typing import Any

from .util import parse_dt


# ─────────────────────────────── ICS ───────────────────────────────
def unescape_ics(text: str) -> str:
    return (
        text.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\;", ";")
        .replace("\\,", ",")
        .replace("\\\\", "\\")
    )


def parse_desc_pairs(desc: str) -> dict[str, str]:
    """DESCRIPTION의 `key=value;` 목록을 dict로. 값 안의 세미콜론은 이스케이프돼 있다."""
    pairs: dict[str, str] = {}
    for chunk in desc.split(";"):
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            pairs[k.strip()] = v.strip()
    return pairs


def parse_ics(text: str) -> list[dict[str, Any]]:
    """VEVENT 블록을 dict로. file_line은 원문 행 번호(추적용)."""
    lines = text.splitlines()
    events: list[dict[str, Any]] = []
    in_event = False
    cur: dict[str, Any] = {}
    for idx, raw in enumerate(lines, start=1):
        line = raw.rstrip("\r")
        if line == "BEGIN:VEVENT":
            in_event, cur = True, {"file_line": idx}
            continue
        if line == "END:VEVENT":
            in_event = False
            if cur:
                events.append(cur)
            cur = {}
            continue
        if not in_event or ":" not in line:
            continue
        name, value = line.split(":", 1)
        key = name.split(";")[0].upper()
        cur.setdefault("_raw", []).append(line)
        if key == "UID":
            cur["uid"] = value.strip()
        elif key == "DTSTART":
            cur["dtstart"] = parse_dt(value)
            cur["dtstart_raw"] = value
        elif key == "DTEND":
            cur["dtend"] = parse_dt(value)
        elif key == "SUMMARY":
            cur["summary"] = unescape_ics(value)
        elif key == "LOCATION":
            cur["location"] = unescape_ics(value)
        elif key == "DESCRIPTION":
            cur["description_raw"] = value
            cur["description"] = unescape_ics(value)
            cur["desc"] = parse_desc_pairs(unescape_ics(value))
        elif key == "STATUS":
            cur["status"] = value.strip()
        elif key == "SEQUENCE":
            cur["sequence"] = int(value.strip() or 0)
        elif key == "LAST-MODIFIED":
            cur["last_modified"] = value.strip()
    return events


def ics_event_text(event: dict[str, Any]) -> str:
    """원문 인용 검증용 텍스트 — 이벤트 하나를 iCalendar 표기 그대로.

    `STATUS:CONFIRMED`·`STATUS:CANCELLED`처럼 콜론 뒤에 공백을 두지 않는다(원문 파일과 같은 모양).
    이렇게 해야 취소 사건의 근거를 'STATUS:CANCELLED' 한 줄로 그대로 인용할 수 있다.
    """
    rows = [
        f"UID:{event.get('uid', '')}",
        f"DTSTART:{event.get('dtstart_raw', '')}",
        f"SUMMARY:{event.get('summary', '')}",
        f"LOCATION:{event.get('location', '')}",
        f"DESCRIPTION:{event.get('description', '')}",
        f"STATUS:{(event.get('status') or '').upper()}",
        f"SEQUENCE:{event.get('sequence', 0)}",
    ]
    for k, v in (event.get("desc") or {}).items():
        rows.append(f"  {k}={v}")
    return "\n".join(rows)


# ─────────────────────────────── CSV ───────────────────────────────
def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def find_csv_row(path: Path, column: str, value: str) -> tuple[int, dict[str, str]] | None:
    """1-based 파일 행 번호와 행 내용."""
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader, start=2):  # 1행은 헤더
            if (row.get(column) or "").strip() == value:
                return idx, dict(row)
    return None


def csv_row_text(row: dict[str, str], line_no: int | None = None) -> str:
    head = f"# row {line_no}" if line_no else "# row"
    body = " | ".join(f"{k}={v}" for k, v in row.items())
    return f"{head}\n{body}"


# ─────────────────────────────── JSON ───────────────────────────────
def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def json_entry_text(entry: dict[str, Any], title: str) -> str:
    return title + "\n" + json.dumps(entry, ensure_ascii=False, indent=2)


# ─────────────────────────────── EML ───────────────────────────────
def _file_line_map(raw: str) -> list[str]:
    return raw.splitlines()


def read_eml(path: Path) -> dict[str, Any]:
    """RFC822 메일을 헤더·본문·첨부로 나눈다. 본문 줄마다 원문 파일 행 번호를 남긴다.

    바이트로 파싱한다: 문자열로 파싱하면 payload가 raw-unicode-escape로 풀려
    한글이 `\\uac80` 같은 이스케이프로 남는다.
    """
    raw_bytes = path.read_bytes()
    raw = raw_bytes.decode("utf-8", errors="replace")
    msg = email.message_from_bytes(raw_bytes, policy=policy.default)

    body_parts: list[str] = []
    attachments: list[dict[str, Any]] = []
    for part in msg.walk():
        ctype = part.get_content_type()
        disp = (part.get("Content-Disposition") or "").lower()
        if part.is_multipart():
            continue
        if "attachment" in disp:
            payload = part.get_payload(decode=True) or b""
            attachments.append(
                {
                    "filename": part.get_filename() or "",
                    "content_type": ctype,
                    "bytes": len(payload),
                }
            )
            continue
        if ctype == "text/plain":
            try:
                body_parts.append(part.get_content())
            except Exception:  # noqa: BLE001 - 인코딩이 깨진 메일도 읽기는 계속한다
                body_parts.append(str(part.get_payload()))
    body = "\n".join(body_parts)

    # 본문 줄의 실제 파일 행 번호 계산(인용 locator용)
    file_lines = _file_line_map(raw)
    numbered: list[dict[str, Any]] = []
    cursor = 0
    for line in body.splitlines():
        found = -1
        for i in range(cursor, len(file_lines)):
            if file_lines[i].strip() == line.strip() and line.strip():
                found = i + 1
                cursor = i + 1
                break
        numbered.append({"line": found, "text": line})

    return {
        "path": str(path),
        "message_id": (msg.get("Message-ID") or "").strip(),
        "from": (msg.get("From") or "").strip(),
        "to": (msg.get("To") or "").strip(),
        "cc": (msg.get("Cc") or "").strip(),
        "subject": (msg.get("Subject") or "").strip(),
        "date": (msg.get("Date") or "").strip(),
        "body": body,
        "body_lines": numbered,
        "attachments": attachments,
        "has_attachment": bool(attachments),
    }


def eml_line_with(text: str, needle: str) -> str | None:
    """needle을 포함한 첫 줄의 원문 그대로 텍스트(앞뒤 공백 제거)."""
    for line in text.splitlines():
        if needle in line:
            return line.strip()
    return None


def project_code_in(text: str) -> str | None:
    m = re.search(r"\b(PJT-[A-Z])\b", text or "")
    return m.group(1) if m else None


def quote_fields(body: str) -> dict[str, Any]:
    """견적 메일 본문에서 금액 구조를 뽑는다(금액 재계산 검증의 입력)."""
    out: dict[str, Any] = {}
    m = re.search(r"총액\s*[:：]\s*([\d,]+)\s*원", body)
    if m:
        out["total"] = int(m.group(1).replace(",", ""))
        out["total_line"] = eml_line_with(body, m.group(0))
    m = re.search(r"견적번호\s*[:：]\s*([A-Z0-9-]+)\s*(?:\(\s*(Rev\.\s*\d+)\s*\))?", body)
    if m:
        out["quote_no"] = m.group(1)
        if m.group(2):
            out["rev"] = m.group(2).replace(" ", "")
    m = re.search(
        r"(Rev\.\s*\d+)\s*\(\s*([\d,]+)\s*원\s*\)\s*대비\s*([+\-]?)\s*([\d,]+)\s*원", body
    )
    if m:
        out["base_rev"] = m.group(1).replace(" ", "")
        out["base_amount"] = int(m.group(2).replace(",", ""))
        sign = -1 if m.group(3) == "-" else 1
        out["delta"] = sign * int(m.group(4).replace(",", ""))
        out["delta_line"] = eml_line_with(body, m.group(0))
    return out


def decode_pdf_stub(data: bytes) -> str:
    """샘플 첨부는 껍데기 PDF다. 원문 확인용으로 앞부분만 훑는다(내용 없으면 그대로 표기)."""
    try:
        text = data.decode("latin-1", errors="replace")
    except Exception:  # noqa: BLE001
        return ""
    return io.StringIO(text).read(200)
