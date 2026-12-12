"""명령줄 진입점 — `python -m inspector {demo,replay,eval,freeze}`.

한 명령 재현이 목표다. 키 없이(--offline, 기본) 관문·도구·검증·산출물이 전부
돌고, 키가 있으면 --live로 같은 흐름을 실모델로 돌린다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import evaluate, replay
from .config import default_project_root

ROOT = default_project_root()


def _default_scenarios() -> Path:
    return ROOT.parent / "scenarios"


def _default_labels() -> Path:
    return ROOT.parent / "eval" / "labels.jsonl"


def _require_live_keys() -> None:
    """--live로 들어오기 전에 키를 확인한다(한참 돌다 죽지 않게)."""
    import os

    import yaml

    pol = yaml.safe_load((ROOT.parent / "samples" / "policy.yaml").read_text(encoding="utf-8"))
    cl = pol.get("cost_limits", {})
    for label, spec in (("cheap", cl.get("cheap_model")), ("strong", cl.get("strong_model"))):
        provider = str(spec).split(":", 1)[0]
        need = {"google_genai": ["GOOGLE_API_KEY", "GEMINI_API_KEY"],
                "anthropic": ["ANTHROPIC_API_KEY"], "openai": ["OPENAI_API_KEY"]}.get(provider, [])
        if need and not any(os.getenv(k) for k in need):
            print(f"--live에는 {spec}({label})용 {' 또는 '.join(need)} 가 필요합니다. "
                  "키 없이 전체 관문을 검증하려면 --offline(기본)으로 실행하세요.", file=sys.stderr)
            raise SystemExit(3)


def cmd_demo(args: argparse.Namespace) -> int:
    if args.live:
        _require_live_keys()
    paths = sorted(_default_scenarios().glob("*.json"))
    if args.scenario:
        paths = [p for p in paths if args.scenario in p.name]
    runs_root = Path(args.runs_root) if args.runs_root else ROOT / "runs"
    results = []
    for path in paths:
        res = replay.run_scenario(
            path, clock=args.clock, runs_root=runs_root, offline=not args.live,
            variant=args.variant,
        )
        results.append(res)
        _print_scenario(res)
    _write_demo_summary(results, runs_root)
    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    if args.live:
        _require_live_keys()
    res = replay.run_scenario(
        Path(args.scenario), clock=args.clock,
        runs_root=Path(args.runs_root) if args.runs_root else ROOT / "runs",
        offline=not args.live, variant=args.variant,
    )
    _print_scenario(res)
    if res.get("trace_md"):
        print(f"\ntrace: {res['trace_md']}")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    if args.live:
        _require_live_keys()
    out = evaluate.run_eval(
        Path(args.labels) if args.labels else _default_labels(),
        Path(args.cases) if args.cases else ROOT / "fixtures" / "eval_cases.json",
        runs_root=Path(args.runs_root) if args.runs_root else ROOT / "runs" / "eval",
        offline=not args.live,
    )
    m = out["metrics"]
    print("── 평가셋 {}건 ──".format(m["n"]))
    print(f"action 정확도(5-class)   : {m['action_accuracy']*100:.0f}%")
    print(f"발화 정확도(digest≈silent): {m['action_accuracy_collapsed']*100:.0f}%")
    print(f"침묵 precision / recall  : {m['silent_precision']*100:.1f}% / {m['silent_recall']*100:.1f}%  (F1 {m['silent_f1']*100:.1f}%)")
    print(f"reason_code 정확도       : {m['reason_code_accuracy']*100:.0f}%")
    print(f"LLM 호출 없이 결론       : {m['decided_without_llm']}/{m['n']}")
    print(f"놓친 발화(FN)            : {m['missed_speech'] or '없음'}")
    print(f"군더더기 발화(FP)        : {m['unnecessary_speech'] or '없음'}")
    print(f"\n결과: {out.get('paths', {}).get('md', ROOT / 'eval_results' / 'eval_20.md')}")
    return 0


def cmd_freeze(args: argparse.Namespace) -> int:
    """fixture를 지우고 다시 만든다(샘플·규칙을 바꾼 뒤)."""
    fx = ROOT / "fixtures" / "judge"
    if fx.exists():
        for p in fx.glob("*.json"):
            p.unlink()
    ns = argparse.Namespace(scenario=None, clock=None, runs_root=None, live=False, variant=None)
    cmd_demo(ns)
    cmd_eval(argparse.Namespace(labels=None, cases=None, runs_root=None, live=False))
    print(f"\nfixture {len(list(fx.glob('*.json')))}개 재생성: {fx}")
    return 0


def _print_scenario(res: dict) -> None:
    if res.get("comparison"):
        print(f"\n■ {res['scenario_id']} — 개인화 비교")
        for row in res["comparison"]:
            mark = "OK" if row.get("match") else ("--" if row.get("match") is None else "XX")
            print(f"   [{mark}] {row['variant']:<18} {row['event']:<18} → {row['action']:<13} {row['reason_code']}")
        print(f"   일치 {res['summary']['matched']}/{res['summary']['total']}")
        return
    print(f"\n■ {res['scenario_id']} — {res.get('title','')}")
    for ev in res["events"]:
        d = ev.get("decision") or {}
        icon = {"act": "▶", "ask_approval": "◆", "hold": "‖", "digest": "…", "silent": "·"}.get(d.get("action"), "?")
        print(f"   {icon} {ev['event_id']:<28} {d.get('action','?'):<13} {d.get('reason_code','')}  (llm {ev.get('llm_calls')})")
        print(f"      {d.get('reason_ko','')}")
        for line in ev.get("history", []):
            print(f"        {line}")
        for art in ev.get("artifacts", []):
            print(f"        → {art['path']}")
        for g in ev.get("gates", []):
            if g["gate"] == "g6_verify":
                print(f"        verify ok={ev.get('verified',{}).get('ok')} checked={ev.get('verified',{}).get('checked')}")


def _write_demo_summary(results: list[dict], runs_root: Path) -> None:
    lines = ["# 5대 시나리오 실행 요약", ""]
    for res in results:
        if res.get("comparison"):
            lines += [f"## {res['scenario_id']} — 개인화", "", "| variant | event | action | reason_code | expected | match |", "|---|---|---|---|---|---|"]
            for row in res["comparison"]:
                lines.append(f"| {row['variant']} | {row['event']} | {row['action']} | {row['reason_code']} | {row.get('expected')} | {'✅' if row.get('match') else '❌' if row.get('match') is False else '-'} |")
            lines.append("")
            continue
        s = res["summary"]
        lines += [
            f"## {res['scenario_id']} — {res.get('title','')}",
            "",
            f"- 이벤트 {s['events']} · 판단 호출 {s['llm_calls']} · 산출물 {s['artifacts']}",
            f"- 행동 분포 `{s['actions']}`",
            "",
            "| 이벤트 | action | reason_code | llm | 산출물 |",
            "|---|---|---|---|---|",
        ]
        for ev in res["events"]:
            d = ev.get("decision") or {}
            art = ev["artifacts"][0]["path"] if ev.get("artifacts") else "-"
            lines.append(f"| {ev['event_id']} | {d.get('action')} | {d.get('reason_code')} | {ev.get('llm_calls')} | {art} |")
        lines.append("")
    path = runs_root / "DEMO_SUMMARY.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n요약: {path}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="inspector", description="「인스펙터」 — 7관문 품질검사 비서")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("demo", help="5대 시나리오를 모두 실행")
    d.add_argument("--scenario", help="파일명 일부로 필터")
    d.add_argument("--clock")
    d.add_argument("--variant")
    d.add_argument("--live", action="store_true")
    d.add_argument("--runs-root")
    d.set_defaults(func=cmd_demo)

    r = sub.add_parser("replay", help="시나리오 하나 재생")
    r.add_argument("--scenario", required=True)
    r.add_argument("--clock")
    r.add_argument("--variant")
    r.add_argument("--live", action="store_true")
    r.add_argument("--runs-root")
    r.set_defaults(func=cmd_replay)

    e = sub.add_parser("eval", help="평가셋 20건 실행")
    e.add_argument("--labels")
    e.add_argument("--cases")
    e.add_argument("--live", action="store_true")
    e.add_argument("--runs-root")
    e.set_defaults(func=cmd_eval)

    f = sub.add_parser("freeze", help="fixture 재생성")
    f.set_defaults(func=cmd_freeze)

    args = p.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(f"오류: {exc}", file=sys.stderr)
        if isinstance(exc, FileNotFoundError):
            return 2
        raise


if __name__ == "__main__":
    raise SystemExit(main())
