# NCR-2026-040 조치계획 초안

> 자동 초안입니다. 상신·시행 전 검사원 확인이 필요합니다. 근거: ncr_log.csv · inspection_schedule.ics · wps_registry.json

| 항목 | 값 | 근거 |
|---|---|---|
| NCR | NCR-2026-040 (C) | ncr_log.csv |
| 기한 | 2026-12-21 (D-15) | ncr_log.csv due_date |
| 설비 | V-1105 (압력용기) | ncr_log.csv equipment_tag |
| 기준 | ASME VIII Div.1 UG-93 | ncr_log.csv spec_ref |
| 상태 | OPEN / 자재 재검사 일정 조율 중 | ncr_log.csv status·disposition |

## 조치 순서
1) 12/20 보수용접(WPS-2026-07, 두께 12-25mm 범위)
2) RT 재검사 일정 신규 요청 (기존 슬롯 없음)
3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 재검사 재요청

## 인용 근거
- samples/ncr_log.csv#NCR-2026-040 (row 10): "ncr_id=NCR-2026-040 | project_code=PJT-A | equipment_tag=V-1105 | severity=C | raised_date=2026-12-05 | due_date=2026-12-23 | status=OPEN | closed_date= | disposition=자재 재검사 일정 조율 중 | owner=kim.gs | spec_ref=ASME VIII Div.1 UG-93 | description=보강재 성적서 누락 | doc_ref=ncr/2026/NCR-2026-040.pdf"
- revisions/NCR-2026-040#latest (due_date): ""due_date": "2026-12-21""

## 확인이 필요한 것
- 보수용접 완료 시각과 RT 촬영 가능 시간(야드 혼잡도)
- 첨부 도면·NDT 절차서 개정 여부
