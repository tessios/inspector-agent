"""시나리오 재생기 — 한 명령으로 5대 장면을 끝까지 돌리고 trace를 남긴다.

각 실행은 `runs/<scenario_id>/` 아래에 격리된다:
    state/inspector.sqlite3   리비전·알림·승인·억제 기록
    out/*.md                  생성된 초안
    trace.json / trace.md     관문별 로그·LLM 호출 수·판단·산출물
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from langgraph.types import Command

from .config import Runtime, make_runtime
from .graph import build_graph
from .scenarios import (
    apply_profile_patch,
    events_from_scenario,
    load_scenario,
    normalize_input,
    personalization_events,
    thread_id_for,
)
from .seed import apply_seed
from .sources import Sources
from .store import Store


@dataclass
class Run:
    rt: Runtime
    store: Store
    sources: Sources
    graph: Any


def open_run(run_dir: Path, clock: str, *, offline: bool, samples: Path | None = None,
             profile: dict[str, Any] | None = None, seed: str = "baseline",
             clean: bool = True) -> Run:
    rt = make_runtime(run_dir, clock, offline=offline, samples=samples)
    if profile:
        rt.set_profile(profile)
    rt.prepare(clean=clean)
    rt.write_effective_profile()
    store = Store(rt.state_db, rt.out_dir, rt.clock)
    sources = Sources(rt.samples, rt.project_root, store, profile_override=rt.profile_path)
    apply_seed(store, rt, seed)
    graph = build_graph(rt, store, sources)
    return Run(rt=rt, store=store, sources=sources, graph=graph)


def run_event(run: Run, input_spec: dict[str, Any], event_id: str,
              answers: list[dict[str, Any]] | None = None,
              default_answer: dict[str, Any] | None = None) -> dict[str, Any]:
    spec = normalize_input({"input": input_spec}, run.rt)
    cfg = {"configurable": {"thread_id": thread_id_for(run.rt.run_dir.name, event_id)}}
    pending = answers if answers is not None else []  # 단계 사이에 소비되는 사람 응답 큐
    state = run.graph.invoke(
        {"event": spec, "gates": [], "history": [], "artifacts": []}, cfg
    )
    interrupts: list[dict[str, Any]] = []
    guard = 0
    while "__interrupt__" in state and guard < 4:
        payload = state["__interrupt__"][0].value
        interrupts.append(payload)
        if pending:
            answer = pending.pop(0)
        else:
            answer = default_answer or {
                "decision": "defer",
                "reason_ko": "러너 기본 응답 — 승인 대기 상태로 남김",
            }
        state = run.graph.invoke(Command(resume=answer), cfg)
        guard += 1
    return _event_trace(run, state, event_id, spec, interrupts)


def _event_trace(run: Run, state: dict[str, Any], event_id: str,
                 spec: dict[str, Any], interrupts: list[dict[str, Any]]) -> dict[str, Any]:
    decision = state.get("decision") or {}
    artifacts = [
        {"type": a.get("type"), "path": _rel(a.get("path"), run.rt), "chars": a.get("chars")}
        for a in state.get("artifacts", [])
    ]
    llm = state.get("llm") or {}
    return {
        "event_id": event_id,
        "clock": run.rt.clock.isoformat(),
        "input": {
            "type": spec.get("type"),
            "source": spec.get("source"),
            "object_id": (state.get("change") or {}).get("object_id"),
        },
        "change": _change_view(state.get("change") or {}),
        "recheck": state.get("recheck"),
        "gates": state.get("gates", []),
        "llm": llm,
        "decision": decision,
        "verified": state.get("verified"),
        "delivery": state.get("delivery"),
        "alert": state.get("alert"),
        "approval": state.get("approval"),
        "interrupts": interrupts,
        "artifacts": artifacts,
        "history": state.get("history", []),
        "quiet": decision.get("action") in {"silent", "digest"},
        "llm_calls": llm.get("judge_runs", 0),
        "speaks": decision.get("action") in {"act", "hold", "ask_approval"},
    }


def _change_view(change: dict[str, Any]) -> dict[str, Any]:
    facts = change.get("facts") or {}
    keep = {
        k: facts.get(k)
        for k in (
            "ncr_id", "severity", "due_date", "days_until_due", "equipment_tag",
            "project_code", "amount_krw", "previous_amount", "wps_no",
            "registry_expires", "truth_expires", "cert_code", "change_type",
            "days_until_expiry", "days_until_event", "instruction_like",
        )
        if k in facts
    }
    return {
        "event_key": change.get("event_key"),
        "kind": change.get("kind"),
        "origin": change.get("origin"),
        "object_id": change.get("object_id"),
        "material": change.get("material"),
        "fields": change.get("fields"),
        "facts": keep,
    }


def _rel(path: str | None, rt: Runtime) -> str | None:
    if not path:
        return path
    try:
        return os.path.relpath(path, rt.run_dir)
    except ValueError:
        return path


# ─────────────────────────── 시나리오 단위 ───────────────────────────
def run_scenario(
    path: Path,
    *,
    clock: str | None = None,
    runs_root: Path | None = None,
    offline: bool = True,
    samples: Path | None = None,
    variant: str | None = None,
    answers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    sc = load_scenario(path)
    sid = sc["scenario_id"]
    runs_root = Path(runs_root or (Path(__file__).resolve().parent.parent / "runs"))
    base_clock = clock or sc.get("clock")

    if sc.get("variants"):
        return _run_personalization(sc, sid, base_clock, runs_root, offline, samples, variant)

    run = open_run(
        runs_root / sid, base_clock, offline=offline, samples=samples,
        seed=sc.get("seed", "baseline"),
    )
    events, scripted = events_from_scenario(sc)
    if answers:
        scripted = list(answers) + scripted

    results = []
    for ev in events:
        if ev.get("clock"):
            run.rt.clock = datetime.fromisoformat(ev["clock"])
            run.store.clock = run.rt.clock
        results.append(run_event(run, ev["input"], ev["event_id"], answers=scripted))

    trace = {
        "scenario_id": sid,
        "title": sc.get("title"),
        "purpose": sc.get("purpose"),
        "clock": base_clock,
        "mode": "offline-fixture" if offline else "live",
        "events": results,
        "summary": _summary(results, sc),
    }
    trace_path = run.rt.run_dir / "trace.json"
    trace_path.write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = run.rt.run_dir / "trace.md"
    md_path.write_text(render_trace_md(trace, run.rt), encoding="utf-8")
    trace["trace_json"] = str(trace_path)
    trace["trace_md"] = str(md_path)
    return trace


def _run_personalization(sc, sid, clock, runs_root, offline, samples, only_variant) -> dict[str, Any]:
    base_profile = json.loads((Path(samples or _samples_default()) / "profile.json").read_text(encoding="utf-8"))
    variants = sc.get("variants", [])
    table: list[dict[str, Any]] = []
    variant_results = []
    for var in variants:
        if only_variant and var["variant_id"] != only_variant:
            continue
        profile = apply_profile_patch(base_profile, var.get("profile_patch") or {})
        run = open_run(
            runs_root / sid / var["variant_id"], clock, offline=offline, samples=samples,
            profile=profile, seed="baseline",
        )
        rows = []
        for ev in personalization_events(run.rt):
            res = run_event(run, ev["input"], ev["event_id"])
            rows.append(res)
            table.append(
                {
                    "variant": var["variant_id"],
                    "event": ev["event_id"],
                    "action": (res["decision"] or {}).get("action"),
                    "reason_code": (res["decision"] or {}).get("reason_code"),
                    "model": (res["llm"] or {}).get("model_key") or "-",
                    "artifact": (res["artifacts"][0]["path"] if res["artifacts"] else "-"),
                }
            )
        # 기대값 비교
        expected = {e["event"]: e["action"] for e in var.get("expected", [])}
        for row in [r for r in table if r["variant"] == var["variant_id"]]:
            row["expected"] = expected.get(row["event"])
            row["match"] = row["expected"] == row["action"] if row["expected"] else None
        trace = {
            "scenario_id": sid,
            "variant": var["variant_id"],
            "profile_patch": var.get("profile_patch"),
            "clock": clock,
            "mode": "offline-fixture" if offline else "live",
            "events": rows,
            "summary": _summary(rows, sc),
        }
        (run.rt.run_dir / "trace.json").write_text(
            json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (run.rt.run_dir / "trace.md").write_text(
            render_trace_md({**trace, "title": f"{sc.get('title','')} [{var['variant_id']}]"}, run.rt),
            encoding="utf-8",
        )
        variant_results.append(
            {
                "variant_id": var["variant_id"],
                "profile_patch": var.get("profile_patch"),
                "events": [
                    {
                        "event": r["event_id"],
                        "action": (r["decision"] or {}).get("action"),
                        "reason_code": (r["decision"] or {}).get("reason_code"),
                        "llm_calls": r["llm_calls"],
                        "artifact": (r["artifacts"][0]["path"] if r["artifacts"] else None),
                    }
                    for r in rows
                ],
            }
        )
    out = {
        "scenario_id": sid,
        "title": sc.get("title"),
        "mode": "offline-fixture" if offline else "live",
        "comparison": table,
        "variants": variant_results,
        "summary": {"matched": sum(1 for r in table if r.get("match")), "total": len(table)},
    }
    base_dir = runs_root / sid
    base_dir.mkdir(parents=True, exist_ok=True)
    (base_dir / "comparison.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (base_dir / "comparison.md").write_text(render_comparison_md(out), encoding="utf-8")
    out["comparison_md"] = str(base_dir / "comparison.md")
    return out


def _samples_default() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "samples"


def _summary(results: list[dict[str, Any]], sc: dict[str, Any]) -> dict[str, Any]:
    actions: dict[str, int] = {}
    for r in results:
        a = (r.get("decision") or {}).get("action", "none")
        actions[a] = actions.get(a, 0) + 1
    return {
        "events": len(results),
        "actions": actions,
        "llm_calls": sum(r.get("llm_calls") or 0 for r in results),
        "artifacts": sum(len(r.get("artifacts") or []) for r in results),
        "gates_total": sum(len(r.get("gates") or []) for r in results),
    }


# ─────────────────────────── trace.md ───────────────────────────
def render_trace_md(trace: dict[str, Any], rt: Runtime) -> str:
    lines = [
        f"# 실행 기록 — {trace['scenario_id']}",
        "",
        f"- 제목: {trace.get('title','')}",
        f"- 시계: {trace.get('clock')} (Asia/Seoul)",
        f"- 모드: {trace.get('mode')}",
        f"- 실행 폴더: `{rt.run_dir}`",
        "",
        "## 요약",
        "",
        f"- 이벤트 {trace['summary']['events']}건 / 판단 호출 {trace['summary']['llm_calls']}회 / "
        f"산출물 {trace['summary']['artifacts']}건",
        f"- 행동 분포: {trace['summary']['actions']}",
        "",
    ]
    for ev in trace["events"]:
        decision = ev.get("decision") or {}
        lines += [
            f"## {ev['event_id']} — {decision.get('action','?')} / {decision.get('reason_code','?')}",
            "",
            f"- 입력: {ev['input'].get('type')} · {ev['input'].get('object_id')}",
            (
                "- 판단 호출: 0회 (판단 노드 미도달 — 관문이 먼저 멈춤)"
                if not ev.get("llm_calls")
                else f"- 판단 호출: {ev.get('llm_calls')}회 (모델 {ev.get('llm',{}).get('model_key')}, "
                     f"실행 {ev.get('llm',{}).get('executed')}, 모델턴 {ev.get('llm',{}).get('model_turns')})"
            ),
            "",
            "| 관문 | 결과 | 사유 | 비고 | LLM | ms |",
            "|---|---|---|---|---|---|",
        ]
        for g in ev.get("gates", []):
            lines.append(
                f"| {g['gate']} | {g['result']} | {g.get('reason_code') or '-'} | "
                f"{(g.get('detail') or '').replace('|','/')[:90]} | {g.get('llm_calls',0)} | {g.get('elapsed_ms',0)} |"
            )
        lines.append("")
        if ev.get("llm", {}).get("tool_calls"):
            tools = ", ".join(f"{t['name']}({list((t.get('args') or {}).values())[0] if t.get('args') else ''})" for t in ev["llm"]["tool_calls"])
            lines += [f"- 도구 호출: {tools}", ""]
        lines += ["```json", json.dumps(decision, ensure_ascii=False, indent=2), "```", ""]
        if ev.get("verified"):
            v = ev["verified"]
            lines.append(f"- 검증: ok={v['ok']} checked={v['checked']} 실패={[f['type'] for f in v['failures']]}")
        if ev.get("delivery"):
            d = ev["delivery"]
            lines.append(f"- 전달: {d['when']} {('· ' + d['override']) if d.get('override') else ''}")
        if ev.get("approval"):
            a = ev["approval"]
            lines.append(f"- 승인 기록: {a['approval_id']} {a['action']} — {a.get('reason_ko','')}")
        for art in ev.get("artifacts", []):
            lines.append(f"- 산출물: `{art['path']}` ({art['chars']}자)")
            full = rt.run_dir / art["path"]
            if full.is_file():
                excerpt = full.read_text(encoding="utf-8").splitlines()[:18]
                lines += ["", "```markdown", *excerpt, "```"]
        if ev.get("interrupts"):
            lines += ["", "### 승인 요청(interrupt) payload", "```json",
                      json.dumps(ev["interrupts"], ensure_ascii=False, indent=2), "```"]
        lines += ["", "관문 로그:", "", "```"]
        lines += [f"{line}" for line in ev.get("history", [])]
        lines += ["```", ""]
    return "\n".join(lines)


def render_comparison_md(out: dict[str, Any]) -> str:
    lines = [
        "# 개인화 비교 — 같은 사건, 다른 프로필",
        "",
        "| variant | event | action | reason_code | model | expected | match | artifact |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in out["comparison"]:
        mark = "✅" if row.get("match") else ("❌" if row.get("match") is False else "-")
        lines.append(
            f"| {row['variant']} | {row['event']} | {row['action']} | {row['reason_code']} | "
            f"{row['model']} | {row.get('expected') or '-'} | {mark} | {row['artifact']} |"
        )
    lines += [
        "",
        f"일치 {out['summary']['matched']} / {out['summary']['total']}",
        "",
        "프로필 한 줄만 바꿨고 코드는 그대로다. 바뀐 것은 판단 입력(한도·담당 프로젝트·보유 자격)뿐이다.",
    ]
    return "\n".join(lines)
