"""홀드아웃 평가 실행기 — 라벨을 보지 않고 만든 두 세트(A·B)와 평가셋 20건 재측정.

  python live_holdout.py offline            # A 8건, 참조 판단기(오프라인)
  python live_holdout.py run   [예산초]     # A 8건, 실모델
  python live_holdout.py run   [예산초] b   # B 8건, 실모델
  python live_holdout.py run   [예산초] c   # C 8건, 실모델(3차 — 날짜 산수·취소 표기 보완 후)
  python live_holdout.py merge              # A 결과 병합 → eval_results/holdout_20261212/eval_holdout.json
  python live_holdout.py merge b            # B 결과 병합 → eval_holdout_b.json
  python live_holdout.py merge c            # C 결과 병합 → eval_holdout_c.json
  python live_holdout.py regress [예산초]   # 평가셋 20건 재측정 → eval_results/live_20261212_run4/

채점은 평가셋과 같은 `inspector.evaluate.score`를 쓴다. 사건 하나가 끝날 때마다 진행 파일에
저장하므로 Flash-Lite 한 턴이 길어도 여러 번 나눠 돌릴 수 있다.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from inspector import evaluate  # noqa: E402
from inspector.config import default_project_root  # noqa: E402

ROOT = default_project_root()                 # app/
RUNS = ROOT / "runs_live"
OUT = ROOT / "eval_results" / "holdout_20261212"
SCRATCH = RUNS / "holdout" / "one"

SUITES: dict[str, dict[str, str]] = {
    "a": {
        "labels": "holdout.jsonl",
        "cases": "holdout_cases.json",
        "prefix": "",
        "title": "홀드아웃 A 8건 — 1차(프롬프트 보강 전, 손대지 않은 측정)",
    },
    "b": {
        "labels": "holdout_b.jsonl",
        "cases": "holdout_b_cases.json",
        "prefix": "_b",
        "title": "홀드아웃 B 8건 — 2차(프롬프트 보강 후, 새로 쓴 사건)",
    },
    "c": {
        "labels": "holdout_c.jsonl",
        "cases": "holdout_c_cases.json",
        "prefix": "_c",
        "title": "홀드아웃 C 8건 — 3차(B의 결함 2건 보완 후, 새로 쓴 사건)",
    },
}


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _dump(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _models() -> dict[str, str]:
    cheap = strong = ""
    for line in (ROOT.parent / "samples" / "policy.yaml").read_text(encoding="utf-8").splitlines():
        if "cheap_model:" in line:
            cheap = line.split('"')[1].replace("google_genai:", "")
        elif "strong_model:" in line:
            strong = line.split('"')[1].replace("google_genai:", "")
    return {"cheap": cheap, "strong": strong}


# ─────────────────────────── 홀드아웃 A·B ───────────────────────────
def _labels(suite: str) -> Path:
    return ROOT.parent / "eval" / SUITES[suite]["labels"]


def _cases(suite: str) -> Path:
    return ROOT / "fixtures" / SUITES[suite]["cases"]


def _progress(suite: str, mode: str) -> Path:
    key = "live" if mode in {"run", "live"} else "offline"
    return RUNS / "holdout" / f"items{SUITES[suite]['prefix']}_{key}.json"


def run(mode: str, budget: float, suite: str = "a") -> None:
    labels = evaluate.load_labels(_labels(suite))
    path = _progress(suite, mode)
    items: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    have = {i["event_id"] for i in items}
    live = mode != "offline"
    t0 = time.time()
    for label in labels:
        eid = label["event_id"]
        if eid in have:
            continue
        if (time.time() - t0) >= budget:
            log("예산 도달 — 남은 사건은 다음 호출에서")
            break
        log(f"holdout[{suite}] {eid} start ({label['change']})")
        out = evaluate.run_eval(
            _labels(suite), _cases(suite),
            runs_root=RUNS / "holdout" / suite / ("live" if live else "offline"),
            out_dir=SCRATCH,
            offline=not live,
            only=[eid],
        )
        item = out["items"][0]
        items.append(item)
        _dump(path, items)
        log(
            f"holdout[{suite}] {eid} -> {item.get('action')} / {item.get('reason_code_pred')} "
            f"(label {item['label']}, llm {item.get('llm_calls')}, {item.get('model_key') or '-'})"
        )
    left = [l["event_id"] for l in labels if l["event_id"] not in {i["event_id"] for i in items}]
    log(f"holdout[{suite}] {len(items)}/{len(labels)} done; 남음 {left or '없음'}")


def merge(mode: str = "live", suite: str = "a") -> dict[str, Any]:
    labels = evaluate.load_labels(_labels(suite))
    items = json.loads(_progress(suite, mode).read_text(encoding="utf-8"))
    order = {l["event_id"]: k for k, l in enumerate(labels)}
    items.sort(key=lambda i: order.get(i["event_id"], 999))
    missing = [l["event_id"] for l in labels if l["event_id"] not in {i["event_id"] for i in items}]
    out = {
        "metrics": evaluate.score(items),
        "items": items,
        "mode": "offline-reference-judge" if mode == "offline" else "live (gemini flash-lite)",
        "models": _models(),
        "ran_at": time.strftime("%Y-%m-%d %H:%M KST"),
        "missing": missing,
        "suite": f"{SUITES[suite]['title']} — {SUITES[suite]['labels']}",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    name = f"eval_holdout{SUITES[suite]['prefix']}" + ("_offline" if mode == "offline" else "")
    (OUT / f"{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / f"{name}.md").write_text(render_md(out), encoding="utf-8")
    m = out["metrics"]
    log("MERGE " + json.dumps({k: m[k] for k in (
        "n", "action_accuracy", "action_accuracy_collapsed", "silent_precision",
        "silent_recall", "reason_code_accuracy", "decided_without_llm", "confusion")}, ensure_ascii=False))
    log(f"-> {OUT / (name + '.json')}")
    return out


def render_md(out: dict[str, Any]) -> str:
    m = out["metrics"]
    models = out.get("models") or {}
    lines = [
        f"# {out['suite']}",
        "",
        f"- 모드: {out['mode']}",
        f"- 모델: cheap `{models.get('cheap','-')}` / strong `{models.get('strong','-')}`",
        f"- 실행: {out['ran_at']}",
        f"- 건수: {m['n']} (미완료: {', '.join(out.get('missing') or []) or '없음'})",
        "",
        f"- action 정확도(5-class): **{m['action_accuracy']*100:.0f}%**",
        f"- 발화 정확도(digest≈silent): **{m['action_accuracy_collapsed']*100:.0f}%**",
        f"- 침묵 precision: **{m['silent_precision']*100:.1f}%** / recall: **{m['silent_recall']*100:.1f}%** / F1: {m['silent_f1']*100:.1f}%",
        f"- reason_code 정확도: {m['reason_code_accuracy']*100:.0f}%",
        f"- LLM 호출 없이 결론: {m['decided_without_llm']}/{m['n']} ({m['decided_without_llm_ratio']*100:.0f}%)",
        f"- 침묵 혼동행렬: TP={m['confusion']['tp']} FP={m['confusion']['fp']} FN={m['confusion']['fn']} TN={m['confusion']['tn']}",
        "",
        "| ID | 사건 | 라벨 | 실모델 판단 | 이유코드 | 일치 | 결정 관문 | LLM |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for it in out["items"]:
        flags = []
        if it.get("action") != it["label"]:
            flags.append("action 불일치")
        if it.get("reason_code_pred") != it.get("reason_code"):
            flags.append("reason 불일치")
        mark = "✅" if not flags else "❌ " + " / ".join(flags)
        lines.append(
            f"| {it['event_id']} | {it['change']} | {it['label']} | {it.get('action')} | "
            f"{it.get('reason_code_pred','')} | {mark} | {it.get('decided_by','')} | {it.get('llm_calls','')} |"
        )
    lines += [
        "",
        "## 작성 원칙",
        "",
        "- 세 세트 모두 `eval/labels.jsonl`(20건)을 열지 않고 DESIGN §4의 규칙만 보고 새로 만들었다.",
        "  A는 프롬프트 보강 전에, B는 A를 실행한 뒤(묶음→침묵 보강 전)에, C는 B의 결함 2건",
        "  (날짜 산수 `server_timing`·취소 표기 `STATUS:CANCELLED`)을 보완한 뒤에 작성했다 —",
        "  이전 세트의 결과를 보고 사건을 고르거나 라벨을 고치지 않았다.",
        "- 채점기는 평가셋과 같은 `inspector.evaluate.score`(action·reason·침묵 P/R·LLM 무호출).",
        "",
    ]
    return "\n".join(lines)


# ─────────────────────── 평가셋 20건 재측정(회귀 확인) ───────────────────────
def regress(budget: float, tag: str = "run5") -> None:
    labels = evaluate.load_labels(ROOT.parent / "eval" / "labels.jsonl")
    cases = ROOT / "fixtures" / "eval_cases.json"
    path = RUNS / "regress" / f"items_{tag}.json"
    items: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    have = {i["event_id"] for i in items}
    t0 = time.time()
    for label in labels:
        eid = label["event_id"]
        if eid in have:
            continue
        if (time.time() - t0) >= budget:
            log("예산 도달 — 남은 사건은 다음 호출에서")
            break
        log(f"eval20 {eid} start")
        out = evaluate.run_eval(
            ROOT.parent / "eval" / "labels.jsonl", cases,
            runs_root=RUNS / "regress" / tag,
            out_dir=RUNS / "regress" / "one",
            offline=False,
            only=[eid],
        )
        item = out["items"][0]
        items.append(item)
        _dump(path, items)
        log(f"eval20 {eid} -> {item.get('action')} / {item.get('reason_code_pred')} (label {item['label']})")
    left = [l["event_id"] for l in labels if l["event_id"] not in {i["event_id"] for i in items}]
    log(f"eval20 {len(items)}/{len(labels)} done; 남음 {left or '없음'}")
    if not left:
        merge_regress(tag, items, labels)


def merge_regress(tag: str, items: list[dict[str, Any]], labels: list[dict[str, Any]]) -> None:
    order = {l["event_id"]: k for k, l in enumerate(labels)}
    items.sort(key=lambda i: order.get(i["event_id"], 999))
    out = {
        "metrics": evaluate.score(items),
        "items": items,
        "mode": "live (gemini flash-lite)",
        "ran_at": time.strftime("%Y-%m-%d %H:%M KST"),
        "note": "프롬프트 보강(digest 강제) 후 평가셋 20건 회귀 확인 — 12-12 3차(20/20) 기록은 live/·live_20261212_run1|run2에 그대로 둔다.",
    }
    out_dir = ROOT / "eval_results" / f"live_20261212_{tag}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "eval_20.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "eval_20.md").write_text(evaluate.render_md(out), encoding="utf-8")
    m = out["metrics"]
    log("REGRESS " + json.dumps({k: m[k] for k in (
        "n", "action_accuracy", "reason_code_accuracy", "silent_precision", "silent_recall",
        "decided_without_llm", "confusion")}, ensure_ascii=False))
    log(f"-> {out_dir / 'eval_20.json'}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "run"
    nums = [a for a in sys.argv[2:] if a.replace(".", "", 1).isdigit()]
    words = [a for a in sys.argv[2:] if a not in nums]
    budget_s = float(nums[0]) if nums else 300.0
    suite = words[0] if words and words[0] in SUITES else "a"
    if what in {"run", "offline"}:
        run(what, budget_s, suite)
    elif what == "merge":
        merge("live", suite)
    elif what == "merge-offline":
        merge("offline", suite)
    elif what == "regress":
        regress(budget_s)
    else:
        raise SystemExit(f"unknown mode: {what}")
