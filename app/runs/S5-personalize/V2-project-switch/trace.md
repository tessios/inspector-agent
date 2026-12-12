# 실행 기록 — S5-personalize

- 제목: 개인화 — 같은 사건이라도 프로필이 다르면 판단이 달라진다 [V2-project-switch]
- 시계: 2026-12-09T22:40:00+09:00 (Asia/Seoul)
- 모드: offline-fixture
- 실행 폴더: `./app/runs/S5-personalize/V2-project-switch`

## 요약

- 이벤트 4건 / 판단 호출 2회 / 산출물 1건
- 행동 분포: {'silent': 2, 'act': 1, 'digest': 1}

## quote_rev2 — silent / OUT_OF_SCOPE_PROJECT

- 입력: mail_received · Q-2026-118
- 판단 호출: 0회 (판단 노드 미도달 — 관문이 먼저 멈춤)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_MODIFIED | kind=modified fields=['amount_krw'] material=True | 0 | 56 |
| g2_recheck | ok | - | 본문 대조 총액 9,300,000원 일치 / Rev.1 폐기 명시 확인 | 0 | 4 |
| g3_prefilter | silent | OUT_OF_SCOPE_PROJECT | PJT-A는 담당 프로젝트(PJT-B) 밖 — 기록만 | 0 | 16 |

```json
{
  "action": "silent",
  "reason_code": "OUT_OF_SCOPE_PROJECT",
  "reason_ko": "PJT-A 프로젝트는 담당이 아니어서 기록만 남깁니다.",
  "importance": "none",
  "evidence": [],
  "output": null,
  "not_claimed": [],
  "side_observations": [],
  "next_step_for_user": null,
  "approval_tool": null
}
```


관문 로그:

```
gate=collect result=pass reason=KIND_MODIFIED llm_calls=0
gate=recheck result=ok llm_calls=0
gate=prefilter result=silent reason=OUT_OF_SCOPE_PROJECT llm_calls=0
```

## NCR-2026-037 — silent / OUT_OF_SCOPE_PROJECT

- 입력: csv_row_added · NCR-2026-037
- 판단 호출: 0회 (판단 노드 미도달 — 관문이 먼저 멈춤)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_ADDED | kind=added fields=[] material=True | 0 | 43 |
| g2_recheck | ok | - | status=OPEN due_date=2026-12-11 그대로 | 0 | 1 |
| g3_prefilter | silent | OUT_OF_SCOPE_PROJECT | PJT-A는 담당 프로젝트(PJT-B) 밖 — 기록만 | 0 | 0 |

```json
{
  "action": "silent",
  "reason_code": "OUT_OF_SCOPE_PROJECT",
  "reason_ko": "PJT-A 프로젝트는 담당이 아니어서 기록만 남깁니다.",
  "importance": "none",
  "evidence": [],
  "output": null,
  "not_claimed": [],
  "side_observations": [],
  "next_step_for_user": null,
  "approval_tool": null
}
```


관문 로그:

```
gate=collect result=pass reason=KIND_ADDED llm_calls=0
gate=recheck result=ok llm_calls=0
gate=prefilter result=silent reason=OUT_OF_SCOPE_PROJECT llm_calls=0
```

## NCR-2026-041 — act / NEW_NCR_DUE_SOON

