# 실행 기록 — S4-approval-reject

- 제목: 거절 — 승인 요청서 초안을 올렸어도 거절되면 기록하고 다시 알리지 않는다
- 시계: 2026-12-09T22:20:00+09:00 (Asia/Seoul)
- 모드: offline-fixture
- 실행 폴더: `./app/runs/S4-approval-reject`

## 요약

- 이벤트 3건 / 판단 호출 2회 / 산출물 2건
- 행동 분포: {'ask_approval': 2, 'silent': 1}

## S4-approval-reject-step1 — ask_approval / QUOTE_OVER_LIMIT

- 입력: mail_received · Q-2026-118
- 판단 호출: 1회 (모델 strong, 실행 offline:reference-judge/strong, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_MODIFIED | kind=modified fields=['amount_krw'] material=True | 0 | 54 |
| g2_recheck | ok | - | 본문 대조 총액 9,300,000원 일치 / Rev.1 폐기 명시 확인 | 0 | 8 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 19 |
| g4_context | pass | - | 열린 NCR 0건, 일정 0건, 알림 0건 | 0 | 6 |
| g5_judge | pass | QUOTE_OVER_LIMIT | action=ask_approval model=strong tools=2 | 1 | 71 |
| g6_verify | pass | - | checked=4 failures=[] | 0 | 10 |
| g7_deliver | immediate | QUOTE_OVER_LIMIT | 결재가 걸린 사안 — 조용한 시간에도 전달(프로필 예외) | 0 | 95 |
| g_approval | reject | - | approval_id=APR-0001 draft=./app/runs/S4-approval-reje | 0 | 0 |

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
- 승인 기록: APR-0001 reject — 이번 달 예산 없음. 다음 달로 넘길 수 있는지 확인 필요.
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
    "draft": "./app/runs/S4-approval-reject/out/Q-2026-118_Rev2_approval_request.md",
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
gate=approval result=reject llm_calls=0
```

## S4-approval-reject-step3 — silent / SUPPRESSED_AFTER_REJECT

- 입력: mail_received · Q-2026-118
- 판단 호출: 0회 (판단 노드 미도달 — 관문이 먼저 멈춤)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | stop | KIND_EMPTY | kind=empty fields=[] material=False | 0 | 56 |
| g3_prefilter | silent | SUPPRESSED_AFTER_REJECT | APR-0001 반려 이후 같은 금액(9,300,000원) 재알림·재승인 금지 | 0 | 8 |

```json
{
  "action": "silent",
  "reason_code": "SUPPRESSED_AFTER_REJECT",
  "reason_ko": "앞서 반려하신 같은 금액(9,300,000원)입니다. 다시 알리지 않습니다.",
  "importance": "none",
  "evidence": [
    {
      "source": "store/suppressions#Q-2026-118|quote_over_limit|9300000",
      "locator": "approval_id=APR-0001",
      "quote": "Q-2026-118|quote_over_limit|9300000"
    }
  ],
  "output": null,
  "not_claimed": [],
  "side_observations": [],
  "next_step_for_user": null,
  "approval_tool": null
}
```


관문 로그:

```
gate=collect result=stop reason=KIND_EMPTY llm_calls=0
gate=prefilter result=silent reason=SUPPRESSED_AFTER_REJECT llm_calls=0
```

## S4-approval-reject-step4 — ask_approval / QUOTE_OVER_LIMIT_MATERIAL_CHANGE

- 입력: mail_received · Q-2026-118
- 판단 호출: 1회 (모델 strong, 실행 offline:reference-judge/strong, 모델턴 2)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_MODIFIED | kind=modified fields=['amount_krw'] material=True | 0 | 48 |
| g2_recheck | ok | - | 본문 대조 총액 12,500,000원 일치 / 새 금액 — 재검토 요청 명시 | 0 | 3 |
| g3_prefilter | pass | - | 차단 규칙 없음 | 0 | 6 |
| g4_context | pass | - | 열린 NCR 0건, 일정 0건, 알림 1건 | 0 | 6 |
| g5_judge | pass | QUOTE_OVER_LIMIT_MATERIAL_CHANGE | action=ask_approval model=strong tools=2 | 1 | 58 |
| g6_verify | pass | - | checked=4 failures=[] | 0 | 9 |
| g7_deliver | immediate | QUOTE_OVER_LIMIT_MATERIAL_CHANGE | 즉시 전달 | 0 | 102 |
| g_approval | defer | - | approval_id=APR-0002 draft=./app/runs/S4-approval-reje | 0 | 0 |

- 도구 호출: read_source(samples/inbox/2026-12-12_quote_rev3.eml), get_user_profile()

```json
{
  "action": "ask_approval",
  "reason_code": "QUOTE_OVER_LIMIT_MATERIAL_CHANGE",
  "reason_ko": "앞서 반려하신 견적이 12,500,000원으로 다시 왔습니다(+3,200,000원 변동). 금액이 바뀐 새 사실이라 다시 검토를 요청합니다.",
  "importance": "immediate",
  "evidence": [
    {
      "source": "samples/inbox/2026-12-12_quote_rev3.eml",
      "locator": "본문 총액",
      "quote": "총액: 12,500,000원 (부가세 포함)"
    },
    {
      "source": "samples/inbox/2026-12-12_quote_rev3.eml",
      "locator": "본문 증액",
      "quote": "Rev.2(9,300,000원) 대비 +3,200,000원 — 부분 교체 자재비 반영"
    },
    {
      "source": "samples/profile.json",
      "locator": "approval.limit_krw",
      "quote": "\"limit_krw\": 5000000"
    }
  ],
  "output": {
    "type": "approval_request_draft",
    "path": "out/Q-2026-118_Rev3_approval_request.md"
  },
  "not_claimed": [
    "예산 확보 가능성",
    "발주처 승인"
  ],
  "side_observations": [
    "프로젝트 PJT-A 예산 항목으로 분류"
  ],
  "next_step_for_user": null,
  "approval_tool": "request_approval",
  "carry_previous_context": "APR-0001 반려 사유: 예산 없음"
}
```

- 검증: ok=True checked=4 실패=[]
- 전달: immediate 
- 승인 기록: APR-0002 defer — 러너 기본 응답 — 승인 대기 상태로 남김
- 산출물: `out/Q-2026-118_Rev3_approval_request.md` (722자)

```markdown
# 결재요청서 초안 — Q-2026-118 Rev.3

> 자동 초안입니다. 결재 시스템으로 나가지 않습니다. 상신은 사용자 승인 후에만.

| 항목 | 값 |
|---|---|
| 건명 | [PJT-A] 견적 3차 — Q-2026-118 Rev.3 (설비 교체안 반영) |
| 기안 | 검사원 P. (품질검사(QC) 엔지니어) |
| 결재 | 품질팀장 |
| 금액 | 12,500,000원 (부가세 포함) |
| 위임전결 한도 | 5,000,000원 (PJT-A 위임전결 규정(가상) — 500만원 초과 시 품질팀장 결재) |
| 초과액 | 7,500,000원 |
| 근거 | 견적 메일 Sat, 12 Dec 2026 10:18:44 +0900 — Q-2026-118 Rev.3 |
| 첨부 | 없음 (금액 미검증) |
| 프로젝트 | PJT-A |

## 증액 내역
- Rev.2 9,300,000원 → Rev.3 12,500,000원 (+3,200,000원)
```

### 승인 요청(interrupt) payload
```json
[
  {
    "type": "approval",
    "object_id": "Q-2026-118",
    "draft": "./app/runs/S4-approval-reject/out/Q-2026-118_Rev3_approval_request.md",
    "summary": "앞서 반려하신 견적이 12,500,000원으로 다시 왔습니다(+3,200,000원 변동). 금액이 바뀐 새 사실이라 다시 검토를 요청합니다.",
    "reason_code": "QUOTE_OVER_LIMIT_MATERIAL_CHANGE",
    "amount_krw": 12500000,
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
gate=judge result=pass reason=QUOTE_OVER_LIMIT_MATERIAL_CHANGE model=offline:reference-judge/strong llm_calls=1
gate=verify result=pass llm_calls=0
gate=deliver result=immediate reason=QUOTE_OVER_LIMIT_MATERIAL_CHANGE llm_calls=0
gate=approval result=defer llm_calls=0
```
