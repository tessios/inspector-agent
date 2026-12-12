#!/usr/bin/env python3
"""5대 시나리오 한 명령 재현.

    python run_demo.py                 # 키 없이(오프라인 fixture)
    python run_demo.py --scenario 03   # 한 장면만
    python run_demo.py --live          # 실모델(키 필요)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from inspector.cli import main  # noqa: E402

if __name__ == "__main__":
    argv = sys.argv[1:]
    raise SystemExit(main(["demo", *argv]))
