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
- samples/ncr_log.csv#NCR-2026-041 (due_date): "2026-12-10"
- samples/ncr_log.csv#NCR-2026-041 (spec_ref): "ASME VIII Div.1 UW-16"
- samples/wps_registry.json#WPS-2026-07 (expires): "2027-01-08"

## 확인이 필요한 것
- 보수용접 완료 시각과 RT 촬영 가능 시간(야드 혼잡도)
- 첨부 도면·NDT 절차서 개정 여부
