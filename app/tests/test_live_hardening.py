"""실모델 실행에서 드러난 두 가지를 고정한다(2026-12-11).

1) 모델이 부른 원문 참조가 접두사만 다른 경우('credentials.json#CERT-API 570')에도
   read_source가 원문을 돌려준다 — 못 읽으면 판단이 '원문 없음'으로 흘러간다.
2) JSON 인용은 키 순서·공백이 달라도 '모든 key:value 쌍이 원문에 그대로 있는가'로 본다.
   값이 하나라도 다르면 실패다(검증을 느슨하게 만드는 것이 아니다).
"""
from __future__ import annotations

from pathlib import Path

from inspector.config import make_runtime
from inspector.models import ChangeSet, Decision, Evidence, Recheck
from inspector.sources import Sources
from inspector.verify import verify

SAMPLES = Path(__file__).resolve().parent.parent.parent / "samples"


def _sources() -> Sources:
    rt = make_runtime(Path("/tmp/inspector-test-run"), "2026-12-09T09:00:00+09:00", samples=SAMPLES)
    return Sources(rt.samples, rt.project_root)


def test_자격참조_접두사가_달라도_원문을_읽는다():
    s = _sources()
    for ref in ["samples/credentials.json#API 570", "samples/credentials.json#CERT-API 570",
                "samples/credentials.json#SYN-570-00874"]:
        text = s.read(ref)
        assert "SYN-570-00874" in text and "2027-01-20" in text


def test_JSON_인용은_키순서와_공백이_달라도_통과한다():
    s = _sources()
    rt = make_runtime(Path("/tmp/inspector-test-run"), "2026-12-09T09:00:00+09:00", samples=SAMPLES)
    quote = ('{"cert_no":"SYN-570-00874","code":"API 570","expires":"2027-01-20",'
             '"issued":"2022-03-04","name":"Piping Inspector"}')
    decision = Decision(
        action="digest", reason_code="CERT_RENEWAL_SOON", reason_ko="만료 42일 전",
        importance="digest",
        evidence=[Evidence(source="samples/credentials.json", locator="certifications[1]", quote=quote)],
        output=None,
    )
    change = ChangeSet(event_key="k", kind="threshold_crossed", source="samples/credentials.json",
                       object_id="CERT-API 570", origin="scan")
    out = verify(decision, change, Recheck(result="ok"), rt, s)
    assert out["ok"] is True, out["failures"]


def test_JSON_인용의_값이_다르면_실패한다():
    s = _sources()
    rt = make_runtime(Path("/tmp/inspector-test-run"), "2026-12-09T09:00:00+09:00", samples=SAMPLES)
    quote = '{"code":"API 570","expires":"2027-01-08"}'   # 원문은 2027-01-20
    decision = Decision(
        action="digest", reason_code="CERT_RENEWAL_SOON", reason_ko="만료", importance="digest",
        evidence=[Evidence(source="samples/credentials.json", locator="certifications[1]", quote=quote)],
        output=None,
    )
    change = ChangeSet(event_key="k", kind="threshold_crossed", source="samples/credentials.json",
                       object_id="CERT-API 570", origin="scan")
    out = verify(decision, change, Recheck(result="ok"), rt, s)
    assert out["ok"] is False
    assert out["failures"][0]["type"] == "quote_not_found"


def test_금액_결재는_이유코드_문구가_달라도_금액으로_묶인다():
    """실모델은 QUOTE_EXCEEDS_APPROVAL_LIMIT처럼 다른 말을 쓴다. 같은 금액이면 같은 사실이다."""
    from inspector.models import Decision
    from inspector.policy import alert_fact

    change = ChangeSet(event_key="mail:Q-2026-118:9300000", kind="modified",
                       source="samples/inbox/2026-12-09_quote_rev2.eml",
                       object_id="Q-2026-118", origin="mail",
                       facts={"amount_krw": 9300000, "project_code": "PJT-A"})
    for code in ("QUOTE_OVER_LIMIT", "QUOTE_EXCEEDS_APPROVAL_LIMIT", "BUDGET_APPROVAL_NEEDED"):
        d = Decision(action="ask_approval", reason_code=code, reason_ko="한도 초과", importance="immediate")
        assert alert_fact(change, d) == ("quote_over_limit", 9300000)
    other = change.model_copy(update={"facts": {**change.facts, "amount_krw": 12500000}})
    assert alert_fact(other, Decision(action="ask_approval", reason_code="QUOTE_OVER_LIMIT",
                                      reason_ko="한도 초과"))[1] == 12500000
