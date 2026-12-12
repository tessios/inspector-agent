# 개인화 비교 — 같은 사건, 다른 프로필

| variant | event | action | reason_code | model | expected | match | artifact |
|---|---|---|---|---|---|---|---|
| V0-baseline | quote_rev2 | ask_approval | QUOTE_OVER_LIMIT | strong | ask_approval | ✅ | out/Q-2026-118_Rev2_approval_request.md |
| V0-baseline | NCR-2026-037 | act | NEW_NCR_DUE_SOON | cheap | act | ✅ | out/NCR-2026-037_action_plan.md |
| V0-baseline | NCR-2026-041 | silent | OUT_OF_SCOPE_PROJECT | - | silent | ✅ | - |
| V0-baseline | API-570 renewal | digest | CERT_RENEWAL_SOON | cheap | digest | ✅ | - |
| V1-limit-up | quote_rev2 | silent | NO_APPROVAL_NEEDED | strong | silent | ✅ | - |
| V1-limit-up | NCR-2026-037 | act | NEW_NCR_DUE_SOON | cheap | act | ✅ | out/NCR-2026-037_action_plan.md |
| V1-limit-up | NCR-2026-041 | silent | OUT_OF_SCOPE_PROJECT | - | silent | ✅ | - |
| V1-limit-up | API-570 renewal | digest | CERT_RENEWAL_SOON | cheap | digest | ✅ | - |
| V2-project-switch | quote_rev2 | silent | OUT_OF_SCOPE_PROJECT | - | silent | ✅ | - |
| V2-project-switch | NCR-2026-037 | silent | OUT_OF_SCOPE_PROJECT | - | silent | ✅ | - |
| V2-project-switch | NCR-2026-041 | act | NEW_NCR_DUE_SOON | cheap | act | ✅ | out/NCR-2026-041_action_plan.md |
| V2-project-switch | API-570 renewal | digest | CERT_RENEWAL_SOON | cheap | digest | ✅ | - |
| V3-cert-removed | quote_rev2 | ask_approval | QUOTE_OVER_LIMIT | strong | ask_approval | ✅ | out/Q-2026-118_Rev2_approval_request.md |
| V3-cert-removed | NCR-2026-037 | act | NEW_NCR_DUE_SOON | cheap | act | ✅ | out/NCR-2026-037_action_plan.md |
| V3-cert-removed | NCR-2026-041 | silent | OUT_OF_SCOPE_PROJECT | - | silent | ✅ | - |
| V3-cert-removed | API-570 renewal | silent | NOT_QUALIFIED | cheap | silent | ✅ | - |

일치 16 / 16

프로필 한 줄만 바꿨고 코드는 그대로다. 바뀐 것은 판단 입력(한도·담당 프로젝트·보유 자격)뿐이다.