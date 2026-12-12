# NCR-2026-038 조치계획 초안

> 자동 초안입니다. 상신·시행 전 검사원 확인이 필요합니다. 근거: ncr_log.csv · inspection_schedule.ics · wps_registry.json

| 항목 | 값 | 근거 |
|---|---|---|
| NCR | NCR-2026-038 (C) | ncr_log.csv |
| 기한 | 2026-12-18 (D-9) | ncr_log.csv due_date |
| 설비 | P-1205 (압력용기) | ncr_log.csv equipment_tag |
| 기준 | ASME B31.3 335 | ncr_log.csv spec_ref |
| 상태 | OPEN / 스풀 교체 검토 중 | ncr_log.csv status·disposition |

## 조치 순서
1) 12/17 보수용접(WPS-2026-11, 두께 3-12mm 범위)
2) 12/15 13:30 RT 일정에 재검사 결합 (기존 일정 UID 유지, SEQUENCE +1)
3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 재검사 재요청

## 인용 근거
- samples/ncr_log.csv#NCR-2026-038 (row 8): "ncr_id=NCR-2026-038 | project_code=PJT-A | equipment_tag=P-1205 | severity=C | raised_date=2026-12-03 | due_date=2026-12-22 | status=OPEN | closed_date= | disposition=스풀 교체 검토 중 | owner=kim.gs | spec_ref=ASME B31.3 335 | description=지지대 간격 기준 초과 | doc_ref=ncr/2026/NCR-2026-038.pdf"
- revisions/NCR-2026-038#latest (due_date): "2026-12-18"

## 확인이 필요한 것
- 보수용접 완료 시각과 RT 촬영 가능 시간(야드 혼잡도)
- 첨부 도면·NDT 절차서 개정 여부
