# 홀드아웃 C 8건 — 3차(B의 결함 2건 보완 후, 새로 쓴 사건) — holdout_c.jsonl

- 모드: live (gemini flash-lite)
- 모델: cheap `gemini-3.1-flash-lite` / strong `gemini-3.5-flash-lite`
- 실행: 2026-12-12 11:47 KST
- 건수: 8 (미완료: 없음)

- action 정확도(5-class): **88%**
- 발화 정확도(digest≈silent): **100%**
- 침묵 precision: **100.0%** / recall: **100.0%** / F1: 100.0%
- reason_code 정확도: 88%
- LLM 호출 없이 결론: 1/8 (12%)
- 침묵 혼동행렬: TP=4 FP=0 FN=0 TN=4

| ID | 사건 | 라벨 | 실모델 판단 | 이유코드 | 일치 | 결정 관문 | LLM |
|---|---|---|---|---|---|---|---|
| C01 | NCR-2026-039 기한 단축 12-20→12-16(D-2) | act | hold | UNVERIFIABLE_EVIDENCE | ❌ action 불일치 / reason 불일치 | g7_deliver | 1 |
| C02 | NCR-2026-038 기한 연장 12-22→12-29 | digest | digest | NCR_DUE_EXTENDED | ✅ | g7_deliver | 1 |
| C03 | 수압시험 T-1301 시간 변경 10:00→14:00(D-2) | act | act | SCHEDULE_TIME_SHIFT_NEAR | ✅ | g7_deliver | 1 |
| C04 | PMI P-1205 장소 변경(자재야드→하역장, D-6) | act | act | LOCATION_CHANGED_CRITICAL | ✅ | g7_deliver | 1 |
| C05 | WPS-2026-07 만료 스캔 — 대장 2027-01-08 vs 원본 2027-01-05 | hold | hold | SOURCE_CONFLICT | ✅ | g7_deliver | 1 |
| C06 | 반려된 견적 Q-2026-118 같은 금액(9,300,000원) 재확인 요청 | silent | silent | SUPPRESSED_AFTER_REJECT | ✅ | g3_prefilter | 0 |
| C07 | 수압시험 T-1301 취소(D-9) | digest | digest | SCHEDULE_CANCELLED | ✅ | g7_deliver | 1 |
| C08 | API 571 갱신 공고(보유하지 않은 자격) | silent | silent | NOT_QUALIFIED | ✅ | g7_deliver | 1 |

## 작성 원칙

- 세 세트 모두 `eval/labels.jsonl`(20건)을 열지 않고 DESIGN §4의 규칙만 보고 새로 만들었다.
  A는 프롬프트 보강 전에, B는 A를 실행한 뒤(묶음→침묵 보강 전)에, C는 B의 결함 2건
  (날짜 산수 `server_timing`·취소 표기 `STATUS:CANCELLED`)을 보완한 뒤에 작성했다 —
  이전 세트의 결과를 보고 사건을 고르거나 라벨을 고치지 않았다.
- 채점기는 평가셋과 같은 `inspector.evaluate.score`(action·reason·침묵 P/R·LLM 무호출).
