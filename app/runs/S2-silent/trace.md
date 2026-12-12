# 실행 기록 — S2-silent

- 제목: 침묵 — 이미 종결된 NCR의 기한 변경과 같은 사실의 중복 알림
- 시계: 2026-12-09T21:10:00+09:00 (Asia/Seoul)
- 모드: offline-fixture
- 실행 폴더: `./app/runs/S2-silent`

## 요약

- 이벤트 2건 / 판단 호출 0회 / 산출물 0건
- 행동 분포: {'silent': 2}

## S2a-resolved — silent / ALREADY_RESOLVED

- 입력: csv_row_changed · NCR-2026-031
- 판단 호출: 0회 (판단 노드 미도달 — 관문이 먼저 멈춤)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | pass | KIND_MODIFIED | kind=modified fields=['due_date'] material=True | 0 | 48 |
| g2_recheck | silent | ALREADY_RESOLVED | status=CLOSED closed_date=2026-12-08 (수집본과 원문 불일치) | 0 | 2 |

```json
{
  "action": "silent",
  "reason_code": "ALREADY_RESOLVED",
  "reason_ko": "NCR-2026-031은 2026-12-08 종결되었습니다. 기한 변경으로 보이지만 종결 기록이 원문에 있어 알리지 않습니다.",
  "importance": "none",
  "evidence": [
    {
      "source": "samples/ncr_log.csv#NCR-2026-031",
      "locator": "status",
      "quote": "CLOSED"
    },
    {
      "source": "samples/ncr_log.csv#NCR-2026-031",
      "locator": "closed_date",
      "quote": "2026-12-08"
    }
  ],
  "output": null,
  "not_claimed": [],
  "side_observations": [],
  "next_step_for_user": null,
  "approval_tool": null
}
```


관문 로그:

```
gate=collect result=pass reason=KIND_MODIFIED llm_calls=0
gate=recheck result=silent reason=ALREADY_RESOLVED llm_calls=0
```

## S2b-duplicate — silent / DUPLICATE_FACT

- 입력: scheduled_rescan · NCR-2026-033
- 판단 호출: 0회 (판단 노드 미도달 — 관문이 먼저 멈춤)

| 관문 | 결과 | 사유 | 비고 | LLM | ms |
|---|---|---|---|---|---|
| g1_collect | stop | KIND_EMPTY | kind=empty fields=[] material=False | 0 | 9 |
| g3_prefilter | silent | DUPLICATE_FACT | fingerprint NCR-2026-033/due_soon/2026-12-16 가 2026-12-09T09:00 알림 이력에 있음 | 0 | 7 |

```json
{
  "action": "silent",
  "reason_code": "DUPLICATE_FACT",
  "reason_ko": "같은 사실을 이미 알렸습니다. 새 정보가 없습니다.",
  "importance": "none",
  "evidence": [
    {
      "source": "store/alerts.sqlite#alert-0007",
      "locator": "fingerprint",
      "quote": "NCR-2026-033|due_soon|2026-12-16"
    }
  ],
  "output": null,
  "not_claimed": [],
  "side_observations": [],
  "next_step_for_user": null,
  "approval_tool": null
}
```


관문 로그:

```
gate=collect result=stop reason=KIND_EMPTY llm_calls=0
gate=prefilter result=silent reason=DUPLICATE_FACT llm_calls=0
```
