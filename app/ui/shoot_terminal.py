"""터미널 실행 로그를 이미지로 남긴다 — 실제 stdout만 쓴다(경고 잡음만 걸러냄).

    python ui/shoot_terminal.py
"""
from __future__ import annotations

import html
import json
import os
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parent.parent
OUT = APP.parent / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def clean_log(path: Path) -> str:
    keep = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if "UserWarning" in line or "request = self._build_request_config" in line:
            continue
        if line.strip() == "" and (not keep or keep[-1].strip() == ""):
            continue
        keep.append(line)
    return "\n".join(keep)


def main() -> None:
    demo = clean_log(APP / "ui" / "terminal_demo.log")
    tests = subprocess.run(["python", "-m", "pytest", "tests", "-q"],
                           cwd=APP, capture_output=True, text=True).stdout.strip().splitlines()
    test_tail = "\n".join(tests[-2:]) if tests else ""
    # 최신 실모델 재측정(보완 후 회귀는 run5) — 파일이 없으면 종전 경로.
    ev_files = sorted((APP / "eval_results").glob("live_20261212_run*/eval_20.json"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    ev_path = ev_files[0] if ev_files else (APP / "eval_results" / "live" / "eval_20.json")
    metrics = json.loads(ev_path.read_text(encoding="utf-8"))["metrics"]
    metric_line = (
        f"행동 정확도 {metrics['action_accuracy']*100:.0f}% · 침묵·요약 통합 {metrics['action_accuracy_collapsed']*100:.0f}% · "
        f"침묵 정밀 {metrics['silent_precision']*100:.1f}% / 재현 {metrics['silent_recall']*100:.1f}% · "
        f"이유코드 {metrics['reason_code_accuracy']*100:.0f}% · LLM 호출 없이 {metrics['decided_without_llm']}/{metrics['n']}"
    )

    body = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
      body{{margin:0;background:#0d0f12;color:#e6e9ee;font-family:"Noto Sans Mono CJK KR",ui-monospace,Menlo,monospace}}
      .bar{{display:flex;gap:8px;align-items:center;padding:12px 20px;background:#15181d;border-bottom:1px solid #23272e}}
      .dot{{width:11px;height:11px;border-radius:50%}}
      .t{{margin:0 0 0 10px;font-size:12.5px;color:#9aa3ad;font-family:"Noto Sans CJK KR",sans-serif}}
      pre{{margin:0;padding:20px 22px 26px;font-size:12.4px;line-height:1.62;white-space:pre-wrap;word-break:break-all}}
      .p{{color:#7ee787}} .c{{color:#9aa3ad}} .h{{color:#79c0ff;font-weight:700}} .g{{color:#d2a8ff}}
      .foot{{border-top:1px solid #23272e;padding:14px 22px 22px;font-size:12px;color:#9aa3ad;font-family:"Noto Sans CJK KR",sans-serif;line-height:1.7}}
    </style></head><body>
      <div class="bar">
        <span class="dot" style="background:#ff5f57"></span><span class="dot" style="background:#febc2e"></span>
        <span class="dot" style="background:#28c840"></span>
        <span class="t">inspector — app/ (python 3.12 · langgraph 1.3 · deepagents 0.7)</span>
      </div>
<pre><span class="p">$</span> python -m inspector demo --live
<span class="c"># 판단 노드가 실제 Gemini 모델로 돈다(오프라인 fixture 재생 아님)</span>

{html.escape(demo)}

<span class="p">$</span> python -m pytest tests -q
{html.escape(test_tail)}
</pre>
      <div class="foot">
        <b>평가셋 20건(실모델, {html.escape(str(ev_path.relative_to(APP)))})</b> — {html.escape(metric_line)}<br>
        API 키는 vault에 저장된 named secret(GEMINI_API_KEY)에서 환경변수로만 주입. 키 값은 로그·파일·화면 어디에도 남기지 않는다.
      </div>
    </body></html>"""
    page_html = APP / "ui" / "terminal_view.html"
    page_html.write_text(body, encoding="utf-8")

    exe = os.environ.get("CHROME_BIN") or None
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        page = b.new_page(viewport={"width": 1400, "height": 1000}, device_scale_factor=2)
        page.goto(page_html.as_uri())
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "09_터미널_실모델_실행로그.png"), full_page=True)
        b.close()
    print("done", OUT / "09_터미널_실모델_실행로그.png")


if __name__ == "__main__":
    main()
