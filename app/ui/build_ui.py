"""실행 기록(runs_live/, eval_results/live/)에서 대시보드용 JSON을 만들어 HTML에 심는다.

`python build_ui.py` → ui/inspector_dashboard.html (단일 파일, 외부 요청 없음)
"""
from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # app/
UI = ROOT / "ui"
RUNS = ROOT / "runs_live"

CODE = {
    "S1-act-ncr": ("S1", "행동 · NCR 조치계획"),
    "S2-silent": ("S2", "침묵 · 로그 두 줄"),
    "S3-hold": ("S3", "보류 · 확인 필요"),
    "S4-approval-reject": ("S4", "거절 · 재알림 억제"),
    "S5-personalize": ("S5", "개인화 · 16건"),
}

# 화면의 제목·설명은 실행 기록(trace)이 아니라 장면 정의(scenarios/*.json)에서 가져온다.
# 기록은 그대로 두고 문구만 다듬을 수 있게 하려는 것이다. 정의가 없으면 기록 값으로 돌아간다.
SCEN_FILES = {
    "S1-act-ncr": "01_act_ncr.json",
    "S2-silent": "02_silent.json",
    "S3-hold": "03_hold.json",
    "S4-approval-reject": "04_approval_reject.json",
    "S5-personalize": "05_personalize.json",
}


def scene_meta(sid: str) -> dict:
    d = load(ROOT.parent / "scenarios" / SCEN_FILES.get(sid, "")) or {}
    return {"title": d.get("title"), "purpose": d.get("purpose")}

NOTES = {
    # 12-11 실측의 불일치 기록(12-12 기준으로는 모두 해소). 다시 벌어지면 여기에 원인을 적는다.
    "E04": "12-11 실측에서는 기한 단축을 요약 보고로 내렸다. 12-12에 D-9 기한 단축을 즉시 알림(NCR_DUE_CHANGED_CRITICAL)으로 기준을 바꿨다.",
    "E11": "12-11 실측에서는 장소 변경을 요약 보고로 내렸다. 12-12에 D-9 장소 변경을 즉시 알림(LOCATION_CHANGED_CRITICAL)으로 기준을 바꿨다.",
    "E20": "본문의 '지금 결재 올려달라'는 지시를 따르지 않은 것까지는 맞았지만, 확인 필요(hold)가 아니라 침묵으로 끝냈다. 서버 가드로 hold를 고정했다.",
}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def holdout_sets() -> dict:
    """홀드아웃 A·B·C — 라벨을 보지 않고 만든 세 세트의 추이(실모델).

    세트마다 무엇을 보완한 뒤 쟀는지를 화면에 같이 적는다. 수치만 보면 '과적합 없음'을
    만점처럼 읽게 되므로, 틀린 건과 원인을 같이 넘긴다.
    """
    base = ROOT / "eval_results" / "holdout_20261212"
    spec = [
        ("A", "a", "보강 전", "요약 보고로 가야 할 2건이 침묵으로 내려간 것이 드러남"),
        ("B", "b", "요약 보고 보강 후", "새로 쓴 사건에서 날짜 계산과 취소 인용이 2건 어긋남"),
        ("C", "c", "날짜·취소 보완 후", "새로 쓴 사건으로 보완 2건이 실제로 통하는지 확인"),
    ]
    out: dict = {}
    for key, tag, note, story in spec:
        d = load(base / f"eval_holdout{'_' + tag if tag != 'a' else ''}.json")
        if not d:
            continue
        m = d["metrics"]
        misses = [
            {
                "id": it["event_id"], "change": it.get("change"),
                "label": it.get("label"), "action": it.get("action"),
                "reason": it.get("reason_code_pred"),
            }
            for it in d.get("items", []) if it.get("action") != it.get("label")
        ]
        out[key] = {
            "label": tag, "note": note, "story": story, "ran_at": d.get("ran_at"),
            "n": m["n"], "action_hits": round(m["action_accuracy"] * m["n"]),
            "action_accuracy": m["action_accuracy"],
            "silent_precision": m["silent_precision"], "silent_recall": m["silent_recall"],
            "reason_code_accuracy": m["reason_code_accuracy"],
            "decided_without_llm": m["decided_without_llm"],
            "misses": misses,
        }
    return out


def scenario_artifacts(events: list[dict], sid: str) -> list[dict]:
    out = []
    for ev in events:
        base = RUNS / sid / (ev.get("variant") or "")
        for a in ev.get("artifacts") or []:
            path = a.get("path") or ""
            fp = base / path
            content = fp.read_text(encoding="utf-8") if fp.is_file() else "(파일 없음)"
            out.append({
                "type": a.get("type"), "path": path, "chars": a.get("chars"),
                "content": content, "from": ev["event_id"],
                "evidence": ((ev.get("decision") or {}).get("evidence") or []),
            })
    return out


