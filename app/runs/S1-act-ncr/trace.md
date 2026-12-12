# 실행 기록 — S1-act-ncr

- 제목: 행동 — 신규 A등급 NCR이 기한 D-2로 들어오면 조치계획 초안을 만든다
- 시계: 2026-12-09T20:40:00+09:00 (Asia/Seoul)
- 모드: offline-fixture
- 실행 폴더: `./app/runs/S1-act-ncr`

## 요약

- 이벤트 1건 / 판단 호출 1회 / 산출물 1건
- 행동 분포: {'act': 1}

## S1-act-ncr — act / NEW_NCR_DUE_SOON

- 입력: csv_row_added · NCR-2026-037
- 판단 호출: 1회 (모델 cheap, 실행 offline:reference-judge/cheap, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_ADDED | kind=added fields=[] material=True | 0 | 46 |
| g2_recheck | ok | - | status=OPEN due_date=2026-12-11 그대로 | 0 | 2 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 10 |
| g4_context | pass | - | 열린 NCR 2건, 일정 1건, 알림 0건 | 0 | 15 |
| g5_judge | pass | NEW_NCR_DUE_SOON | action=act model=cheap tools=3 | 1 | 217 |
| g6_verify | pass | - | checked=4 failures=[] | 0 | 6 |
| g7_deliver | immediate | NEW_NCR_DUE_SOON | 즉시 전달 | 0 | 108 |

- 도구 호출: read_source(samples/ncr_log.csv#NCR-2026-037), read_source(samples/inspection_schedule.ics#pjt-a-rt-1201-20261211@inspector.sample), read_source(samples/wps_registry.json#WPS-2026-07)

```json
{
  "action": "act",
  "reason_code": "NEW_NCR_DUE_SOON",
  "reason_ko": "A등급 NCR-2026-037이 신규 등록되었고 기한이 D-2입니다. 이 건의 재검사 계획을 만들어 두었습니다.",
  "importance": "immediate",
  "evidence": [
    {
      "source": "samples/ncr_log.csv#NCR-2026-037",
      "locator": "due_date",
      "quote": "2026-12-11"
    },
    {
      "source": "samples/ncr_log.csv#NCR-2026-037",
      "locator": "spec_ref",
      "quote": "ASME VIII Div.1 UW-51"
    },
    {
      "source": "samples/inspection_schedule.ics#pjt-a-rt-1201-20261211@inspector.sample",
      "locator": "DESCRIPTION",
      "quote": "WPS=WPS-2026-07"
    },
    {
      "source": "samples/wps_registry.json#WPS-2026-07",
      "locator": "expires",
      "quote": "2027-01-08"
    }
  ],
  "output": {
    "type": "ncr_action_plan",
    "path": "out/NCR-2026-037_action_plan.md"
  },
  "not_claimed": [],
  "side_observations": [
    "12/11 09:00 [RT] V-1201 원주방향 심 검사 일정이 이미 V-1201로 잡혀 있어 재검사 슬롯을 그 일정에 붙일 수 있음(보수용접 완료 전제)",
    "같은 설비 NCR-2026-033이 보수용접 절차서 재승인 진행 중 상태로 열려 있어 재검사 전에 WPS 재승인이 필요",
    "같은 설비 NCR-2026-036이 용접사 자격 확인서 재발급 요청 상태로 열려 있어 재검사 전에 WPS 재승인이 필요"
  ],
  "next_step_for_user": null,
  "approval_tool": null
}
```

- 검증: ok=True checked=4 실패=[]
- 전달: immediate 
- 산출물: `out/NCR-2026-037_action_plan.md` (1128자)

```markdown
# NCR-2026-037 조치계획 초안

> 자동 초안입니다. 상신·시행 전 검사원 확인이 필요합니다. 근거: ncr_log.csv · inspection_schedule.ics · wps_registry.json

| 항목 | 값 | 근거 |
|---|---|---|
| NCR | NCR-2026-037 (A) | ncr_log.csv |
| 기한 | 2026-12-11 (D-2) | ncr_log.csv due_date |
| 설비 | V-1201 (압력용기) | ncr_log.csv equipment_tag |
| 기준 | ASME VIII Div.1 UW-51 | ncr_log.csv spec_ref |
| 상태 | OPEN / 보수용접 후 RT 재검사 필요 | ncr_log.csv status·disposition |

## 조치 순서
1) 12/10 보수용접(WPS-2026-07, 두께 12-25mm 범위) — 단 NCR-2026-033 재승인 선행
2) 12/11 09:00 RT 일정에 재검사 결합 (기존 일정 UID 유지, SEQUENCE +1)
3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 12/15 PMI와 분리

## 선행 조건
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
