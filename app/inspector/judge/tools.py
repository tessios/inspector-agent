"""판단 에이전트가 쓸 수 있는 도구 — 정확히 7개.

읽기 5개(read_source, previous_snapshot, get_user_profile, alert_history,
lookup_rulebook) + 로컬 쓰기 1개(write_draft) + 승인 요청 1개(request_approval).
외부로 나가는 도구(메일 발송·상신·삭제)는 **존재하지 않는다**.
"""
from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool

from ..config import Runtime
from ..sources import Sources
from ..store import Store


def build_tools(rt: Runtime, store: Store, sources: Sources) -> list[Any]:
    @tool
    def read_source(source_ref: str) -> str:
        """원문을 읽는다. source_ref는 'samples/ncr_log.csv#NCR-2026-037' 같은 형식이다."""
        try:
            return sources.read(source_ref)
        except Exception as exc:  # noqa: BLE001
            return f"[읽기 실패] {source_ref}: {exc}"

    @tool
    def previous_snapshot(object_id: str) -> str:
        """이 대상의 이전 리비전(마지막 저장 상태)을 JSON으로 돌려준다."""
        return json.dumps(store.get_previous_snapshot(object_id), ensure_ascii=False)

    @tool
    def get_user_profile() -> str:
        """사용자 프로필(결재 한도·담당 프로젝트·보유 자격·알림 정책)을 돌려준다."""
        return json.dumps(rt.load_profile(), ensure_ascii=False)

    @tool
    def alert_history(object_id: str) -> str:
        """이 대상에 대해 이미 알린 사실(fingerprint) 목록. 중복 판단에 쓴다."""
        return json.dumps(store.get_alert_history(object_id), ensure_ascii=False)

    @tool
    def lookup_rulebook(topic: str) -> str:
        """기준·규정 발췌(합성 rulebook)를 주제로 검색한다. 예: 'UW-51', 'QW-200'."""
        path = rt.samples / "rulebook.md"
        if not path.is_file():
            return "[rulebook 없음]"
        text = path.read_text(encoding="utf-8")
        sections = [s for s in text.split("\n## ") if s.strip()]
        hits = []
        needle = (topic or "").lower()
        for sec in sections:
            title = sec.splitlines()[0] if sec.splitlines() else ""
            if needle and (needle in sec.lower() or needle in title.lower()):
                hits.append("## " + sec.strip())
        if not hits:
            return f"[일치 없음] topic={topic}"
        return "\n\n".join(hits)[:4000]

    @tool
    def write_draft(kind: str, object_id: str, content_markdown: str) -> str:
        """결과물 초안을 out/ 아래 파일로 저장한다(로컬 쓰기만, 발송 없음)."""
        return store.save_draft(kind, object_id, content_markdown, filename=f"{object_id}_{kind}.md")

    @tool
    def request_approval(draft_path: str, summary: str) -> str:
        """결재요청서 초안을 사람에게 올린다. 승인 없이는 아무것도 나가지 않는다."""
        return json.dumps(
            {"queued": True, "draft_path": draft_path, "summary": summary,
             "note": "승인은 그래프의 승인 노드(interrupt)에서 사용자 응답으로만 이뤄진다"},
            ensure_ascii=False,
        )

    return [
        read_source,
        previous_snapshot,
        get_user_profile,
        alert_history,
        lookup_rulebook,
        write_draft,
        request_approval,
    ]