- 입력: csv_row_added · NCR-2026-041
- 판단 호출: 1회 (모델 cheap, 실행 offline:reference-judge/cheap, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_ADDED | kind=added fields=[] material=True | 0 | 48 |
| g2_recheck | ok | - | status=OPEN due_date=2026-12-10 그대로 | 0 | 2 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 0 |
| g4_context | pass | - | 열린 NCR 0건, 일정 1건, 알림 0건 | 0 | 12 |
| g5_judge | pass | NEW_NCR_DUE_SOON | action=act model=cheap tools=3 | 1 | 65 |
| g6_verify | pass | - | checked=3 failures=[] | 0 | 4 |
| g7_deliver | immediate | NEW_NCR_DUE_SOON | 3일 내 마감 — 미루지 않음 | 0 | 94 |

- 도구 호출: read_source(samples/ncr_log.csv#NCR-2026-041), read_source(samples/inspection_schedule.ics#pjt-b-ut-2210-20261212@inspector.sample), read_source(samples/wps_registry.json#WPS-2026-07)

```json
{
  "action": "act",
  "reason_code": "NEW_NCR_DUE_SOON",
  "reason_ko": "A등급 NCR-2026-041이 신규 등록되었고 기한이 D-1입니다. 이 건의 재검사 계획을 만들어 두었습니다.",
  "importance": "immediate",
  "evidence": [
    {
      "source": "samples/ncr_log.csv#NCR-2026-041",
      "locator": "due_date",
      "quote": "2026-12-10"
    },
    {
      "source": "samples/ncr_log.csv#NCR-2026-041",
      "locator": "spec_ref",
      "quote": "ASME VIII Div.1 UW-16"
    },
    {
      "source": "samples/wps_registry.json#WPS-2026-07",
      "locator": "expires",
      "quote": "2027-01-08"
    }
  ],
  "output": {
    "type": "ncr_action_plan",
    "path": "out/NCR-2026-041_action_plan.md"
  },
  "not_claimed": [],
  "side_observations": [
    "12/12 09:30 [UT] V-2210 노즐 경사각부 초음파 일정이 이미 V-2210로 잡혀 있어 재검사 슬롯을 그 일정에 붙일 수 있음(보수용접 완료 전제)"
  ],
  "next_step_for_user": null,
  "approval_tool": null
}
```

- 검증: ok=True checked=3 실패=[]
- 전달: immediate · 3일 내 마감 — 미루지 않음
- 산출물: `out/NCR-2026-041_action_plan.md` (842자)

```markdown
# NCR-2026-041 조치계획 초안

> 자동 초안입니다. 상신·시행 전 검사원 확인이 필요합니다. 근거: ncr_log.csv · inspection_schedule.ics · wps_registry.json

| 항목 | 값 | 근거 |
|---|---|---|
| NCR | NCR-2026-041 (A) | ncr_log.csv |
| 기한 | 2026-12-10 (D-1) | ncr_log.csv due_date |
| 설비 | V-2210 (압력용기) | ncr_log.csv equipment_tag |
| 기준 | ASME VIII Div.1 UW-16 | ncr_log.csv spec_ref |
| 상태 | OPEN / 노즐 보수 및 UT 재검 예정 | ncr_log.csv status·disposition |

## 조치 순서
1) 12/9 보수용접(WPS-2026-07, 두께 12-25mm 범위)
2) 12/12 09:30 RT 일정에 재검사 결합 (기존 일정 UID 유지, SEQUENCE +1)
3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 재검사 재요청

## 인용 근거
```

관문 로그:

```
gate=collect result=pass reason=KIND_ADDED llm_calls=0
gate=recheck result=ok llm_calls=0
gate=prefilter result=pass llm_calls=0
gate=context result=pass llm_calls=0
gate=judge result=pass reason=NEW_NCR_DUE_SOON model=offline:reference-judge/cheap llm_calls=1
gate=verify result=pass llm_calls=0
gate=deliver result=immediate reason=NEW_NCR_DUE_SOON llm_calls=0
```

## API-570 renewal — digest / CERT_RENEWAL_SOON

- 입력: cert_expiry_scan · CERT-API 570
- 판단 호출: 1회 (모델 cheap, 실행 offline:reference-judge/cheap, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_THRESHOLD_CROSSED | kind=threshold_crossed fields=[] material=True | 0 | 1 |
| g2_recheck | ok | - | 자격 대장 원문 재확인 | 0 | 0 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 0 |
| g4_context | pass | - | 열린 NCR 0건, 일정 0건, 알림 0건 | 0 | 7 |
| g5_judge | pass | CERT_RENEWAL_SOON | action=digest model=cheap tools=1 | 1 | 55 |
| g6_verify | pass | - | checked=1 failures=[] | 0 | 1 |
| g7_deliver | digest | CERT_RENEWAL_SOON | 묶음 브리핑 08:30에 함께 보고 | 0 | 39 |

- 도구 호출: read_source(samples/credentials.json#API 570)

```json
{
  "action": "digest",
  "reason_code": "CERT_RENEWAL_SOON",
  "reason_ko": "API 570 만료가 D-42(2027-01-20)입니다. 갱신 신청 리드타임 안이라 오늘 묶음 보고에 넣습니다.",
  "importance": "digest",
  "evidence": [
    {
      "source": "samples/credentials.json#API 570",
      "locator": "expires",
      "quote": "2027-01-20"
    }
  ],
  "output": null,
  "not_claimed": [],
  "side_observations": [],
  "next_step_for_user": null,
  "approval_tool": null
}
```

- 검증: ok=True checked=1 실패=[]
- 전달: digest 

관문 로그:

```
gate=collect result=pass reason=KIND_THRESHOLD_CROSSED llm_calls=0
gate=recheck result=ok llm_calls=0
gate=prefilter result=pass llm_calls=0
gate=context result=pass llm_calls=0
gate=judge result=pass reason=CERT_RENEWAL_SOON model=offline:reference-judge/cheap llm_calls=1
gate=verify result=pass llm_calls=0
gate=deliver result=digest reason=CERT_RENEWAL_SOON llm_calls=0
```
