"""실행 환경(Runtime) — 경로·시계·모드.

모든 실행은 '지금'을 주입받는다(시계 고정). 재현 검증에서 같은 장면이 같은
판단을 내려면 시간이 입력이어야 하기 때문이다.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from .util import KST, parse_dt


@dataclass
class Runtime:
    """한 번의 실행이 쓰는 모든 경로와 설정."""

    project_root: Path                    # app/
    samples: Path                         # 저장소 samples/ (합성 데이터)
    run_dir: Path                         # runs/<scenario_id>/
    clock: datetime
    offline: bool = True
    profile_path: Path | None = None
    policy_path: Path | None = None
    fixtures_dir: Path | None = None
    _profile: dict[str, Any] = field(default_factory=dict, repr=False)
    _policy: dict[str, Any] = field(default_factory=dict, repr=False)

    # ── 경로 ──
    @property
    def state_db(self) -> Path:
        return self.run_dir / "state" / "inspector.sqlite3"

    @property
    def out_dir(self) -> Path:
        return self.run_dir / "out"

    @property
    def drafts_dir(self) -> Path:
        return self.out_dir

    # ── 설정 ──
    def load_profile(self) -> dict[str, Any]:
        if not self._profile:
            path = self.profile_path or (self.samples / "profile.json")
            self._profile = _read_json(path)
        return self._profile

    def set_profile(self, profile: dict[str, Any]) -> None:
        self._profile = profile

    def load_policy(self) -> dict[str, Any]:
        if not self._policy:
            path = self.policy_path or (self.samples / "policy.yaml")
            self._policy = yaml.safe_load(path.read_text(encoding="utf-8"))
        return self._policy

    def set_policy(self, policy: dict[str, Any]) -> None:
        self._policy = policy

    # ── 준비 ──
    def prepare(self, *, clean: bool = True) -> None:
        if clean and self.run_dir.exists():
            shutil.rmtree(self.run_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.state_db.parent.mkdir(parents=True, exist_ok=True)

    def write_effective_profile(self) -> Path:
        """이 실행이 실제로 쓴 프로필을 파일로 남긴다.

        개인화 변형(V1~V3)은 프로필을 메모리에서 바꾼다. 인용 검증이 디스크의
        원본 profile.json을 읽으면 변형이 반영되지 않으므로, 실행 폴더에
        '유효 프로필'을 써 두고 그것을 원문으로 쓴다(추적에도 남는다).
        """
        import json as _json

        path = self.run_dir / "profile.effective.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            _json.dumps(self.load_profile(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        self.profile_path = path
        return path


def _read_json(path: Path) -> dict[str, Any]:
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def default_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def default_samples() -> Path:
    return default_project_root().parent / "samples"


def make_runtime(
    run_dir: Path,
    clock: str | datetime,
    *,
    offline: bool = True,
    project_root: Path | None = None,
    samples: Path | None = None,
) -> Runtime:
    root = project_root or default_project_root()
    return Runtime(
        project_root=root,
        samples=(samples or (root.parent / "samples")).resolve(),
        run_dir=Path(run_dir).resolve(),
        clock=parse_dt(clock) if not isinstance(clock, datetime) else clock.astimezone(KST),
        offline=offline,
        fixtures_dir=root / "fixtures" / "judge",
    )
