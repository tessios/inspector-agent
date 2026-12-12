"""영속 저장소 — 리비전·알림 이력·승인/거절 기록·초안.

SQLite 한 파일에 모두 남긴다(설계서 §3의 `store/alerts.sqlite`). 승인·거절은
재실행 뒤에도 남아야 억제가 성립하므로 프로세스 메모리가 아니라 여기에 쓴다.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .sources import alert_text
from .util import slug

SCHEMA = """
CREATE TABLE IF NOT EXISTS revisions (
    rev_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    object_id   TEXT NOT NULL,
    source      TEXT NOT NULL,
    revision    INTEGER NOT NULL,
    snapshot    TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    origin      TEXT
);
CREATE INDEX IF NOT EXISTS idx_rev_object ON revisions(object_id, revision DESC);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id    TEXT PRIMARY KEY,
    object_id   TEXT NOT NULL,
    fact_type   TEXT NOT NULL,
    fact_value  TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    action      TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    importance  TEXT NOT NULL,
    channel     TEXT NOT NULL,
    when_slot   TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    payload     TEXT
);
CREATE INDEX IF NOT EXISTS idx_alert_fp ON alerts(fingerprint);
CREATE INDEX IF NOT EXISTS idx_alert_object ON alerts(object_id);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id  TEXT PRIMARY KEY,
    object_id    TEXT NOT NULL,
    action       TEXT NOT NULL,
    reason_ko    TEXT,
    draft_path   TEXT,
    fingerprint  TEXT,
    fact_type    TEXT,
    fact_value   TEXT,
    created_at   TEXT NOT NULL,
    actor        TEXT DEFAULT 'user'
);
CREATE INDEX IF NOT EXISTS idx_appr_object ON approvals(object_id);

