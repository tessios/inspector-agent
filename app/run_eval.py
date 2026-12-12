#!/usr/bin/env python3
"""평가셋 20건 실측.

    python run_eval.py            # 침묵 정밀도·재현율·전체 정확도
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from inspector.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["eval", *sys.argv[1:]]))
