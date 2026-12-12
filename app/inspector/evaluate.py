"""평가셋 20건 실행·채점 — 침묵 정확도(silent precision/recall)와 전체 정확도.

라벨(eval/labels.jsonl)은 사람이 쓴 정답이다. 여기서는 정답을 보지 않고 사건만
넣어 파이프라인이 낸 action/reason_code를 비교한다.

지표
- action 정확도(5-class)         : act/silent/hold/digest/ask_approval 그대로 비교
- 발화 정확도(collapsed)         : digest와 silent를 모두 '말하지 않음'으로 묶어 비교
- 침묵 precision / recall        : '조용했어야 하는가'를 기준으로 계산
- reason_code 정확도            : 이유 코드까지 맞은 비율
- 관문 무호출 비율              : LLM을 부르지 않고 결론난 사건의 비율
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import make_runtime
from .graph import build_graph
from .replay import run_event
from .seed import apply_seed
from .sources import Sources
from .store import Store

QUIET = {"silent", "digest"}


def load_labels(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def run_eval(
    labels_path: Path,
    cases_path: Path,
    *,
    runs_root: Path,
    out_dir: Path | None = None,
    offline: bool = True,
    only: list[str] | None = None,
) -> dict[str, Any]:
    labels = load_labels(labels_path)
    cases = json.loads(Path(cases_path).read_text(encoding="utf-8"))
    items: list[dict[str, Any]] = []
    for label in labels:
        eid = label["event_id"]
        if only and eid not in only:
            continue
        case = cases.get(eid)
        if not case:
            items.append({**label, "action": None, "error": "케이스 없음"})
            continue
        run_dir = Path(runs_root) / eid
        rt = make_runtime(run_dir, case.get("clock", "2026-12-09T09:00:00+09:00"), offline=offline)
        rt.prepare(clean=True)
        rt.write_effective_profile()
        store = Store(rt.state_db, rt.out_dir, rt.clock)
        sources = Sources(rt.samples, rt.project_root, store, profile_override=rt.profile_path)
        apply_seed(store, rt, case.get("seed", "baseline"))
        graph = build_graph(rt, store, sources)

        class _R:  # run_event가 기대하는 최소 인터페이스
            pass

        r = _R()
        r.rt, r.store, r.sources, r.graph = rt, store, sources, graph
        res = run_event(r, case["input"], eid, default_answer={"decision": "defer", "reason_ko": "평가 러너"})
        decision = res.get("decision") or {}
        gate_path = [g["gate"] for g in res.get("gates", [])]
        items.append(
            {
                **label,
                "action": decision.get("action"),
                "reason_code_pred": decision.get("reason_code"),
                "reason_ko": decision.get("reason_ko"),
                "llm_calls": res.get("llm_calls", 0),
                "model_key": (res.get("llm") or {}).get("model_key"),
                "decided_by": gate_path[-1] if gate_path else None,
                "gates": gate_path,
                "delivery": (res.get("delivery") or {}).get("when"),
                "artifact": (res["artifacts"][0]["path"] if res.get("artifacts") else None),
            }
        )
    metrics = score(items)
    out = {"metrics": metrics, "items": items, "mode": "offline-fixture" if offline else "live"}
    results_dir = Path(out_dir) if out_dir else (Path(__file__).resolve().parent.parent / "eval_results")
    paths = write_results(out, results_dir)
    out["paths"] = {k: str(v) for k, v in paths.items()}
    return out


def score(items: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(items)
    strict_hits = sum(1 for i in items if i.get("action") == i["label"])
    collapsed_hits = sum(
        1 for i in items if _collapse(i.get("action")) == _collapse(i["label"])
    )

    # 침묵(quiet) 이진 분류 — positive = '말하지 않음'
    tp = sum(1 for i in items if _collapse(i["label"]) == "quiet" and _collapse(i.get("action")) == "quiet")
    fp = sum(1 for i in items if _collapse(i["label"]) == "speak" and _collapse(i.get("action")) == "quiet")
    fn = sum(1 for i in items if _collapse(i["label"]) == "quiet" and _collapse(i.get("action")) == "speak")
    tn = sum(1 for i in items if _collapse(i["label"]) == "speak" and _collapse(i.get("action")) == "speak")
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    # '말해야 할 것을 놓친 건' = fn
    missed = [i["event_id"] for i in items if _collapse(i["label"]) == "quiet" and _collapse(i.get("action")) == "speak"]
    noise = [i["event_id"] for i in items if _collapse(i["label"]) == "speak" and _collapse(i.get("action")) == "quiet"]
    reason_hits = sum(1 for i in items if i.get("reason_code_pred") == i.get("reason_code"))
    gate_decided = sum(1 for i in items if (i.get("llm_calls") or 0) == 0)
    return {
        "n": n,
        "action_accuracy": round(strict_hits / n, 4) if n else 0,
        "action_accuracy_collapsed": round(collapsed_hits / n, 4) if n else 0,
        "silent_precision": round(precision, 4),
        "silent_recall": round(recall, 4),
        "silent_f1": round(f1, 4),
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "missed_speech": missed,
        "unnecessary_speech": noise,
        "reason_code_accuracy": round(reason_hits / n, 4) if n else 0,
        "decided_without_llm": gate_decided,
        "decided_without_llm_ratio": round(gate_decided / n, 4) if n else 0,
    }


def _collapse(action: str | None) -> str:
    if action in QUIET:
        return "quiet"
    if action is None:
        return "none"
    return "speak"


def write_results(out: dict[str, Any], out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "eval_20.json"
    json_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = out_dir / "eval_20.md"
    md_path.write_text(render_md(out), encoding="utf-8")
    return {"json": json_path, "md": md_path}


def render_md(out: dict[str, Any]) -> str:
    m = out["metrics"]
    lines = [
        "# 평가셋 20건 실측 결과",
        "",
        f"- 모드: {out['mode']}",
        f"- 건수: {m['n']}",
        f"- action 정확도(5-class): **{m['action_accuracy']*100:.0f}%**",
        f"- 발화 정확도(digest≈silent): **{m['action_accuracy_collapsed']*100:.0f}%**",
        f"- 침묵 precision: **{m['silent_precision']*100:.1f}%** / recall: **{m['silent_recall']*100:.1f}%** / F1: {m['silent_f1']*100:.1f}%",
        f"- reason_code 정확도: {m['reason_code_accuracy']*100:.0f}%",
        f"- LLM 호출 없이 결론: {m['decided_without_llm']}/{m['n']} ({m['decided_without_llm_ratio']*100:.0f}%)",
        f"- 침묵 혼동행렬: TP={m['confusion']['tp']} FP={m['confusion']['fp']} FN={m['confusion']['fn']} TN={m['confusion']['tn']}",
        "",
        "## action 5-class 정의",
        "",
        "'말하지 않음'을 하나로 보면 안 된다. `digest`는 오늘 묶음 보고에 들어가는 것이고,",
        "`silent`는 기록만 남기고 아무것도 보내지 않는 것이다.",
        "",
        "| action | 뜻 | 이 평가셋의 예 |",
        "|---|---|---|",
        "| act | 지금 말한다(알림 + 초안) | E01 신규 A등급 NCR D-2 |",
        "| ask_approval | 결재가 걸리는 사안 — 초안 + 승인 요청(interrupt) | E13 한도 초과 견적 |",
        "| hold | 단정할 수 없다 — 확인요청 초안 | E17 대장·원본 만료일 불일치 |",
        "| digest | 말하지 않고 묶음 브리핑(08:30/12:30/17:30)에 넣는다 | E10 D-6 시간 이동, E18 자격 만료 D-42 |",
        "| silent | 기록만 남기고 알리지 않는다 | E08 담당 밖 프로젝트, E03 같은 사실 재수집 |",
        "",
        "## 건별",
        "",
        "| ID | 사건 | 라벨 | 예측 | 이유코드 | 판정 | 결정 관문 | LLM |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for it in out["items"]:
        ok = "✅" if _collapse(it.get("action")) == _collapse(it["label"]) else "❌"
        exact = "" if it.get("action") == it["label"] else " (5-class 불일치)"
        lines.append(
            f"| {it['event_id']} | {it['change']} | {it['label']} | {it.get('action')}{exact} | "
            f"{it.get('reason_code_pred','')} | {ok} | {it.get('decided_by','')} | {it.get('llm_calls','')} |"
        )
    lines += [
        "",
        "## 읽는 법",
        "",
        "- 침묵 precision = 조용히 있은 것 중 실제로 조용했어야 했던 비율(불필요한 침묵이 없었는가).",
        "- 침묵 recall = 조용했어야 했던 사건 중 실제로 조용히 있은 비율(말해야 할 것을 놓치지 않았는가).",
        "- FN(놓친 발화)이 데모에서 치명적이다. FP(군더더기 발화)는 신뢰를 깎는다.",
        "",
    ]
    return "\n".join(lines)
