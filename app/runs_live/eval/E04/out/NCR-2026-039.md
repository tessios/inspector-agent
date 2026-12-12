# NCR-2026-039 조치계획 초안

> 자동 초안입니다. 상신·시행 전 검사원 확인이 필요합니다. 근거: ncr_log.csv · inspection_schedule.ics · wps_registry.json

| 항목 | 값 | 근거 |
|---|---|---|
| NCR | NCR-2026-039 (B) | ncr_log.csv |
| 기한 | 2026-12-18 (D-9) | ncr_log.csv due_date |
| 설비 | T-1301 (압력용기) | ncr_log.csv equipment_tag |
| 기준 | API 650 7.3 | ncr_log.csv spec_ref |
| 상태 | OPEN / 수압시험 전 보수 계획 수립 중 | ncr_log.csv status·disposition |

## 조치 순서
1) 12/17 보수용접(WPS-2026-07, 두께 12-25mm 범위)
2) 12/18 10:00 RT 일정에 재검사 결합 (기존 일정 UID 유지, SEQUENCE +1)
3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 재검사 재요청

## 인용 근거
- samples/ncr_log.csv#NCR-2026-039 (row 9): "ncr_id=NCR-2026-039 | project_code=PJT-A | equipment_tag=T-1301 | severity=B | raised_date=2026-12-04 | due_date=2026-12-20 | status=OPEN | closed_date= | disposition=수압시험 전 보수 계획 수립 중 | owner=park.mj | spec_ref=API 650 7.3 | description=탱크 바닥판 용접 비드 형상 불량 | doc_ref=ncr/2026/NCR-2026-039.pdf"
- revisions/NCR-2026-039#latest (due_date): ""due_date": "2026-12-18""

## 확인이 필요한 것
- 보수용접 완료 시각과 RT 촬영 가능 시간(야드 혼잡도)
- 첨부 도면·NDT 절차서 개정 여부
