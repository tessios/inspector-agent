"""대시보드 HTML을 로컬 Chromium으로 렌더해 스크린샷을 남긴다.

    python ui/shoot_ui.py

결과: ../screenshots/*.png (2배 밀도, 뷰포트 1440×900 + 전체 페이지)
"""
from __future__ import annotations

from pathlib import Path
import os

from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parent.parent
HTML = APP / "ui" / "inspector_dashboard.html"
OUT = APP.parent / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

SHOTS = [
    ("s0", "01_행동_S1_NCR조치계획", False),
    ("s1", "02_침묵_S2_로그2줄", False),
    ("s2", "03_보류_S3_확인요청", False),
    ("s3", "04_거절_S4_억제와재개", False),
    ("s4", "05_개인화_S5_프로필비교", False),
    ("silence", "06_침묵로그_상세", True),
    ("artifacts", "07_산출물3종_미리보기", True),
    ("eval", "08_평가셋20건_실모델측정", True),
]


def main() -> None:
    exe = os.environ.get("CHROME_BIN") or None
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=exe, args=["--no-sandbox", "--font-render-hinting=none"])
        page = browser.new_page(viewport={"width": 1440, "height": 940}, device_scale_factor=2)
        page.goto(HTML.as_uri())
        page.wait_for_timeout(700)

        # 첫 화면(전체 뷰포트) — 대표 이미지
        page.screenshot(path=str(OUT / "00_대시보드_첫화면.png"))
        page.screenshot(path=str(OUT / "00_대시보드_전체페이지.png"), full_page=True)

        for data_id, name, full in SHOTS:
            page.click(f'#rail button[data-id="{data_id}"]')
            page.wait_for_timeout(450)
            page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
            print("shot", name)

        # S4 3단계(승인→억제→재개)만 따로 — 두 번째 이벤트 카드로 스크롤
        page.click('#rail button[data-id="s3"]')
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "04b_거절_S4_억제로그.png"), full_page=True)

        browser.close()
    print("done ->", OUT)


if __name__ == "__main__":
    main()
