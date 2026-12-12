"""7관문 그래프 — LangGraph StateGraph.

    g1 수집 → (물질적 변경?) → g2 원본 재확인 → (해결?) → g3 사전 차단
    → (통과?) → g4 문맥 → g5 판단(Deep Agents) → g6 검증 → g7 배치·전달
    → g_approval 승인(interrupt) → END

LLM은 g5에서만 부른다. g1~g4·g6·g7은 순수 파이썬이다. 그래서 "침묵"은
모델의 선택이 아니라 관문의 결과로도 만들어진다.
"""
from __future__ import annotations

import time
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from . import artifacts, deliver, policy, verify as verify_mod
from .collect import gather_context, ingest, recheck
from .config import Runtime
from .judge import fixtures as fixture_mod
from .judge.agents import build_judge_agent
from .judge.prompts import render_prompt
from .models import ChangeSet, Decision, Evidence, GateLog, Recheck
from .router import choose_model
from .sources import Sources
from .store import Store


class State(TypedDict, total=False):
    event: dict[str, Any]
    change: dict[str, Any]
    recheck: dict[str, Any]
    ctx: dict[str, Any]
    decision: dict[str, Any]
    verified: dict[str, Any]
    delivery: dict[str, Any]
    approval: dict[str, Any] | None
    alert: dict[str, Any] | None
    artifacts: list[dict[str, Any]]
    gates: list[dict[str, Any]]
    llm: dict[str, Any]
    history: list[str]
    report_lines: list[str]


def _gate(state: State, gate: GateLog) -> list[dict[str, Any]]:
    return [*state.get("gates", []), gate.model_dump()]


def _hist(state: State, *lines: str) -> list[str]:
    return [*state.get("history", []), *lines]


