# 실행 기록 — S3-hold

- 제목: 보류 — 원본과 대장이 어긋나면 단정하지 않고 '확인 필요'로 멈춘다
- 시계: 2026-12-09T21:30:00+09:00 (Asia/Seoul)
- 모드: offline-fixture
- 실행 폴더: `./app/runs/S3-hold`

## 요약

- 이벤트 1건 / 판단 호출 1회 / 산출물 1건
- 행동 분포: {'hold': 1}

## S3-hold — hold / SOURCE_CONFLICT

- 입력: credential_expiry_scan · WPS-2026-07
- 판단 호출: 1회 (모델 strong, 실행 offline:reference-judge/strong, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_THRESHOLD_CROSSED | kind=threshold_crossed fields=[] material=True | 0 | 56 |
| g2_recheck | ok | - | 대장 expires=2027-01-08 / 원본 2027-01-05 → 불일치 | 0 | 3 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 9 |
| g4_context | pass | - | 열린 NCR 3건, 일정 1건, 알림 0건 | 0 | 11 |
| g5_judge | pass | SOURCE_CONFLICT | action=hold model=strong tools=3 | 1 | 67 |
| g6_verify | pass | - | checked=3 failures=[] | 0 | 5 |
| g7_deliver | immediate | SOURCE_CONFLICT | 즉시 전달 | 0 | 104 |

- 도구 호출: read_source(samples/wps_registry.json#WPS-2026-07), read_source(samples/wps/WPS-2026-07_signed_excerpt.txt), lookup_rulebook(QW-200)

```json
{
  "action": "hold",
  "reason_code": "SOURCE_CONFLICT",
  "reason_ko": "WPS-2026-07 만료일이 대장(2027-01-08)과 원본 문서(2027-01-05)에서 다릅니다. 어느 쪽이 유효한지 확인 전에는 갱신 일정을 확정할 수 없습니다. 영향: [RT] V-1201 원주방향 심 검사, NCR-2026-033, NCR-2026-036에 이 WPS가 쓰입니다.",
  "importance": "immediate",
  "evidence": [
    {
      "source": "samples/wps_registry.json#WPS-2026-07",
      "locator": "expires",
      "quote": "2027-01-08"
    },
    {
      "source": "samples/wps/WPS-2026-07_signed_excerpt.txt",
      "locator": "유효기간",
      "quote": "유효기간: 2027-01-05까지"
    }
  ],
  "output": {
    "type": "verification_request",
    "path": "out/WPS-2026-07_verification_request.md"
  },
  "not_claimed": [
    "만료일 확정",
    "재승인 필요 여부 단정"
  ],
  "side_observations": [],
  "next_step_for_user": "원본 서명본 p.2 유효기간란 확인 후 대장 갱신(문서관리). 재승인 필요 여부만 확인하면 됩니다.",
  "approval_tool": null
}
```

- 검증: ok=True checked=3 실패=[]
- 전달: immediate 
- 산출물: `out/WPS-2026-07_verification_request.md` (652자)

```markdown
# 확인 요청 — WPS-2026-07 만료일 불일치

> 두 출처의 값이 달라 어느 쪽도 확정하지 않았습니다. 확인 후 대장 또는 원본을 정정하세요.

- 대장: 2027-01-08 (registry_updated_at 2026-12-01T09:00:00+09:00)
- 원본 발췌: 2027-01-05 (wps/WPS-2026-07_signed.pdf#p2)
- 영향: 12/11 09:00 [RT] V-1201 원주방향 심 검사, NCR-2026-033 재검사, NCR-2026-036 재검사에 이 WPS가 쓰임
- 요청: 서명본 유효기간란 확인 → 대장 정정 or 재승인 착수

| 값 | 출처 | 확인 방법 |
|---|---|---|
| 2027-01-08 | wps_registry.json (대장) | 문서관리 대장 원본 |
| 2027-01-05 | wps/WPS-2026-07_signed.pdf#p2 (원본 발췌) | 서명본 p.2 유효기간란 |

## 확정하지 않은 것
- 만료일 (두 값 중 어느 쪽이 유효한지)
- 재승인 필요 여부 (만료일이 확정된 뒤에 판단)

```

관문 로그:

```
gate=collect result=pass reason=KIND_THRESHOLD_CROSSED llm_calls=0
gate=recheck result=ok llm_calls=0
gate=prefilter result=pass llm_calls=0
gate=context result=pass llm_calls=0
gate=judge result=pass reason=SOURCE_CONFLICT model=offline:reference-judge/strong llm_calls=1
gate=verify result=pass llm_calls=0
gate=deliver result=immediate reason=SOURCE_CONFLICT llm_calls=0
```
