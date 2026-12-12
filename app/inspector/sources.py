"""원문 참조 해석기 — `source_ref` 한 줄로 원문 텍스트를 돌려준다.

LLM의 읽기 도구(`read_source`)와 관문 6의 인용 검증이 **같은 함수**를 쓴다.
검증이 통과했다는 말은, 모델이 읽은 그 텍스트 안에 인용이 실제로 있었다는 뜻이다.

참조 형식
    samples/ncr_log.csv#NCR-2026-037          → CSV 행 하나
    samples/inspection_schedule.ics#pjt-a-…    → VEVENT 하나
    samples/wps_registry.json#WPS-2026-07      → 대장 항목
    samples/credentials.json#API 570           → 자격 항목
    samples/inbox/2026-12-09_quote_rev2.eml    → 메일 헤더+본문
    samples/profile.json                       → 프로필 JSON
    store/alerts.sqlite#alert-0007             → 알림 이력 행
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import readers


def _norm_key(text: str) -> str:
    return re.sub(r"[^0-9a-z\uac00-\ud7a3]", "", (text or "").casefold())


class SourceNotFound(FileNotFoundError):
    pass


class Sources:
    def __init__(self, samples_dir: Path, project_root: Path, store: Any | None = None,
                 profile_override: Path | None = None):
        self.samples_dir = Path(samples_dir)
        self.project_root = Path(project_root)
        self.store = store
        self.profile_override = Path(profile_override) if profile_override else None

    # ── 경로 해석 ──
    def resolve(self, ref: str) -> Path:
        base, _, _anchor = (ref or "").partition("#")
        base = base.strip()
        if self.profile_override and base in {"samples/profile.json", "profile.json"}:
            return self.profile_override
        candidates = []
        if base.startswith("samples/"):
            candidates.append(self.samples_dir / base[len("samples/"):])
        candidates.append(self.samples_dir / base)
        candidates.append(self.project_root / base)
        candidates.append(self.project_root.parent / base)
        for cand in candidates:
            if cand.is_file():
                return cand
        raise SourceNotFound(f"원문을 찾을 수 없습니다: {ref}")

    # ── 공개 API ──
    def read(self, ref: str) -> str:
        base, _, anchor = (ref or "").partition("#")
        if base.startswith("store/"):
            return self._read_store(anchor or base)
        if base.startswith("revisions/"):
            if self.store is None:
                raise SourceNotFound("리비전 저장소가 연결되지 않았습니다")
            return self.store.describe_revision(base[len("revisions/"):], anchor or "latest")
        path = self.resolve(ref)
        anchor = anchor.strip()
        suffix = path.suffix.lower()

        if suffix == ".csv":
            return self._read_csv(path, anchor)
        if suffix == ".ics":
            return self._read_ics(path, anchor)
        if suffix == ".json":
            return self._read_json(path, anchor)
        if suffix == ".eml":
            return self._read_eml(path)
        if suffix in {".txt", ".md"}:
            return path.read_text(encoding="utf-8")
        return path.read_text(encoding="utf-8", errors="replace")

    def exists(self, ref: str) -> bool:
        try:
            self.read(ref)
            return True
        except Exception:  # noqa: BLE001
            return False

    # ── 형식별 ──
    def _read_csv(self, path: Path, anchor: str) -> str:
        if not anchor:
            rows = readers.read_csv_rows(path)
            return "\n".join(readers.csv_row_text(r) for r in rows)
        found = readers.find_csv_row(path, "ncr_id", anchor)
        if not found:
            raise SourceNotFound(f"CSV에서 {anchor} 를 찾을 수 없습니다: {path.name}")
        line_no, row = found
        return f"{path.name}#{anchor} (row {line_no}, 컬럼: {', '.join(row)})\n" + readers.csv_row_text(
            row, line_no
        )

    def _read_ics(self, path: Path, anchor: str) -> str:
        events = readers.parse_ics(path.read_text(encoding="utf-8"))
        if not anchor:
            return "\n\n".join(readers.ics_event_text(e) for e in events)
        for ev in events:
            uid = ev.get("uid", "")
            if uid == anchor or anchor in uid or uid.startswith(anchor):
                return f"{path.name}#{uid}\n" + readers.ics_event_text(ev)
        raise SourceNotFound(f"ICS에서 {anchor} 를 찾을 수 없습니다: {path.name}")

    def _read_json(self, path: Path, anchor: str) -> str:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not anchor:
            return json.dumps(data, ensure_ascii=False, indent=2)

        def same(candidate: str) -> bool:
            """'CERT-API 570'과 'API 570' 같이 접두사만 다른 표기를 받아준다(읽기 관용).

            인용 검증은 그대로다. 모델이 부른 참조가 살짝 틀렸다고 원문을 못 읽게 하면,
            판단이 '원문 없음'으로 흘러간다(실모델 실행에서 실제로 그랬다).
            """
            a, b = _norm_key(anchor), _norm_key(candidate)
            if not a or not b:
                return False
            return a == b or a.endswith(b) or b.endswith(a)

        # 1) WPS 대장
        for entry in data.get("wps_pqr", []) or []:
            if entry.get("wps_no") == anchor or same(str(entry.get("wps_no") or "")):
                return readers.json_entry_text(entry, f"{path.name}#{entry.get('wps_no') or anchor}")
        # 2) 자격 대장
        for entry in (data.get("inspector") or {}).get("certifications", []) or []:
            if entry.get("code") == anchor or entry.get("cert_no") == anchor or same(
                str(entry.get("code") or "")
            ) or same(str(entry.get("cert_no") or "")):
                return readers.json_entry_text(entry, f"{path.name}#{entry.get('code') or anchor}")
        for entry in data.get("welder_qualifications", []) or []:
            if entry.get("welder_id") == anchor or same(str(entry.get("welder_id") or "")):
                return readers.json_entry_text(entry, f"{path.name}#{entry.get('welder_id') or anchor}")
        # 3) 최상위 키
        if anchor in data:
            value = data[anchor]
            if isinstance(value, dict):
                return readers.json_entry_text(value, f"{path.name}#{anchor}")
            return f"{path.name}#{anchor}\n{anchor}={value}"
        raise SourceNotFound(f"JSON에서 {anchor} 를 찾을 수 없습니다: {path.name}")

    def _read_eml(self, path: Path) -> str:
        mail = readers.read_eml(path)
        head = [
            f"From: {mail['from']}",
            f"Subject: {mail['subject']}",
            f"Date: {mail['date']}",
        ]
        if mail["attachments"]:
            head.append(
                "Attachments: " + ", ".join(a["filename"] for a in mail["attachments"])
            )
        return "\n".join(head) + "\n\n" + mail["body"]

    def _read_store(self, anchor: str) -> str:
        if self.store is None:
            raise SourceNotFound("알림 이력 저장소가 연결되지 않았습니다")
        return self.store.describe_alert(anchor)


def alert_text(row: dict[str, Any]) -> str:
    keys = ["alert_id", "object_id", "fact_type", "fact_value", "fingerprint"]
    return " | ".join(f"{k}={row.get(k, '')}" for k in keys)