# ───────────────────────────── 관문 노드 ─────────────────────────────
def build_graph(rt: Runtime, store: Store, sources: Sources):
    def g1_collect(state: State) -> State:
        t0 = time.perf_counter()
        change = ingest(state["event"], rt, store, sources)
        gate = GateLog(
            gate="g1_collect",
            result="pass" if change.material else "stop",
            reason_code=f"KIND_{change.kind.upper()}",
            detail=f"kind={change.kind} fields={list(change.fields)} material={change.material}",
            llm_calls=0,
            elapsed_ms=int((time.perf_counter() - t0) * 1000),
        )
        return {
            "change": change.model_dump(),
            "gates": _gate(state, gate),
            "history": _hist(state, gate.line()),
        }

    def g2_recheck(state: State) -> State:
        t0 = time.perf_counter()
        change = ChangeSet(**state["change"])
        r = recheck(change, rt, store, sources)
        gate = GateLog(
            gate="g2_recheck",
            result="silent" if r.result == "silent" else r.result,
            reason_code=r.reason_code,
            detail=r.detail,
            llm_calls=0,
            elapsed_ms=int((time.perf_counter() - t0) * 1000),
        )
        out: dict[str, Any] = {
            "recheck": r.model_dump(),
            "gates": _gate(state, gate),
            "history": _hist(state, gate.line()),
        }
        if r.result == "silent":
            out["decision"] = _silent_from_recheck(change, r).model_dump()
        return out

    def g3_prefilter(state: State) -> State:
        t0 = time.perf_counter()
        change = ChangeSet(**state["change"])
        rch = Recheck(**state["recheck"]) if state.get("recheck") else None
        r = policy.prefilter(change, rch, rt, store)
        result = r["result"] if r["result"] in {"pass", "silent", "hold"} else "silent"
        gate = GateLog(
            gate="g3_prefilter",
            result=result,
            reason_code=r.get("reason_code"),
            detail=r.get("detail", ""),
            llm_calls=0,
            elapsed_ms=int((time.perf_counter() - t0) * 1000),
        )
        out: dict[str, Any] = {"gates": _gate(state, gate), "history": _hist(state, gate.line())}
        if r["result"] != "pass":
            out["decision"] = r["decision"].model_dump()
            if r.get("security_flag"):
                out["security_flags"] = r["security_flag"]
        return out

    def g4_context(state: State) -> State:
        t0 = time.perf_counter()
        change = ChangeSet(**state["change"])
        ctx = gather_context(change, rt, store, hours=72)
        gate = GateLog(
            gate="g4_context",
            result="pass",
            detail=(
                f"열린 NCR {len(ctx.get('related_open_ncrs', []))}건, "
                f"일정 {len(ctx.get('related_events', []))}건, "
                f"알림 {len(ctx.get('related_alerts', []))}건"
            ),
            llm_calls=0,
            elapsed_ms=int((time.perf_counter() - t0) * 1000),
        )
        return {"ctx": ctx, "gates": _gate(state, gate), "history": _hist(state, gate.line())}

    def g5_judge(state: State) -> State:
        t0 = time.perf_counter()
        change = ChangeSet(**state["change"])
        rch = Recheck(**state["recheck"]) if state.get("recheck") else None
        ctx = state.get("ctx") or {}
        model_key, signals = choose_model(change, ctx, rt)
        task = {
            "change": change.model_dump(),
            "recheck": rch.model_dump() if rch else {},
            "ctx": ctx,
            "profile": rt.load_profile(),
            "clock": rt.clock.isoformat(),
            # 이 대상의 과거 결재·억제 기록(SQLite) — 반려 뒤 같은 금액인지, 금액이 바뀌었는지
            # 를 모델이 도구 호출 없이도 볼 수 있게 프롬프트에 넣는다.
            "prior_decisions": {
                "approvals": [
                    {k: a.get(k) for k in ("approval_id", "action", "reason_ko", "fact_value", "created_at")}
                    for a in store.approvals_for(change.object_id)
                ],
                "suppressions": [
                    {k: s.get(k) for k in ("fact_type", "fact_value", "reason")}
                    for s in store.active_suppressions(change.object_id)
                ],
            },
        }
        prompt = render_prompt(task)
        fixture_meta: dict[str, Any] = {}
        script: list[dict[str, Any]] | None = None
        if rt.offline:
            script, fixture_meta = fixture_mod.load_or_build(
                task, model_key, rt.fixtures_dir or (rt.project_root / "fixtures" / "judge")
            )
        agent, model = build_judge_agent(rt, store, sources, model_key, script)
        result = agent.invoke({"messages": [{"role": "user", "content": prompt}]})
        messages = result.get("messages", [])
        final_text = _last_content(messages)
        tool_calls = _tool_calls(messages)
        decision, parse_error = _parse_decision(final_text)

        gate = GateLog(
            gate="g5_judge",
            result="pass" if parse_error is None else "error",
            reason_code=decision.reason_code,
            detail=f"action={decision.action} model={model_key} tools={len(tool_calls)}",
            llm_calls=1,
            model=fixture_meta.get("model_label") or model.__class__.__name__,
            elapsed_ms=int((time.perf_counter() - t0) * 1000),
        )
        llm = {
            "judge_runs": 1,
            "model_key": model_key,
            "intended_model": (rt.load_policy().get("cost_limits") or {}).get(
                "cheap_model" if model_key == "cheap" else "strong_model"
            ),
            "executed": fixture_meta.get("model_label") or type(model).__name__,
            "fixture": {k: fixture_meta.get(k) for k in ("key", "source", "frozen_at")},
            "router_signals": signals,
            "model_turns": len(getattr(model, "turns", []) or []),
            "tool_calls": tool_calls,
            "prompt_chars": len(prompt),
            "parse_error": parse_error,
        }
        return {
            "decision": decision.model_dump(),
            "llm": llm,
            "gates": _gate(state, gate),
            "history": _hist(state, gate.line()),
        }

    def g6_verify(state: State) -> State:
        t0 = time.perf_counter()
        change = ChangeSet(**state["change"])
        rch = Recheck(**state["recheck"]) if state.get("recheck") else None
        decision = Decision(**state["decision"])
        v = verify_mod.verify(decision, change, rch or Recheck(result="ok"), rt, sources)
        out: dict[str, Any] = {
            "verified": v,
            "gates": _gate(
                state,
                GateLog(
                    gate="g6_verify",
                    result="pass" if v["ok"] else "hold",
                    reason_code=None if v["ok"] else "UNVERIFIABLE_EVIDENCE",
                    detail=f"checked={v['checked']} failures={[f['type'] for f in v['failures']]}",
                    llm_calls=0,
                    elapsed_ms=int((time.perf_counter() - t0) * 1000),
                ),
            ),
        }
        out["history"] = _hist(state, GateLog(**out["gates"][-1]).line())
        if not v["ok"]:
            demoted = decision.model_copy(
                update={
                    "action": "hold",
                    "reason_code": "UNVERIFIABLE_EVIDENCE",
                    "reason_ko": "근거 인용이 원문과 일치하지 않아 확인 불가로 보류합니다.",
                    "importance": "immediate",
                    "demoted_from": decision.model_dump(),
                }
            )
            out["decision"] = demoted.model_dump()
            decision = demoted

        # 3) 외부 원문의 승인 상태 주장 — 모델이 지나쳤어도 최종 반환 직전에 hold로 되돌린다.
        guarded = policy.enforce_untrusted_instruction(decision, change)
        if guarded is not decision:
            out["decision"] = guarded.model_dump()
            decision = guarded
            out["gates"] = _gate(
                {"gates": out["gates"]},
                GateLog(
                    gate="g6_verify",
                    result="hold",
                    reason_code="PROMPT_INJECTION_IGNORED",
                    detail="외부 메일 승인 주장 — 서버가 hold 강제(심층 방어)",
                    llm_calls=0,
                ),
            )

        # 4) 이유코드 별칭 정규화 — 실모델의 자유 어휘를 표준 어휘로 맞춘다(원값은 보존).
        canonical, raw_code = policy.canonical_reason_code(decision.reason_code)
        if raw_code:
            out["decision"] = decision.model_copy(
                update={"reason_code": canonical, "reason_code_raw": raw_code}
            ).model_dump()
        return out

    def g7_deliver(state: State) -> State:
        t0 = time.perf_counter()
        change = ChangeSet(**state["change"])
        decision = Decision(**state["decision"])
        ctx = state.get("ctx") or {}
        delivery = policy.decide_delivery(decision, change, rt, store, ctx)
        rendered: list[dict[str, Any]] = []
        if decision.output:
            art = artifacts.render(decision, change, ctx, rt, store)
            if art:
                rendered.append(art)
        alert = deliver.sink(change, decision, delivery, store)
        gate = GateLog(
            gate="g7_deliver",
            result=delivery.when,
            reason_code=decision.reason_code,
            detail=delivery.note,
            llm_calls=0,
            elapsed_ms=int((time.perf_counter() - t0) * 1000),
        )
        return {
            "delivery": delivery.model_dump(),
            "alert": alert,
            "artifacts": rendered,
            "gates": _gate(state, gate),
            "history": _hist(state, gate.line()),
        }

    def g_approval(state: State) -> State:
        """외부 영향 행동(상신)만 사람 승인을 받는다. 거절은 기록 후 억제."""
        decision = Decision(**state["decision"])
        if decision.action != "ask_approval":
            return {}
        change = ChangeSet(**state["change"])
        draft = None
        if state.get("artifacts"):
            draft = state["artifacts"][0]["path"]
        answer = interrupt(
            {
                "type": "approval",
                "object_id": change.object_id,
                "draft": draft,
                "summary": decision.reason_ko,
                "reason_code": decision.reason_code,
                "amount_krw": change.facts.get("amount_krw"),
                "limit_krw": (rt.load_profile().get("approval") or {}).get("limit_krw"),
                "options": ["approve", "reject", "defer"],
            }
        )
        action = (answer or {}).get("decision", "defer")
        reason = (answer or {}).get("reason_ko", "")
        fact_type, fact_value = policy.alert_fact(change, decision)
        approval_id = store.next_approval_id()
        rec = store.record_approval(
            approval_id=approval_id,
            object_id=change.object_id,
            action=action,
            reason_ko=reason,
            draft_path=draft,
            fact_type=fact_type if action == "reject" else None,
            fact_value=fact_value if action == "reject" else None,
        )
        gate = GateLog(gate="g_approval", result=action, reason_code=None,
                       detail=f"approval_id={approval_id} draft={draft}", llm_calls=0)
        return {
            "approval": rec,
            "gates": _gate(state, gate),
            "history": _hist(state, gate.line()),
        }

    # ── 라우팅 ──
    def route_g1(state: State) -> str:
        change = state["change"]
        return "g2_recheck" if change.get("material") else "g3_prefilter"

    def route_g2(state: State) -> str:
        r = state.get("recheck") or {}
        return "stop" if r.get("result") == "silent" else "g3_prefilter"

    def route_g3(state: State) -> str:
        decision = state.get("decision") or {}
        if decision.get("action") == "silent":
            return "stop"
        if decision.get("action") == "hold":
            # 서버가 고정한 hold는 모델 판단 없이 검증·전달 단계로 간다(LLM 호출 0).
            return "g6_verify"
        return "g4_context"

    g = StateGraph(State)
    g.add_node("g1_collect", g1_collect)
    g.add_node("g2_recheck", g2_recheck)
    g.add_node("g3_prefilter", g3_prefilter)
    g.add_node("g4_context", g4_context)
    g.add_node("g5_judge", g5_judge)
    g.add_node("g6_verify", g6_verify)
    g.add_node("g7_deliver", g7_deliver)
    g.add_node("g_approval", g_approval)

    g.add_edge(START, "g1_collect")
    g.add_conditional_edges("g1_collect", route_g1, {"g2_recheck": "g2_recheck", "g3_prefilter": "g3_prefilter"})
    g.add_conditional_edges("g2_recheck", route_g2, {"stop": END, "g3_prefilter": "g3_prefilter"})
    g.add_conditional_edges("g3_prefilter", route_g3, {"stop": END, "g6_verify": "g6_verify", "g4_context": "g4_context"})
    g.add_edge("g4_context", "g5_judge")
    g.add_edge("g5_judge", "g6_verify")
    g.add_edge("g6_verify", "g7_deliver")
    g.add_edge("g7_deliver", "g_approval")
    g.add_edge("g_approval", END)
    return g.compile(checkpointer=MemorySaver())


