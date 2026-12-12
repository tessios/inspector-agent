"""실모델(--live) 청크 실행기 — 한 번 호출에 시간 예산(기본 240초)만큼만 돌고 멈춘다.

실모델(Flash)은 한 턴에 30~60초가 걸려 S4·S5·평가셋 20건을 한 호출에 끝낼 수 없다.
상태(진행 인덱스·결과)를 runs_live/ 아래에 저장하므로, 같은 명령을 반복하면 이어서 돈다.

  python live_steps.py s4      # S4 승인·거절 시나리오 이어서
  python live_steps.py s5      # S5 개인화 비교(변형 단위)
  python live_steps.py eval    # 평가셋 20건(사건 단위)
  python live_steps.py merge   # 평가셋 결과 병합·채점
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from inspector import evaluate, replay  # noqa: E402
from inspector.config import default_project_root, make_runtime  # noqa: E402
from inspector.graph import build_graph  # noqa: E402
from inspector.scenarios import (  # noqa: E402
    apply_profile_patch,
    events_from_scenario,
    load_scenario,
    personalization_events,
)
from inspector.seed import apply_seed  # noqa: E402
from inspector.sources import Sources  # noqa: E402
from inspector.store import Store  # noqa: E402

ROOT = default_project_root()
RUNS = ROOT / "runs_live"
BUDGET = float(sys.argv[2]) if len(sys.argv) > 2 else 240.0


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _dump(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _open(run_dir: Path, clock: str, *, clean: bool, seed: str = "baseline",
          profile: dict[str, Any] | None = None) -> replay.Run:
    rt = make_runtime(run_dir, clock, offline=False)
    if profile:
        rt.set_profile(profile)
    rt.prepare(clean=clean)
    rt.write_effective_profile()
    store = Store(rt.state_db, rt.out_dir, rt.clock)
    sources = Sources(rt.samples, rt.project_root, store, profile_override=rt.profile_path)
    if clean:
        apply_seed(store, rt, seed)
    graph = build_graph(rt, store, sources)
    return replay.Run(rt=rt, store=store, sources=sources, graph=graph)


# ── S4: 단계 사이에 사람 응답(반려)이 있는 한 줄기 ───────────────────────────
def run_s4() -> None:
    sc = load_scenario(ROOT.parent / "scenarios" / "04_approval_reject.json")
    sid = sc["scenario_id"]
    run_dir = RUNS / sid
    prog_path = run_dir / "progress.json"
    prog = json.loads(prog_path.read_text(encoding="utf-8")) if prog_path.is_file() else {
        "done": 0, "consumed": 0, "results": []
    }
    events, answers = events_from_scenario(sc)
    run = _open(run_dir, sc["clock"], clean=prog["done"] == 0, seed=sc.get("seed", "baseline"))
    pending = answers[prog["consumed"]:]
    t0 = time.time()
    i = prog["done"]
    while i < len(events) and (time.time() - t0) < BUDGET:
        ev = events[i]
        if ev.get("clock"):
            run.rt.clock = datetime.fromisoformat(ev["clock"])
            run.store.clock = run.rt.clock
        log(f"S4 step{i+1} start clock={run.rt.clock.isoformat()}")
        before = len(pending)
        res = replay.run_event(run, ev["input"], ev["event_id"], answers=pending)
        prog["consumed"] += before - len(pending)
        prog["results"].append(res)
        prog["done"] = i + 1
        _dump(prog_path, prog)
        d = res.get("decision") or {}
        log(f"S4 step{i+1} -> {d.get('action')} / {d.get('reason_code')} "
            f"(llm {res.get('llm_calls')}, {(res.get('llm') or {}).get('model_key')})")
        i += 1

    trace = {
        "scenario_id": sid,
        "title": sc.get("title"),
        "purpose": sc.get("purpose"),
        "clock": sc["clock"],
        "mode": "live",
        "complete": prog["done"] >= len(events),
        "events": prog["results"],
        "summary": replay._summary(prog["results"], sc),
    }
    _dump(run_dir / "trace.json", trace)
    (run_dir / "trace.md").write_text(replay.render_trace_md(trace, run.rt), encoding="utf-8")
    log(f"S4 {prog['done']}/{len(events)} events  summary={trace['summary']}")


# ── S5: 프로필 4종 × 사건 4건 ────────────────────────────────────────────────
def run_s5() -> None:
    sc = load_scenario(ROOT.parent / "scenarios" / "05_personalize.json")
    sid = sc["scenario_id"]
    base_profile = json.loads((ROOT.parent / "samples" / "profile.json").read_text(encoding="utf-8"))
    table_all: list[dict[str, Any]] = []
    variants_out: list[dict[str, Any]] = []
    t0 = time.time()
    for var in sc.get("variants", []):
        vid = var["variant_id"]
        done_path = RUNS / sid / f"{vid}.json"
        if done_path.is_file():
            saved = json.loads(done_path.read_text(encoding="utf-8"))
            table_all.extend(saved["table"])
            variants_out.append(saved["variant"])
            continue
        if (time.time() - t0) >= BUDGET:
            log(f"S5 budget reached — 남은 변형은 다음 호출에서")
            break
        profile = apply_profile_patch(base_profile, var.get("profile_patch") or {})
        run = _open(RUNS / sid / vid, sc["clock"], clean=True, profile=profile)
        rows, table = [], []
        for ev in personalization_events(run.rt):
            log(f"S5 {vid} {ev['event_id']} start")
            res = replay.run_event(run, ev["input"], ev["event_id"])
            rows.append(res)
            d = res.get("decision") or {}
            expected = {e["event"]: e["action"] for e in var.get("expected", [])}.get(ev["event_id"])
            table.append({
                "variant": vid, "event": ev["event_id"], "action": d.get("action"),
                "reason_code": d.get("reason_code"),
                "model": (res.get("llm") or {}).get("model_key") or "-",
                "artifact": res["artifacts"][0]["path"] if res.get("artifacts") else "-",
                "expected": expected, "match": (expected == d.get("action")) if expected else None,
            })
            log(f"S5 {vid} {ev['event_id']} -> {d.get('action')} / {d.get('reason_code')} "
                f"(llm {res.get('llm_calls')}, {(res.get('llm') or {}).get('model_key')})")
        trace = {
            "scenario_id": sid, "variant": vid, "profile_patch": var.get("profile_patch"),
            "clock": sc["clock"], "mode": "live", "events": rows,
            "summary": replay._summary(rows, sc),
        }
        _dump(run.rt.run_dir / "trace.json", trace)
        (run.rt.run_dir / "trace.md").write_text(
            replay.render_trace_md({**trace, "title": f"{sc.get('title','')} [{vid}]"}, run.rt),
            encoding="utf-8",
        )
        variant = {
            "variant_id": vid, "profile_patch": var.get("profile_patch"),
            "events": [{
                "event": r["event_id"], "action": (r["decision"] or {}).get("action"),
                "reason_code": (r["decision"] or {}).get("reason_code"),
                "llm_calls": r["llm_calls"],
                "artifact": r["artifacts"][0]["path"] if r.get("artifacts") else None,
            } for r in rows],
        }
        _dump(done_path, {"table": table, "variant": variant})
        table_all.extend(table)
        variants_out.append(variant)

    out = {
        "scenario_id": sid, "title": sc.get("title"), "mode": "live",
        "comparison": table_all, "variants": variants_out,
        "summary": {"matched": sum(1 for r in table_all if r.get("match")),
                    "total": len([r for r in table_all if r.get("expected")])},
    }
    base_dir = RUNS / sid
    _dump(base_dir / "comparison.json", out)
    (base_dir / "comparison.md").write_text(replay.render_comparison_md(out), encoding="utf-8")
    log(f"S5 변형 {len(variants_out)}/{len(sc.get('variants', []))}  일치 {out['summary']}")


# ── 평가셋 20건: 사건 단위로 돌리고 결과를 모은다 ───────────────────────────
def run_eval() -> None:
    labels = evaluate.load_labels(ROOT.parent / "eval" / "labels.jsonl")
    items_path = RUNS / "eval_items.json"
    items: list[dict[str, Any]] = (
        json.loads(items_path.read_text(encoding="utf-8")) if items_path.is_file() else []
    )
    have = {i["event_id"] for i in items}
    t0 = time.time()
    for label in labels:
        eid = label["event_id"]
        if eid in have:
            continue
        if (time.time() - t0) >= BUDGET:
            log("eval budget reached — 남은 사건은 다음 호출에서")
            break
        log(f"eval {eid} start ({label['change']})")
        out = evaluate.run_eval(
            ROOT.parent / "eval" / "labels.jsonl",
            ROOT / "fixtures" / "eval_cases.json",
            runs_root=RUNS / "eval",
            out_dir=RUNS / "eval_one",
            offline=False,
            only=[eid],
        )
        item = out["items"][0]
        items.append(item)
        _dump(items_path, items)
        log(f"eval {eid} -> {item.get('action')} / {item.get('reason_code_pred')} "
            f"(label {label['label']}, llm {item.get('llm_calls')})")
    left = [l["event_id"] for l in labels if l["event_id"] not in {i["event_id"] for i in items}]
    log(f"eval {len(items)}/{len(labels)} done; 남음 {left}")


def merge_eval() -> None:
    labels = evaluate.load_labels(ROOT.parent / "eval" / "labels.jsonl")
    items = json.loads((RUNS / "eval_items.json").read_text(encoding="utf-8"))
    order = {l["event_id"]: k for k, l in enumerate(labels)}
    items.sort(key=lambda i: order.get(i["event_id"], 999))
    out = {"metrics": evaluate.score(items), "items": items, "mode": "live (gemini)"}
    paths = evaluate.write_results(out, ROOT / "eval_results" / "live")
    log("MERGE " + json.dumps({k: out["metrics"][k] for k in (
        "n", "action_accuracy", "action_accuracy_collapsed", "silent_precision",
        "silent_recall", "reason_code_accuracy", "decided_without_llm", "confusion")},
        ensure_ascii=False))
    log(f"-> {paths}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "s4"
    {"s4": run_s4, "s5": run_s5, "eval": run_eval, "merge": merge_eval}[what]()
