# None 조치계획 초안

> 자동 초안입니다. 상신·시행 전 검사원 확인이 필요합니다. 근거: ncr_log.csv · inspection_schedule.ics · wps_registry.json

| 항목 | 값 | 근거 |
|---|---|---|
| NCR | None (None) | ncr_log.csv |
| 기한 | None (기한 미상) | ncr_log.csv due_date |
| 설비 | None (압력용기) | ncr_log.csv equipment_tag |
| 기준 | None | ncr_log.csv spec_ref |
| 상태 | CANCELLED / None | ncr_log.csv status·disposition |

## 조치 순서
1) 미정 보수용접 — 단 NCR-2026-033 재승인 선행
2) RT 재검사 일정 신규 요청 (기존 슬롯 없음)
3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 재검사 재요청

## 선행 조건
- NCR-2026-033: 보수용접 절차서 재승인 진행 중 (기준 ASME IX QW-200, 기한 2026-12-16)
- NCR-2026-036: 용접사 자격 확인서 재발급 요청 (기준 ASME IX QW-300, 기한 2026-12-19)

## 인용 근거
- revisions/pjt-a-rt-1201-20261211@inspector.sample#latest (status): ""status": "CANCELLED""
- samples/inspection_schedule.ics#pjt-a-rt-1201-20261211@inspector.sample (SUMMARY): "SUMMARY: [RT] V-1201 원주방향 심 검사"

## 확인이 필요한 것
- 보수용접 완료 시각과 RT 촬영 가능 시간(야드 혼잡도)
- 첨부 도면·NDT 절차서 개정 여부