# ───────────────────────────── 보조 ─────────────────────────────
def _silent_from_recheck(change: ChangeSet, r: Recheck) -> Decision:
    f = change.facts
    if r.reason_code == "ALREADY_RESOLVED":
        reason = (
            f"{change.object_id}은 {f.get('closed_date') or '이미'} 종결되었습니다. "
            "기한 변경으로 보이지만 종결 기록이 원문에 있어 알리지 않습니다."
        )
        evidence = [
            Evidence(source=f"samples/ncr_log.csv#{change.object_id}", locator="status",
                     quote=str(f.get("status") or "CLOSED")),
            Evidence(source=f"samples/ncr_log.csv#{change.object_id}", locator="closed_date",
                     quote=str(f.get("closed_date") or "")),
        ]
    elif r.reason_code == "STATUS_IMPROVED":
        reason = f"{change.object_id} 상태가 종결로 바뀌었습니다. 알릴 사안이 아니라 기록만 남깁니다."
        evidence = [
            Evidence(source=f"samples/ncr_log.csv#{change.object_id}", locator="status",
                     quote=str(f.get("status") or "CLOSED")),
        ]
    else:
        reason = "원문 확인 결과 이미 처리된 사안입니다. 알리지 않습니다."
        evidence = []
    return Decision(
        action="silent",
        reason_code=r.reason_code or "ALREADY_RESOLVED",
        reason_ko=reason,
        importance="none",
        evidence=evidence,
    )


