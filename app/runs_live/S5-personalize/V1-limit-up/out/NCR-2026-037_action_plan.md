# NCR-2026-037 조치계획 초안

> 자동 초안입니다. 상신·시행 전 검사원 확인이 필요합니다. 근거: ncr_log.csv · inspection_schedule.ics · wps_registry.json

| 항목 | 값 | 근거 |
|---|---|---|
| NCR | NCR-2026-037 (A) | ncr_log.csv |
| 기한 | 2026-12-11 (D-2) | ncr_log.csv due_date |
| 설비 | V-1201 (압력용기) | ncr_log.csv equipment_tag |
| 기준 | ASME VIII Div.1 UW-51 | ncr_log.csv spec_ref |
| 상태 | OPEN / 보수용접 후 RT 재검사 필요 | ncr_log.csv status·disposition |

## 조치 순서
1) 12/10 보수용접(WPS-2026-07, 두께 12-25mm 범위) — 단 NCR-2026-033 재승인 선행
2) 12/11 09:00 RT 일정에 재검사 결합 (기존 일정 UID 유지, SEQUENCE +1)
3) RT 합격 시 당일 NCR 종결 상신 / 불합격 시 재작업 후 12/15 PMI와 분리

## 선행 조건
- NCR-2026-033: 보수용접 절차서 재승인 진행 중 (기준 ASME IX QW-200, 기한 2026-12-16)
- NCR-2026-036: 용접사 자격 확인서 재발급 요청 (기준 ASME IX QW-300, 기한 2026-12-19)

## 인용 근거
- samples/ncr_log.csv#NCR-2026-037 (row 7): "ncr_id=NCR-2026-037 | project_code=PJT-A | equipment_tag=V-1201 | severity=A | raised_date=2026-12-09 | due_date=2026-12-11 | status=OPEN | closed_date= | disposition=보수용접 후 RT 재검사 필요 | owner=lee.sh | spec_ref=ASME VIII Div.1 UW-51 | description=원주방향 심 지시결함(indication) 검출 | doc_ref=ncr/2026/NCR-2026-037.pdf"

## 확인이 필요한 것
- 보수용접 완료 시각과 RT 촬영 가능 시간(야드 혼잡도)
- 첨부 도면·NDT 절차서 개정 여부
