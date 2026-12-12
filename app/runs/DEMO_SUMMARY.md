# 5대 시나리오 실행 요약

## S1-act-ncr — 행동 — 신규 A등급 NCR이 기한 D-2로 들어오면 조치계획 초안을 만든다

- 이벤트 1 · 판단 호출 1 · 산출물 1
- 행동 분포 `{'act': 1}`

| 이벤트 | action | reason_code | llm | 산출물 |
|---|---|---|---|---|
| S1-act-ncr | act | NEW_NCR_DUE_SOON | 1 | out/NCR-2026-037_action_plan.md |

## S2-silent — 침묵 — 이미 종결된 NCR의 기한 변경과 같은 사실의 중복 알림

- 이벤트 2 · 판단 호출 0 · 산출물 0
- 행동 분포 `{'silent': 2}`

| 이벤트 | action | reason_code | llm | 산출물 |
|---|---|---|---|---|
| S2a-resolved | silent | ALREADY_RESOLVED | 0 | - |
| S2b-duplicate | silent | DUPLICATE_FACT | 0 | - |

## S3-hold — 보류 — 원본과 대장이 어긋나면 단정하지 않고 '확인 필요'로 멈춘다

- 이벤트 1 · 판단 호출 1 · 산출물 1
- 행동 분포 `{'hold': 1}`

| 이벤트 | action | reason_code | llm | 산출물 |
|---|---|---|---|---|
| S3-hold | hold | SOURCE_CONFLICT | 1 | out/WPS-2026-07_verification_request.md |

## S4-approval-reject — 거절 — 승인 요청서 초안을 올렸어도 거절되면 기록하고 다시 알리지 않는다

- 이벤트 3 · 판단 호출 2 · 산출물 2
- 행동 분포 `{'ask_approval': 2, 'silent': 1}`

| 이벤트 | action | reason_code | llm | 산출물 |
|---|---|---|---|---|
| S4-approval-reject-step1 | ask_approval | QUOTE_OVER_LIMIT | 1 | out/Q-2026-118_Rev2_approval_request.md |
| S4-approval-reject-step3 | silent | SUPPRESSED_AFTER_REJECT | 0 | - |
| S4-approval-reject-step4 | ask_approval | QUOTE_OVER_LIMIT_MATERIAL_CHANGE | 1 | out/Q-2026-118_Rev3_approval_request.md |

## S5-personalize — 개인화

| variant | event | action | reason_code | expected | match |
|---|---|---|---|---|---|
| V0-baseline | quote_rev2 | ask_approval | QUOTE_OVER_LIMIT | ask_approval | ✅ |
| V0-baseline | NCR-2026-037 | act | NEW_NCR_DUE_SOON | act | ✅ |
| V0-baseline | NCR-2026-041 | silent | OUT_OF_SCOPE_PROJECT | silent | ✅ |
| V0-baseline | API-570 renewal | digest | CERT_RENEWAL_SOON | digest | ✅ |
| V1-limit-up | quote_rev2 | silent | NO_APPROVAL_NEEDED | silent | ✅ |
| V1-limit-up | NCR-2026-037 | act | NEW_NCR_DUE_SOON | act | ✅ |
| V1-limit-up | NCR-2026-041 | silent | OUT_OF_SCOPE_PROJECT | silent | ✅ |
| V1-limit-up | API-570 renewal | digest | CERT_RENEWAL_SOON | digest | ✅ |
| V2-project-switch | quote_rev2 | silent | OUT_OF_SCOPE_PROJECT | silent | ✅ |
| V2-project-switch | NCR-2026-037 | silent | OUT_OF_SCOPE_PROJECT | silent | ✅ |
| V2-project-switch | NCR-2026-041 | act | NEW_NCR_DUE_SOON | act | ✅ |
| V2-project-switch | API-570 renewal | digest | CERT_RENEWAL_SOON | digest | ✅ |
| V3-cert-removed | quote_rev2 | ask_approval | QUOTE_OVER_LIMIT | ask_approval | ✅ |
| V3-cert-removed | NCR-2026-037 | act | NEW_NCR_DUE_SOON | act | ✅ |
| V3-cert-removed | NCR-2026-041 | silent | OUT_OF_SCOPE_PROJECT | silent | ✅ |
| V3-cert-removed | API-570 renewal | silent | NOT_QUALIFIED | silent | ✅ |