def _last_content(messages: list[Any]) -> str:
    for msg in reversed(messages):
        if msg.__class__.__name__ == "AIMessage" and getattr(msg, "content", ""):
            content = msg.content
            if isinstance(content, list):
                return "".join(str(c.get("text", "")) if isinstance(c, dict) else str(c) for c in content)
            return str(content)
    return ""


def _tool_calls(messages: list[Any]) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for msg in messages:
        for call in getattr(msg, "tool_calls", []) or []:
            calls.append({"name": call.get("name"), "args": call.get("args")})
    return calls


def _parse_decision(text: str) -> tuple[Decision, str | None]:
    import json
    import re

    raw = text.strip()
    raw = re.sub(r"^```(?:json)?", "", raw).strip()
    raw = re.sub(r"```$", "", raw).strip()
    start = raw.find("{")
    if start < 0:
        return (
            Decision(action="hold", reason_code="UNPARSEABLE_DECISION",
                     reason_ko="판단 출력을 해석할 수 없어 보류합니다.", importance="immediate"),
            "no json object in model output",
        )
    try:
        obj, _end = json.JSONDecoder().raw_decode(raw[start:])
    except Exception as exc:  # noqa: BLE001
        return (
            Decision(action="hold", reason_code="UNPARSEABLE_DECISION",
                     reason_ko="판단 출력을 해석할 수 없어 보류합니다.", importance="immediate"),
            str(exc),
        )
    try:
        return Decision(**obj), None
    except Exception as exc:  # noqa: BLE001
        return (
            Decision(action="hold", reason_code="SCHEMA_VIOLATION",
                     reason_ko="판단 스키마를 벗어나 보류합니다.", importance="immediate"),
            str(exc),
        )
