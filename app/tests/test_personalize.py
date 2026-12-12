"""개인화 테스트 — 코드는 그대로, profile.json만 바꾼다."""
from __future__ import annotations

import copy

from inspector.replay import open_run, run_event
from inspector.scenarios import apply_profile_patch


def _quote_decision(tmp_path, samples, patch):
    import json

    profile = json.loads((samples / "profile.json").read_text(encoding="utf-8"))
    run = open_run(tmp_path / "v", "2026-12-09T22:40:00+09:00", offline=True, samples=samples,
                   profile=apply_profile_patch(profile, patch))
    return run_event(run, {"type": "mail_received", "source": "samples/inbox/2026-12-09_quote_rev2.eml",
                           "event": {"amount_krw": 9300000}}, "q")


def test_한도를_올리면_결재사안이_사라진다(tmp_path, samples):
    base = _quote_decision(tmp_path / "a", samples, {})
    higher = _quote_decision(tmp_path / "b", samples, {"approval.limit_krw": 15000000})
    assert base["decision"]["action"] == "ask_approval"
    assert higher["decision"]["action"] == "silent"
    assert higher["decision"]["reason_code"] == "NO_APPROVAL_NEEDED"


def test_담당프로젝트를_바꾸면_반응대상이_바뀐다(tmp_path, samples):
    import json

    profile = json.loads((samples / "profile.json").read_text(encoding="utf-8"))
    patched = apply_profile_patch(profile, {"projects": ["PJT-B"]})
    run = open_run(tmp_path / "p", "2026-12-09T22:40:00+09:00", offline=True, samples=samples, profile=patched)
    from inspector import readers

    row37 = readers.find_csv_row(run.rt.samples / "ncr_log.csv", "ncr_id", "NCR-2026-037")[1]
    row41 = readers.find_csv_row(run.rt.samples / "ncr_log.csv", "ncr_id", "NCR-2026-041")[1]
    a = run_event(run, {"type": "csv_row_added", "event": row37}, "n37")
    b = run_event(run, {"type": "csv_row_added", "event": row41}, "n41")
    assert a["decision"]["reason_code"] == "OUT_OF_SCOPE_PROJECT"
    assert b["decision"]["action"] == "act"


def test_보유자격을_빼면_갱신추천이_사라진다(tmp_path, samples):
    import json

    profile = json.loads((samples / "profile.json").read_text(encoding="utf-8"))
    patched = copy.deepcopy(profile)
    patched["certifications_held"] = ["API 510", "ASNT-VT-II"]
    run = open_run(tmp_path / "c", "2026-12-09T22:40:00+09:00", offline=True, samples=samples, profile=patched)
    res = run_event(run, {"type": "cert_expiry_scan",
                          "event": {"cert_code": "API 570", "days_until_expiry": 42}}, "c570")
    assert res["decision"]["action"] == "silent"
    assert res["decision"]["reason_code"] == "NOT_QUALIFIED"


def test_프로필_패치가_중첩키를_지원한다(samples):
    import json

    profile = json.loads((samples / "profile.json").read_text(encoding="utf-8"))
    p = apply_profile_patch(profile, {"approval.limit_krw": 1, "projects": ["PJT-Z"]})
    assert p["approval"]["limit_krw"] == 1
    assert profile["approval"]["limit_krw"] == 5000000, "원본은 불변이어야 한다"
