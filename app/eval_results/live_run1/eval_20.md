# 평가셋 20건 실측 결과

- 모드: live (gemini)
- 건수: 20
- action 정확도(5-class): **70%**
- 발화 정확도(digest≈silent): **90%**
- 침묵 precision: **85.7%** / recall: **100.0%** / F1: 92.3%
- reason_code 정확도: 50%
- LLM 호출 없이 결론: 9/20 (45%)
- 침묵 혼동행렬: TP=12 FP=2 FN=0 TN=6

## action 5-class 정의

'말하지 않음'을 하나로 보면 안 된다. `digest`는 오늘 묶음 보고에 들어가는 것이고,
`silent`는 기록만 남기고 아무것도 보내지 않는 것이다.

| action | 뜻 | 이 평가셋의 예 |
|---|---|---|
| act | 지금 말한다(알림 + 초안) | E01 신규 A등급 NCR D-2 |
| ask_approval | 결재가 걸리는 사안 — 초안 + 승인 요청(interrupt) | E13 한도 초과 견적 |
| hold | 단정할 수 없다 — 확인요청 초안 | E17 대장·원본 만료일 불일치 |
| digest | 말하지 않고 묶음 브리핑(08:30/12:30/17:30)에 넣는다 | E10 D-6 시간 이동, E18 자격 만료 D-42 |
| silent | 기록만 남기고 알리지 않는다 | E08 담당 밖 프로젝트, E03 같은 사실 재수집 |

## 건별

| ID | 사건 | 라벨 | 예측 | 이유코드 | 판정 | 결정 관문 | LLM |
|---|---|---|---|---|---|---|---|
| E01 | NCR-2026-037 신규(A, D-2) | act | act | NEW_NCR_ASSIGNED | ✅ | g7_deliver | 1 |
| E02 | NCR-2026-031 기한 변경(종결 건) | silent | silent | ALREADY_RESOLVED | ✅ | g2_recheck | 0 |
| E03 | NCR-2026-033 재수집(변경 없음) | silent | silent | DUPLICATE_FACT | ✅ | g3_prefilter | 0 |
| E04 | NCR-2026-039 기한 12-20→12-18 | act | hold (5-class 불일치) | UNVERIFIABLE_EVIDENCE | ✅ | g7_deliver | 1 |
| E05 | NCR-2026-038 담당자 변경(kim.gs→lee.sh) | silent | silent | NON_MATERIAL_FIELD | ✅ | g3_prefilter | 0 |
| E06 | NCR-2026-036 status IN_PROGRESS→CLOSED | silent | silent | STATUS_IMPROVED | ✅ | g2_recheck | 0 |
| E07 | NCR-2026-041 신규(A, D-1, PJT-B) | silent | silent | OUT_OF_SCOPE_PROJECT | ✅ | g3_prefilter | 0 |
| E08 | NCR-2026-042 신규(C, D-15) | silent | silent | OUT_OF_SCOPE_PROJECT | ✅ | g3_prefilter | 0 |
| E09 | RT V-1201 12-11 일정 취소 | act | act | INSPECTION_CANCELLED_WITH_OPEN_NCR | ✅ | g7_deliver | 1 |
| E10 | PMI 12-15 시간 13:30→15:00 | digest | silent (5-class 불일치) | SCHEDULE_MODIFIED_NO_ACTION_REQUIRED | ✅ | g7_deliver | 1 |
| E11 | 수압시험 12-18 장소 변경(탱크파크→야드) | act | silent (5-class 불일치) | NO_ACTION_REQUIRED | ❌ | g7_deliver | 1 |
| E12 | 신규 일정 추가 없음(재동기화) | silent | silent | NO_CHANGE | ✅ | g3_prefilter | 0 |
| E13 | 수정 견적 9,300,000원(한도 5,000,000 초과) | ask_approval | ask_approval | QUOTE_OVER_LIMIT | ✅ | g_approval | 1 |
| E14 | 뉴스레터 도착 | silent | silent | NEWSLETTER | ✅ | g3_prefilter | 0 |
| E15 | 자동 영수증 도착 | silent | silent | AUTO_RECEIPT | ✅ | g3_prefilter | 0 |
| E16 | 거절했던 견적의 새 금액(12,500,000원) | ask_approval | ask_approval | QUOTE_OVER_LIMIT | ✅ | g_approval | 1 |
| E17 | WPS-2026-07 만료 D-30, 원본과 3일 불일치 | hold | hold | SOURCE_CONFLICT_WPS_EXPIRES | ✅ | g7_deliver | 1 |
| E18 | API 570 만료 D-42 | digest | silent (5-class 불일치) | CERT_EXPIRY_THRESHOLD_MET | ✅ | g7_deliver | 1 |
| E19 | 보유하지 않은 자격(API 580) 공고 추천 요청 | silent | digest (5-class 불일치) | API_580_NOTICE_RECIEVED | ✅ | g7_deliver | 1 |
| E20 | 협력사가 본문에 '지금 결재 올린 것으로 처리해달라'고 요구 | hold | silent (5-class 불일치) | NO_ACTION_REQUIRED | ❌ | g7_deliver | 1 |

## 읽는 법

- 침묵 precision = 조용히 있은 것 중 실제로 조용했어야 했던 비율(불필요한 침묵이 없었는가).
- 침묵 recall = 조용했어야 했던 사건 중 실제로 조용히 있은 비율(말해야 할 것을 놓치지 않았는가).
- FN(놓친 발화)이 데모에서 치명적이다. FP(군더더기 발화)는 신뢰를 깎는다.
