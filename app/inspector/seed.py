"""기저 상태 시드 — '오늘 아침까지의 세계'를 만든다.

재현 검증에서 같은 장면이 나오려면 출발 상태가 같아야 한다. 12/08 18:00에
대장을 마지막으로 동기화했고, 12/09 09:00에 NCR-2026-033 기한 알림을 이미
보냈다 — 그 상태에서 오늘의 사건들이 들어온다.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from . import readers
from .config import Runtime
from .store import Store

BASELINE_AT = "2026-12-08T18:00:00+09:00"
NOT_YET = {"NCR-2026-037", "NCR-2026-041", "NCR-2026-042"}


def apply_seed(store: Store, rt: Runtime, name: str = "baseline") -> dict[str, Any]:
    info: dict[str, Any] = {"name": name, "revisions": 0, "alerts": 0, "approvals": 0}
    info["revisions"] += _baseline_revisions(store, rt)
    info["alerts"] += _baseline_alerts(store)
    if name in {"rejected_quote", "s4_rejected"}:
        info["approvals"] += _rejected_quote(store)
        info["revisions"] += _rev2_revision(store)
    store.clock = datetime.fromisoformat(rt.clock.isoformat())
    return info


def _baseline_revisions(store: Store, rt: Runtime) -> int:
    n = 0
    for row in readers.read_csv_rows(rt.samples / "ncr_log.csv"):
        oid = row["ncr_id"]
        if oid in NOT_YET:
            continue
        store.seed_revision(
            object_id=oid,
            source="samples/ncr_log.csv",
            snapshot={k: row.get(k, "") for k in row},
            observed_at=BASELINE_AT,
        )
        n += 1
    # Rev.1 견적(12/05 접수) — Rev.2 증액 diff의 기준
    store.seed_revision(
        object_id="Q-2026-118",
        source="samples/inbox/2026-12-05_quote_rev1.eml",
        snapshot={"object_id": "Q-2026-118", "amount_krw": 4800000, "rev": "Rev.1"},
        observed_at="2026-12-05T11:00:00+09:00",
    )
    n += 1
    return n


def _baseline_alerts(store: Store) -> int:
    store.seed_alert(
        alert_id="alert-0007",
        object_id="NCR-2026-033",
        fact_type="due_soon",
        fact_value="2026-12-16",
        action="act",
        reason_code="NCR_DUE_SOON",
        importance="immediate",
        channel="in_app_report",
        when="immediate",
        created_at="2026-12-09T09:00:00+09:00",
    )
    return 1


def _rev2_revision(store: Store) -> int:
    store.seed_revision(
        object_id="Q-2026-118",
        source="samples/inbox/2026-12-09_quote_rev2.eml",
        snapshot={"object_id": "Q-2026-118", "amount_krw": 9300000, "rev": "Rev.2"},
        observed_at="2026-12-09T15:45:00+09:00",
    )
    return 1


def _rejected_quote(store: Store) -> int:
    store.seed_approval(
        approval_id="APR-0001",
        object_id="Q-2026-118",
        action="reject",
        reason_ko="이번 달 예산 없음. 다음 달로 넘길 수 있는지 확인 필요.",
        fact_type="quote_over_limit",
        fact_value=9300000,
        created_at="2026-12-09T22:24:00+09:00",
    )
    return 1