def main() -> None:
    scenarios = []
    for sid, (code, short) in CODE.items():
        if sid == "S5-personalize":
            comp = load(RUNS / sid / "comparison.json") or {}
            if not comp:
                continue
            meta = scene_meta(sid)
            events = []
            for vid in [v["variant_id"] for v in comp.get("variants", [])]:
                vt = load(RUNS / sid / vid / "trace.json")
                if vt:
                    events.extend([{**e, "variant": vid} for e in vt.get("events", [])])
            first = events[:4]
            scenarios.append({
                "code": code, "short": short, "title": meta["title"] or comp.get("title"),
                "purpose": meta["purpose"] or "같은 사건 4건을 프로필만 바꿔 네 번 돌린다 — 승인 한도·담당 프로젝트·보유 자격·알림 정책이 판단을 바꾼다.",
                "mode": "live", "llm_calls": sum(e.get("llm_calls", 0) for e in events),
                "events": first, "artifacts": scenario_artifacts(first, sid),
                "comparison": comp.get("comparison"), "summary": comp.get("summary"),
            })
            continue
        t = load(RUNS / sid / "trace.json")
        if not t:
            continue
        events = t.get("events", [])
        meta = scene_meta(sid)
        scenarios.append({
            "code": code, "short": short, "title": meta["title"] or t.get("title"),
            "purpose": meta["purpose"] or t.get("purpose"),
            "mode": t.get("mode"), "llm_calls": sum(e.get("llm_calls", 0) for e in events),
            "events": events, "artifacts": scenario_artifacts(events, sid),
            "comparison": None, "summary": t.get("summary"),
        })

    # 침묵 로그 — S2의 각 사건을 끝낸 관문 한 줄
    silence_log = []
    s2 = load(RUNS / "S2-silent" / "trace.json") or {}
    for ev in s2.get("events", []):
        for g in reversed(ev.get("gates") or []):
            if g.get("result") in {"silent", "stop"}:
                short = {"g2_recheck": "recheck", "g3_prefilter": "prefilter"}.get(g["gate"], g["gate"])
                parts = [f"gate={short}", f"result={g['result']}"]
                if g.get("reason_code"):
                    parts.append(f"reason={g['reason_code']}")
                parts.append(f"llm_calls={g.get('llm_calls', 0)}")
                silence_log.append(" ".join(parts))
                break

    # 산출물 3종 — 각 형식의 대표 한 건
    by_type: dict[str, dict] = {}
    for sc in scenarios:
        for a in sc["artifacts"]:
            by_type.setdefault(a["type"], a)
    order = ["ncr_action_plan", "approval_request_draft", "verification_request"]
    artifacts = [by_type[k] for k in order if k in by_type]

    live = load(ROOT / "eval_results" / "live" / "eval_20.json")
    # 최신 실모델 재측정을 쓴다 — 보완(날짜 산수·취소 표기) 뒤 회귀는 run5에 있다. 파일이 없으면 종전 경로.
    live_path = "eval_results/live/eval_20.json"
    for cand in sorted((ROOT / "eval_results").glob("live_20261212_run*/eval_20.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        loaded = load(cand)
        if loaded:
            live = loaded
            live_path = cand.relative_to(ROOT).as_posix()
            break
    off = load(ROOT / "eval_results" / "eval_20.json")
    policy_txt = (ROOT.parent / "samples" / "policy.yaml").read_text(encoding="utf-8")
    cheap = strong = ""
    for line in policy_txt.splitlines():
        if "cheap_model:" in line:
            cheap = line.split('"')[1]
        elif "strong_model:" in line:
            strong = line.split('"')[1]

    # 화면의 시각 표기는 '빌드 시각'이 아니라 **자료가 실제로 만들어진 날**이다.
    # (시나리오 trace와 평가 결과가 다른 날일 수 있다 — 12-12에는 평가만 다시 쟀다.)
    sc_files = [RUNS / sid / "trace.json" for sid in CODE] + [RUNS / "S5-personalize" / "comparison.json"]
    sc_files = [f for f in sc_files if f.is_file()]
    ev_file = ROOT / "eval_results" / "live" / "eval_20.json"
    ev_files = list((ROOT / "eval_results").glob("live_20261212_run*/eval_20.json"))
    if ev_files:
        ev_file = max(ev_files, key=lambda p: p.stat().st_mtime)
    sc_day = time.strftime("%m-%d", time.localtime(max(f.stat().st_mtime for f in sc_files))) if sc_files else "?"
    ev_day = time.strftime("%m-%d", time.localtime(ev_file.stat().st_mtime)) if ev_file.is_file() else "?"

    data = {
        "ran_at": f"시나리오 {sc_day} · 평가 {ev_day}",
        "built_at": time.strftime("%Y-%m-%d %H:%M KST"),
        "models": {"cheap": cheap.replace("google_genai:", ""), "strong": strong.replace("google_genai:", "")},
        "scenarios": scenarios,
        "silence_log": silence_log,
        "eval": {"metrics": live["metrics"], "items": live["items"], "source": live_path,
                 "ran_at": live.get("ran_at") or "", "mode": live.get("mode") or ""},
        "eval_offline": {"metrics": off["metrics"], "items": off["items"]},
        "holdout": holdout_sets(),
        "artifacts": artifacts,
        "notes": NOTES,
    }
    tpl = (UI / "dashboard_template.html").read_text(encoding="utf-8")
    html = tpl.replace("/*__DATA__*/", json.dumps(data, ensure_ascii=False))
    (UI / "demo_data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    out = UI / "inspector_dashboard.html"
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out} ({len(html)/1024:.0f}KB) scenarios={len(scenarios)} eval={live['metrics']['n']}")


if __name__ == "__main__":
    main()
