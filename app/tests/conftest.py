"""공통 fixture — 각 테스트는 임시 폴더에서 격리 실행된다."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from inspector.config import make_runtime  # noqa: E402
from inspector.replay import open_run  # noqa: E402
from inspector.sources import Sources  # noqa: E402
from inspector.store import Store  # noqa: E402


@pytest.fixture()
def project_root() -> Path:
    return APP


@pytest.fixture()
def samples() -> Path:
    return APP.parent / "samples"


@pytest.fixture()
def run(tmp_path, samples):
    """기저 상태까지 준비된 실행 환경(그래프 포함)."""
    return open_run(tmp_path / "run", "2026-12-09T09:00:00+09:00", offline=True, samples=samples)


@pytest.fixture()
def bare(tmp_path, samples):
    """시드 없이 store/sources만 (수집기·규칙 단위 테스트용)."""
    rt = make_runtime(tmp_path / "bare", "2026-12-09T09:00:00+09:00", samples=samples)
    rt.prepare(clean=True)
    rt.write_effective_profile()
    store = Store(rt.state_db, rt.out_dir, rt.clock)
    sources = Sources(rt.samples, rt.project_root, store, profile_override=rt.profile_path)
    return rt, store, sources
