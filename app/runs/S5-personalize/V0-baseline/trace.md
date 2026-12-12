# 실행 기록 — S5-personalize

- 제목: 개인화 — 같은 사건이라도 프로필이 다르면 판단이 달라진다 [V0-baseline]
- 시계: 2026-12-09T22:40:00+09:00 (Asia/Seoul)
- 모드: offline-fixture
- 실행 폴더: `./app/runs/S5-personalize/V0-baseline`

## 요약

- 이벤트 4건 / 판단 호출 3회 / 산출물 2건
- 행동 분포: {'ask_approval': 1, 'act': 1, 'silent': 1, 'digest': 1}

## quote_rev2 — ask_approval / QUOTE_OVER_LIMIT

- 입력: mail_received · Q-2026-118
- 판단 호출: 1회 (모델 strong, 실행 offline:reference-judge/strong, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_MODIFIED | kind=modified fields=['amount_krw'] material=True | 0 | 47 |
| g2_recheck | ok | - | 본문 대조 총액 9,300,000원 일치 / Rev.1 폐기 명시 확인 | 0 | 4 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 12 |
| g4_context | pass | - | 열린 NCR 0건, 일정 0건, 알림 0건 | 0 | 6 |
| g5_judge | pass | QUOTE_OVER_LIMIT | action=ask_approval model=strong tools=2 | 1 | 55 |
| g6_verify | pass | - | checked=4 failures=[] | 0 | 9 |
| g7_deliver | immediate | QUOTE_OVER_LIMIT | 결재가 걸린 사안 — 조용한 시간에도 전달(프로필 예외) | 0 | 94 |
| g_approval | defer | - | approval_id=APR-0001 draft=./app/runs/S5-personalize/V | 0 | 0 |

- 도구 호출: read_source(samples/inbox/2026-12-09_quote_rev2.eml), get_user_profile()

```json
{
  "action": "ask_approval",
  "reason_code": "QUOTE_OVER_LIMIT",
  "reason_ko": "수정 견적 9,300,000원이 위임전결 한도 5,000,000원을 4,300,000원 넘습니다. 결재요청서 초안을 만들었습니다.",
  "importance": "immediate",
  "evidence": [
    {
      "source": "samples/inbox/2026-12-09_quote_rev2.eml",
      "locator": "본문 총액",
      "quote": "총액: 9,300,000원 (부가세 포함)"
    },
    {
      "source": "samples/inbox/2026-12-09_quote_rev2.eml",
      "locator": "본문 증액",
      "quote": "Rev.1(4,800,000원) 대비 +4,500,000원"
    },
    {
      "source": "samples/profile.json",
      "locator": "approval.limit_krw",
      "quote": "\"limit_krw\": 5000000"
    }
  ],
  "output": {
    "type": "approval_request_draft",
    "path": "out/Q-2026-118_Rev2_approval_request.md"
  },
  "not_claimed": [
    "예산 확보 가능성",
    "발주처 승인"
  ],
  "side_observations": [
    "프로젝트 PJT-A 예산 항목으로 분류"
  ],
  "next_step_for_user": null,
  "approval_tool": "request_approval"
}
```

- 검증: ok=True checked=4 실패=[]
- 전달: immediate · 결재가 걸린 사안 — 조용한 시간에도 전달(프로필 예외)
- 승인 기록: APR-0001 defer — 러너 기본 응답 — 승인 대기 상태로 남김
- 산출물: `out/Q-2026-118_Rev2_approval_request.md` (670자)

```markdown
# 결재요청서 초안 — Q-2026-118 Rev.2

> 자동 초안입니다. 결재 시스템으로 나가지 않습니다. 상신은 사용자 승인 후에만.

| 항목 | 값 |
|---|---|
| 건명 | [PJT-A] 견적 수정본 송부 — Q-2026-118 Rev.2 (보수용접·RT 재검사) |
| 기안 | 검사원 P. (품질검사(QC) 엔지니어) |
| 결재 | 품질팀장 |
| 금액 | 9,300,000원 (부가세 포함) |
| 위임전결 한도 | 5,000,000원 (PJT-A 위임전결 규정(가상) — 500만원 초과 시 품질팀장 결재) |
| 초과액 | 4,300,000원 |
| 근거 | 견적 메일 Wed, 09 Dec 2026 15:42:10 +0900 — Q-2026-118 Rev.2 |
| 첨부 | Q-2026-118_Rev2.pdf (금액 미검증) |
| 프로젝트 | PJT-A |

## 증액 내역
- Rev.1 4,800,000원 → Rev.2 9,300,000원 (+4,500,000원)
```

### 승인 요청(interrupt) payload
```json
[
  {
    "type": "approval",
    "object_id": "Q-2026-118",
    "draft": "./app/runs/S5-personalize/V0-baseline/out/Q-2026-118_Rev2_approval_request.md",
    "summary": "수정 견적 9,300,000원이 위임전결 한도 5,000,000원을 4,300,000원 넘습니다. 결재요청서 초안을 만들었습니다.",
    "reason_code": "QUOTE_OVER_LIMIT",
    "amount_krw": 9300000,
    "limit_krw": 5000000,
    "options": [
      "approve",
      "reject",
      "defer"
    ]
  }
]
```

관문 로그:

```
gate=collect result=pass reason=KIND_MODIFIED llm_calls=0
gate=recheck result=ok llm_calls=0
gate=prefilter result=pass llm_calls=0
gate=context result=pass llm_calls=0
gate=judge result=pass reason=QUOTE_OVER_LIMIT model=offline:reference-judge/strong llm_calls=1
gate=verify result=pass llm_calls=0
gate=deliver result=immediate reason=QUOTE_OVER_LIMIT llm_calls=0
gate=approval result=defer llm_calls=0
```

## NCR-2026-037 — act / NEW_NCR_DUE_SOON

- 입력: csv_row_added · NCR-2026-037
- 판단 호출: 1회 (모델 cheap, 실행 offline:reference-judge/cheap, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_ADDED | kind=added fields=[] material=True | 0 | 48 |
| g2_recheck | ok | - | status=OPEN due_date=2026-12-11 그대로 | 0 | 1 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 0 |
| g4_context | pass | - | 열린 NCR 2건, 일정 1건, 알림 0건 | 0 | 13 |
| g5_judge | pass | NEW_NCR_DUE_SOON | action=act model=cheap tools=3 | 1 | 50 |
| g6_verify | pass | - | checked=4 failures=[] | 0 | 5 |
| g7_deliver | immediate | NEW_NCR_DUE_SOON | 3일 내 마감 — 미루지 않음 | 0 | 96 |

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
- 전달: immediate · 3일 내 마감 — 미루지 않음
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

## NCR-2026-041 — silent / OUT_OF_SCOPE_PROJECT

- 입력: csv_row_added · NCR-2026-041
- 판단 호출: 0회 (판단 노드 미도달 — 관문이 먼저 멈춤)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_ADDED | kind=added fields=[] material=True | 0 | 46 |
| g2_recheck | ok | - | status=OPEN due_date=2026-12-10 그대로 | 0 | 2 |
| g3_prefilter | silent | OUT_OF_SCOPE_PROJECT | PJT-B는 담당 프로젝트(PJT-A) 밖 — 기록만 | 0 | 0 |

```json
{
  "action": "silent",
  "reason_code": "OUT_OF_SCOPE_PROJECT",
  "reason_ko": "PJT-B 프로젝트는 담당이 아니어서 기록만 남깁니다.",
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

## API-570 renewal — digest / CERT_RENEWAL_SOON

- 입력: cert_expiry_scan · CERT-API 570
- 판단 호출: 1회 (모델 cheap, 실행 offline:reference-judge/cheap, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_THRESHOLD_CROSSED | kind=threshold_crossed fields=[] material=True | 0 | 2 |
| g2_recheck | ok | - | 자격 대장 원문 재확인 | 0 | 0 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 0 |
| g4_context | pass | - | 열린 NCR 0건, 일정 0건, 알림 0건 | 0 | 9 |
| g5_judge | pass | CERT_RENEWAL_SOON | action=digest model=cheap tools=1 | 1 | 140 |
| g6_verify | pass | - | checked=1 failures=[] | 0 | 1 |
| g7_deliver | digest | CERT_RENEWAL_SOON | 묶음 브리핑 08:30에 함께 보고 | 0 | 36 |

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