CREATE TABLE IF NOT EXISTS suppressions (
    fingerprint TEXT PRIMARY KEY,
    object_id   TEXT NOT NULL,
    fact_type   TEXT NOT NULL,
    fact_value  TEXT NOT NULL,
    approval_id TEXT,
    reason      TEXT,
    created_at  TEXT NOT NULL,
    active      INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS drafts (
    draft_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL,
    object_id  TEXT NOT NULL,
    path       TEXT NOT NULL,
    chars      INTEGER,
    created_at TEXT NOT NULL
);
"""


def _looks_like_ics(snap: dict[str, Any]) -> bool:
    """수집본이 ICS 일정 스냅샷인가(uid·dtstart·sequence를 가진 dict)."""
    return isinstance(snap, dict) and {"uid", "dtstart", "sequence"} <= set(snap)


def _ics_lines(snap: dict[str, Any]) -> str:
    """ICS 스냅샷을 iCalendar 블록 모양으로 — 원문과 같은 표기로 인용할 수 있게."""
    rows = [f"UID:{snap.get('uid') or ''}"]
    if snap.get("summary"):
        rows.append(f"SUMMARY:{snap['summary']}")
    rows.append(f"DTSTART:{snap.get('dtstart') or ''}")
    if snap.get("location"):
        rows.append(f"LOCATION:{snap['location']}")
    rows.append(f"STATUS:{(snap.get('status') or 'CONFIRMED').upper()}")
    rows.append(f"SEQUENCE:{snap.get('sequence') or 0}")
    if snap.get("observed_at"):
        rows.append(f"X-INSPECTOR-OBSERVED:{snap['observed_at']}")
    return "\n".join(rows)


class Store:
    def __init__(self, path: Path, out_dir: Path, clock: datetime):
        self.path = Path(path)
        self.out_dir = Path(out_dir)
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._init()

    # ───────────── 기본 ─────────────
    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    def _now(self) -> str:
        return self.clock.isoformat()

    # ───────────── 리비전 ─────────────
    def save_revision(
        self, object_id: str, source: str, snapshot: dict[str, Any], *, origin: str = ""
    ) -> tuple[int, dict[str, Any] | None]:
        prev = self.get_previous_snapshot(object_id)
        prev_no = self.latest_revision_no(object_id)
        rev_no = prev_no + 1
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO revisions(object_id, source, revision, snapshot, observed_at, origin)"
                " VALUES (?,?,?,?,?,?)",
                (object_id, source, rev_no, json.dumps(snapshot, ensure_ascii=False),
                 self._now(), origin),
            )
        return rev_no, prev

    def latest_revision_no(self, object_id: str) -> int:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT MAX(revision) AS r FROM revisions WHERE object_id=?", (object_id,)
            ).fetchone()
        return int(row["r"] or 0)

    def get_previous_snapshot(self, object_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT snapshot FROM revisions WHERE object_id=? ORDER BY revision DESC LIMIT 1",
                (object_id,),
            ).fetchone()
        return json.loads(row["snapshot"]) if row else None

    def describe_revision(self, object_id: str, which: str = "latest") -> str:
        """수집본(리비전 스냅샷)을 텍스트로. '원문'과 '수집본'을 구분해 인용하기 위한 출처."""
        if which in {"latest", "", None}:
            snap = self.get_previous_snapshot(object_id)
        else:
            with self._conn() as conn:
                row = conn.execute(
                    "SELECT snapshot FROM revisions WHERE object_id=? AND revision=?",
                    (object_id, int(which)),
                ).fetchone()
            snap = json.loads(row["snapshot"]) if row else None
        if snap is None:
            raise FileNotFoundError(f"리비전이 없습니다: {object_id}")
        head = f"revisions/{object_id}#{which}"
        if _looks_like_ics(snap):
            # ICS 수집본은 iCalendar 형식 그대로 돌려준다 — 취소 사건의 근거가
            # 'STATUS:CANCELLED' 한 줄로 원문과 같은 모양이어야 인용 검증이 된다.
            return head + "\n" + _ics_lines(snap)
        return head + "\n" + json.dumps(snap, ensure_ascii=False, indent=2)

    def revision_count(self, object_id: str) -> int:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM revisions WHERE object_id=?", (object_id,)
            ).fetchone()
        return int(row["c"])

    # ───────────── 알림 이력 ─────────────
    @staticmethod
    def fingerprint(object_id: str, fact_type: str, fact_value: Any) -> str:
        return f"{object_id}|{fact_type}|{fact_value}"

    def add_alert(
        self,
        *,
        object_id: str,
        fact_type: str,
        fact_value: Any,
        action: str,
        reason_code: str,
        importance: str,
        channel: str,
        when: str,
        payload: dict[str, Any] | None = None,
        alert_id: str | None = None,
    ) -> str:
        fp = self.fingerprint(object_id, fact_type, fact_value)
        aid = alert_id or self._next_alert_id()
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO alerts"
                "(alert_id, object_id, fact_type, fact_value, fingerprint, action, reason_code,"
                " importance, channel, when_slot, created_at, payload)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (aid, object_id, fact_type, str(fact_value), fp, action, reason_code,
                 importance, channel, when, self._now(),
                 json.dumps(payload or {}, ensure_ascii=False)),
            )
        return aid

    def _next_alert_id(self) -> str:
        with self._conn() as conn:
            rows = conn.execute("SELECT alert_id FROM alerts").fetchall()
        nums = []
        for r in rows:
            try:
                nums.append(int(str(r["alert_id"]).split("-")[-1]))
            except ValueError:
                continue
        return f"alert-{max(nums, default=0) + 1:04d}"

    def get_alert_history(self, object_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM alerts WHERE object_id=? ORDER BY created_at", (object_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def find_fingerprint(self, object_id: str, fact_type: str, fact_value: Any) -> dict[str, Any] | None:
        fp = self.fingerprint(object_id, fact_type, fact_value)
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM alerts WHERE fingerprint=?", (fp,)).fetchone()
        return dict(row) if row else None

    def recent_alerts(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM alerts ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def alerts_on(self, date_prefix: str) -> int:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM alerts WHERE created_at LIKE ?", (date_prefix + "%",)
            ).fetchone()
        return int(row["c"])

    def describe_alert(self, alert_id: str) -> str:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM alerts WHERE alert_id=?", (alert_id,)).fetchone()
        if not row:
            raise FileNotFoundError(f"알림 이력이 없습니다: {alert_id}")
        return alert_text(dict(row))

    # ───────────── 승인 / 거절 ─────────────
    def next_approval_id(self) -> str:
        """APR-000n — 행 수가 아니라 **가장 큰 번호 + 1**로 만든다.

        행 수(count)로 만들면 기록이 하나라도 대체·정리된 뒤 같은 번호가 다시 나와,
        `INSERT OR REPLACE`가 앞선 DecisionRecord(예: 반려 기록)를 덮어써 '통제·추적'이
        깨진다. 반려 뒤 재승인·재반려가 반복되는 S4 흐름에서 바로 드러나는 문제다.
        """
        with self._conn() as conn:
            rows = conn.execute("SELECT approval_id FROM approvals").fetchall()
        nums: list[int] = []
        for r in rows:
            tail = str(r["approval_id"]).split("-")[-1]
            if tail.isdigit():
                nums.append(int(tail))
        return f"APR-{max(nums, default=0) + 1:04d}"

    def record_approval(
        self,
        *,
        approval_id: str,
        object_id: str,
        action: str,
        reason_ko: str,
        draft_path: str | None,
        fact_type: str | None,
        fact_value: Any,
    ) -> dict[str, Any]:
        fp = self.fingerprint(object_id, fact_type, fact_value) if fact_type else None
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO approvals"
                "(approval_id, object_id, action, reason_ko, draft_path, fingerprint,"
                " fact_type, fact_value, created_at, actor)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (approval_id, object_id, action, reason_ko, draft_path, fp, fact_type,
                 None if fact_value is None else str(fact_value), self._now(), "user"),
            )
        if action == "reject" and fact_type:
            self.add_suppression(
                object_id=object_id,
                fact_type=fact_type,
                fact_value=fact_value,
                approval_id=approval_id,
                reason=reason_ko,
            )
        rec = {
            "approval_id": approval_id,
            "object_id": object_id,
            "action": action,
            "reason_ko": reason_ko,
            "draft_path": draft_path,
            "fingerprint": fp,
            "decided_at": self._now(),
        }
        return rec

    def last_rejection(self, object_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM approvals WHERE object_id=? AND action='reject'"
                " ORDER BY created_at DESC LIMIT 1",
                (object_id,),
            ).fetchone()
        return dict(row) if row else None

    def approvals_for(self, object_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM approvals WHERE object_id=? ORDER BY created_at", (object_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ───────────── 억제 ─────────────
    def add_suppression(
        self,
        *,
        object_id: str,
        fact_type: str,
        fact_value: Any,
        approval_id: str,
        reason: str,
    ) -> str:
        fp = self.fingerprint(object_id, fact_type, fact_value)
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO suppressions"
                "(fingerprint, object_id, fact_type, fact_value, approval_id, reason, created_at, active)"
                " VALUES (?,?,?,?,?,?,?,1)",
                (fp, object_id, fact_type, str(fact_value), approval_id, reason, self._now()),
            )
        return fp

    def active_suppressions(self, object_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM suppressions WHERE object_id=? AND active=1", (object_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ───────────── 초안 ─────────────
    def save_draft(self, kind: str, object_id: str, content: str, filename: str | None = None) -> str:
        name = filename or f"{slug(object_id)}_{kind}.md"
        path = self.out_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO drafts(kind, object_id, path, chars, created_at) VALUES (?,?,?,?,?)",
                (kind, object_id, str(path), len(content), self._now()),
            )
        return str(path)

    def drafts(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM drafts ORDER BY draft_id").fetchall()
        return [dict(r) for r in rows]

    # ───────────── 시드(재현용 기저 상태) ─────────────
    def seed_alert(
        self,
        *,
        alert_id: str,
        object_id: str,
        fact_type: str,
        fact_value: Any,
        action: str,
        reason_code: str,
        importance: str,
        channel: str,
        when: str,
        created_at: str,
    ) -> None:
        fp = self.fingerprint(object_id, fact_type, fact_value)
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO alerts"
                "(alert_id, object_id, fact_type, fact_value, fingerprint, action, reason_code,"
                " importance, channel, when_slot, created_at, payload)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (alert_id, object_id, fact_type, str(fact_value), fp, action, reason_code,
                 importance, channel, when, created_at, "{}"),
            )

    def seed_revision(
        self,
        *,
        object_id: str,
        source: str,
        snapshot: dict[str, Any],
        observed_at: str,
        origin: str = "seed",
    ) -> None:
        rev = self.latest_revision_no(object_id) + 1
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO revisions(object_id, source, revision, snapshot, observed_at, origin)"
                " VALUES (?,?,?,?,?,?)",
                (object_id, source, rev, json.dumps(snapshot, ensure_ascii=False), observed_at, origin),
            )

    def seed_approval(
        self,
        *,
        approval_id: str,
        object_id: str,
        action: str,
        reason_ko: str,
        fact_type: str,
        fact_value: Any,
        created_at: str,
        draft_path: str | None = None,
    ) -> None:
        fp = self.fingerprint(object_id, fact_type, fact_value)
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO approvals"
                "(approval_id, object_id, action, reason_ko, draft_path, fingerprint,"
                " fact_type, fact_value, created_at, actor)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (approval_id, object_id, action, reason_ko, draft_path, fp, fact_type,
                 str(fact_value), created_at, "user"),
            )
        if action == "reject":
            with self._conn() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO suppressions"
                    "(fingerprint, object_id, fact_type, fact_value, approval_id, reason, created_at, active)"
                    " VALUES (?,?,?,?,?,?,?,1)",
                    (fp, object_id, fact_type, str(fact_value), approval_id, reason_ko, created_at),
                )
