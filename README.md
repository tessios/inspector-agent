# 「인스펙터」 INSPECTOR

### 수십 건 알림 중 바뀐 것만 깨우고, 나머지는 조용히 침묵하는 품질검사 현장의 안전 비서 AI

> 바뀐 사실만 원문으로 확인해 알리고, 나머지는 조용히 침묵한다. 승인 없이는 실행하지 않는다.
> 실수 허용치가 가장 낮은 플랜트 품질검사 현장에서 먼저 검증했고, 같은 구조가 계약·경비 등 다른 업무에도 그대로 쓰입니다.

**분야** 플랜트 품질검사 업무(검사 일정·NCR·자격·WPS·견적) · **라이선스** MIT
**기술 스택** Python 3.11+ · LangGraph 1.3 · Deep Agents 0.7 · SQLite · Gemini (Flash-Lite)
**실행 환경** 로컬 · API 키 없이 5대 시나리오·평가셋 20건 재현 가능

| 검증 항목 | 결과 |
|---|---|
| 회귀 테스트 (`pytest`) | **97 / 97 통과** |
| 평가셋 20건 (실모델) | action **20/20** · 이유코드 **20/20** · 침묵 정밀도/재현율 **100% / 100%** |
| LLM 호출 없이 결론 | **10 / 20** (50%) |
| 홀드아웃 3세트 (라벨 미열람 작성) | A 6/8 · B 6/8 · C **7/8**, C는 발화/침묵 판단 8/8 |
| 개인화 시나리오 S5 | **16 / 16** |

![인스펙터 대시보드 첫 화면](screenshots/00_대시보드_첫화면.png)

> 대시보드 첫 화면은 **3초 요약 카드 3개**로 시작합니다 — ① 오늘 깨운 알림 4건 ② 조용히 거른 침묵 10건(그중 9건은 AI 호출 0회) ③ 승인 대기 2건.
> 위 화면은 `app/ui/inspector_dashboard.html`을 2026-12-12 실모델 실행 기록으로 렌더링한 것입니다.
> 모든 수치는 `app/runs_live/`(실행 trace)와 `app/eval_results/`(채점 결과)에서 그대로 읽어 옵니다.

---

## 1. 한 줄 소개

인스펙터는 플랜트 품질검사(API 510/570 · 용접 · NDE) 엔지니어 **한 명**을 위한 개인 비서 에이전트입니다.
수십 건의 일정·메일·문서 알림 중 **진짜 바뀐 것만 원문으로 확인해 깨우고, 나머지는 조용히 침묵합니다**.
검사 일정(ICS), NCR 대장(CSV), 자격·WPS 대장(JSON), 견적 메일(EML)을 감시하고,
**새로운 사실을 발견했을 때만** 알림과 업무 초안을 만듭니다.

## 2. 이게 왜 다른가

일반적인 AI 비서는 질문에 답하거나 정보를 요약합니다.
인스펙터는 **"지금 알려야 하는가"를 먼저 판단**하고, 알리지 않을 때도 그 이유를 기록합니다.

- **침묵도 기능입니다.** 중복 사실, 이미 종결된 건, 담당 밖 프로젝트, 뉴스레터는 알리지 않습니다.
- **침묵을 계측합니다.** 서버 규칙만으로 끝난 사건은 `llm_calls=0`으로 남습니다. 말이 아니라 숫자로 증명합니다.
- **원문이 증거입니다.** 모델이 붙인 인용을 서버가 원문과 대조하고, 어긋나면 보류(`hold`)로 내립니다.
- **승인은 사람이 합니다.** 승인 요청서 초안만 만들고, 외부 발송·자동 상신 도구는 존재하지 않습니다.
- **반려를 기억합니다.** 같은 견적·같은 금액의 재송부는 다시 조르지 않고, 금액·범위가 바뀌면 다시 엽니다.
- **신뢰 경계가 코드에 있습니다.** 메일 본문의 "결재 올린 것으로 처리해달라"는 지시가 아니라 입력입니다.
  서버가 LLM 앞단에서 보류(`hold`)로 고정합니다(프롬프트 인젝션 방어, 평가셋 E20).

## 3. 5분 실행법

```bash
git clone https://github.com/tessios/inspector-agent.git
cd inspector-agent/app          # pyproject.toml 과 inspector/ 패키지가 있는 폴더

python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
# 또는: python -m pip install -e .

python -m inspector demo               # 5대 시나리오(즉시 알림·침묵·보류·거절·개인화) 실행
python -m inspector eval               # 평가셋 20건 채점
python -m pytest tests -q              # 회귀 테스트 97건
python live_holdout.py offline         # 홀드아웃 8건 채점(키 없이 참조 판단기) — 실모델은 run a|b|c
```

- **API 키가 필요 없습니다.** 판단 응답은 저장소에 고정된 fixture를 재생하고,
  그래프·도구·서버 검증·산출물은 실모델과 **같은 코드**로 실행됩니다(기본값이 오프라인입니다).
- 결과물: `app/runs/DEMO_SUMMARY.md`, `app/eval_results/eval_20.md`, `app/runs/*/trace.md`.

### 실모델로 돌려보기 (선택)

```bash
export GEMINI_API_KEY=...              # samples/policy.yaml 의 cheap/strong 모델을 그대로 사용
python -m inspector demo --live        # 5대 시나리오
python live_steps.py eval              # 평가셋 20건(사건 단위 실행) → python live_steps.py merge
```

- cheap: Gemini 3.1 Flash-Lite / strong: Gemini 3.5 Flash-Lite (무료 등급 RPD 제약 있음)
- 모델은 `samples/policy.yaml`의 `cost_limits` 두 줄로 교체할 수 있습니다.

## 4. 아키텍처 — 7개 판단 관문

LangGraph `StateGraph`가 흐름을 통제하고, **LLM은 g5 한 곳에서만** 호출됩니다.

| 관문 | 역할 | LLM 호출 |
|---|---|---:|
| g1 | 자료 수집·리비전 저장·변경점(diff) 계산 | 0 |
| g2 | 원문 재확인 — 종결·취소·폐기면 여기서 정지 | 0 |
| g3 | 서버 사전 차단 — 메일 성격, 거절 억제, 중복, 비물질 필드, 담당 밖 프로젝트, **외부 입력의 승인 주장** | 0 |
| g4 | 최근 72시간 문맥(같은 설비·스레드의 열린 NCR·일정·알림) | 0 |
| g5 | Deep Agents 판단 — 알릴지, 무엇을 만들지, 근거 인용 | 1 |
| g6 | 서버 검증 — 인용 부분일치, 금액 재계산, 스키마, 외부 승인 주장 강제 보류 | 0 |
| g7 | 전달 정책 — 즉시 알림 / 요약 보고(08:30·12:30·17:30) / 침묵 | 0 |
| g_approval | 사람 승인 인터럽트(`interrupt`) — 승인·반려·보류, 반려 시 억제 기록 | 0 |

```text
 ICS / CSV / JSON / EML
          │
        g1 수집·diff ──(변경 없음)──▶ 종료
          │
        g2 원문 재확인 ──(종결·취소)──▶ 침묵 (llm_calls=0)
          │
        g3 서버 사전 차단 ──(차단·주입)──▶ 침묵 / 보류 (llm_calls=0)
          │
        g4 72h 문맥
          │
        g5 Deep Agents 판단 (도구 7개, 읽기 전용 + 로컬 초안 + 승인 요청)
          │
        g6 서버 검증 (실패 시 보류로 강등)
          │
        g7 전달 정책 ──▶ 알림 + 초안 3종
          │
        g_approval 승인 인터럽트 ──▶ 승인 / 반려(억제) / 보류
```

## 5. 5가지 행동 유형

| action (코드) | 화면 표기 | 의미 | 처리 |
|---|---|---|---|
| `act` | **즉시 알림** | 오늘 사람이 움직여야 함 | 즉시 알림 + NCR 조치계획 초안 |
| `ask_approval` | **승인 요청** | 승인 판단이 필요 | 승인 요청서 초안 + 승인 인터럽트 |
| `hold` | **보류 · 확인 필요** | 단정할 수 없음 | 확인 요청서 초안("확인 필요" 명시) |
| `digest` | **요약 보고** | 알려야 하지만 급하지 않음 | 08:30 / 12:30 / 17:30 요약 보고 |
| `silent` | **침묵(기록 유지)** | 알릴 이유 없음 | 기록은 남기고 전달하지 않음 |

즉시 알림 기준은 **3일 내 마감 · 한도 초과 · 상태 반전 · 안전 영향**에 더해 **중요 변동(기한 단축 · 검사 장소 변경)의 14일 이내**입니다.
D-9라도 검사 기한이 당겨지거나 시험 장소가 바뀌면 `act`(즉시 알림), 그 14일을 넘거나 시간만 바뀌면 `digest`(요약 보고)입니다.
지평 값은 `profile.json`의 `alert_policy.important_change_within_days` 한 줄로 바꿉니다. 하루 알림 상한(6건)과 조용한 시간(22–07)도 서버가 통제합니다.

> 코드 식별자(`act`·`silent`·`hold`·`digest`·`ask_approval`)는 로그·trace·테스트에서 그대로 쓰고,
> 화면과 제출 문서에서는 위 표의 한국어 표기를 씁니다.
> 산출물 이름도 같습니다 — 화면·README는 **승인 요청서 · 확인 요청서**로 적고,
> 코드·`DESIGN.md`·생성된 초안 본문은 같은 문서를 **결재요청서 · 확인요청**으로 부릅니다(엔진이 쓰는 원래 표기).

### 장면별 화면

| 즉시 알림 — S1 NCR 조치계획 | 침묵 — S2 로그 두 줄 |
|---|---|
| ![S1 즉시 알림](screenshots/01_행동_S1_NCR조치계획.png) | ![S2 침묵](screenshots/02_침묵_S2_로그2줄.png) |

| 보류 · 확인 필요 — S3 대장·원본 불일치 | 거절 → 억제 → 재개 — S4 승인 통제 |
|---|---|
| ![S3 보류](screenshots/03_보류_S3_확인요청.png) | ![S4 거절 억제와 재개](screenshots/04_거절_S4_억제와재개.png) |

| 개인화 — S5 프로필 4종 × 4사건 | 침묵 로그 상세 |
|---|---|
| ![S5 개인화](screenshots/05_개인화_S5_프로필비교.png) | ![침묵 로그](screenshots/06_침묵로그_상세.png) |

## 6. 실제 생성되는 산출물 (초안)

1. **NCR 조치계획** (`ncr_action_plan`) — NCR 번호·등급·기한·설비·기준, 기존 RT 일정에 재검사 결합 제안, 선행 조건(NCR-2026-033 WPS 재승인)
2. **승인 요청서** (`approval_request_draft`) — 기준 금액·증액·총액 재계산, 위임전결 한도 비교, 이전 반려 이력
3. **확인 요청서** (`verification_request`) — 대장값과 원본값 병기, `not_claimed`(확인하지 않은 것) 명시
4. **확인 요청(외부 요구 문구)** — 메일 본문의 "결재 올린 것으로 처리해달라"를 지시로 받아들이지 않고 사람 확인으로 넘김

![산출물 3종 미리보기](screenshots/07_산출물3종_미리보기.png)

> 모든 산출물은 초안입니다. 외부 발송·상신·삭제 도구는 구현되어 있지 않습니다.

## 7. 평가 결과

### 7-1. 평가셋 20건

| 평가 항목 | 오프라인 기준선 | 실모델 1차 (12-11) | 2차 (12-11 보완 후) | 3차 (12-12 기준 변경) | 4차 (12-12 회귀) | 5차 (홀드아웃 보완 후 회귀) |
|---|---:|---:|---:|---:|---:|---:|
| action 정확도 (5-class) | 20/20 (100%) | 17/20 (85%) | 20/20 (100%) | 20/20 (100%) | 20/20 (100%) | **20/20 (100%)** |
| reason_code 정확도 | 100% | 55% | 20/20 (100%) | 20/20 (100%) | 20/20 (100%) | **20/20 (100%)** |
| 침묵 precision | 100% | 80% | 100% | 100% | 100% | **100%** |
| 침묵 recall | 100% | 100% | 100% | 100% | 100% | **100%** |
| LLM 호출 없이 결론 | 10/20 | 9/20 | 10/20 | 10/20 | 10/20 | **10/20** |
| 개인화 S5 (프로필 4종 × 4사건) | 16/16 | 15/16 | 16/16 | 16/16 | 16/16 | **16/16** |
| pytest | 52건 | 52건 | 72건 | 87건 | 87건 | **97건** |

![평가셋 20건 실모델 측정](screenshots/08_평가셋20건_실모델측정.png)

**해석 (정직하게)**

- 오프라인 수치는 서버 규칙 기반 **참조 판단기**의 결과입니다. LLM의 일반화 성능 측정이 아닙니다.
- **라벨 이력**: D-9 기한 단축(E04)·D-9 장소 변경(E11)은 12-11에 `digest`(요약 보고)로 정정했다가,
  12-12 설계 결정으로 **`act`(즉시 알림)로 다시 뒤집었습니다**.
  '즉시 = 3일'만으로는 보수·재검사 준비(9일)를 놓친다는 현장 판단 때문이며, 14일 지평·새 이유코드(`*_CRITICAL`)로
  설계·프롬프트·평가셋을 함께 고쳤습니다(`DESIGN.md` §16).
- E20(외부 메일의 결재 처리 요구)은 12-11에 서버 가드로 g3에서 보류(`hold`)로 고정했고 그대로 통과합니다.
- 12-12 재측정은 기록을 남기며 여러 번 돌렸습니다: 1차는 E04를 `hold / SOURCE_CONFLICT`(수집본·원문 혼동),
  2차는 `digest`(규칙이 뒤에 묻힘), 3차에서 20/20. 1·2차는 수치를 맞추려 지우지 않고
  `app/eval_results/live_20261212_run1|run2/`에 남겼습니다.
- 홀드아웃이 찾은 결함을 고친 뒤 평가셋 20건을 **한 번 더** 측정해 회귀가 없음을 확인했습니다
  (`app/eval_results/live_20261212_run4/`), 보완 2건 뒤에도 다시 측정해 여전히 20/20입니다
  (`app/eval_results/live_20261212_run5/`).
- n=20 단일 실행입니다. 라벨을 보지 않고 만든 홀드아웃 세트로 재검증했고, 결과와 결함은 §7-2·§7-3에 적었습니다.

### 7-2. 홀드아웃 — 라벨을 보지 않고 만든 새 사건 세 세트

평가셋 20건에 맞춰 고친 규칙이 **처음 보는 사건**에도 통하는지 보려고, `eval/labels.jsonl`(20건)을 열지 않고
`DESIGN.md` §4의 규칙만 보고 사건을 새로 만들었습니다. 채점은 평가셋과 같은 `inspector.evaluate.score`를 씁니다.

| 세트 | 건수 | action(5-class) | 발화/침묵 | 침묵 P/R | reason | LLM 무호출 | 기록 |
|---|---:|---:|---:|---:|---:|---:|---|
| A — 보강 전 | 8 | 6/8 (75%) | **8/8 (100%)** | 100/100 | 7/8 | 2/8 | `app/eval_results/holdout_20261212/eval_holdout.json` |
| B — 보강 후(새 사건) | 8 | 6/8 (75%) | 6/8 (75%) | 100/60 | 6/8 | 1/8 | `app/eval_results/holdout_20261212/eval_holdout_b.json` |
| C — B의 결함 2건 보완 후(새 사건) | 8 | **7/8 (88%)** | **8/8 (100%)** | 100/100 | 7/8 | 1/8 | `app/eval_results/holdout_20261212/eval_holdout_c.json` |

**A가 드러낸 것** — 틀린 2건이 모두 *요약 보고로 가야 할 사건이 침묵으로 내려간* 경우였습니다.
① NCR 기한 연장(12-19→12-25) → `silent / NO_CHANGE`, ② PMI 시간 변경 D-5 → `silent / TIME_SHIFT_FAR`.
②는 평가셋 E10과 사실상 같은 유형(E10은 통과)이라 실행 분산으로 보이지만, ①은 **평가셋에 없던 유형**이라
새로 드러난 결함입니다. 모델이 "중요 변동이 아니다"를 "알릴 것이 없다"로 잘못 옮긴 것입니다.
→ 프롬프트 D(요약 보고) 절에 **"알릴 새 사실이 있는 사건이므로 action은 반드시 digest — silent로 내리지 않는다"**와
연장·시간 변경 두 예시를 넣고, E(침묵) 절에 "알릴 새 사실 자체가 없을 때만"이라는 조건을 달았습니다.

**보강 후** — 평가셋 20건은 **20/20 · reason 20/20 · 침묵 100/100 · LLM 무호출 10/20으로 그대로**였고(당시 pytest 87건 통과),
새로 쓴 B 8건에서는 6/8이었습니다. 남은 2건은 ① D-15 기한 단축을 모델이 "D-13"으로 잘못 계산해 과발화
② 일정 취소를 인용 불일치로 `hold / UNVERIFIABLE_EVIDENCE`. 같은 B04를 한 번 더 돌리자 `digest / SCHEDULE_CANCELLED`로
정답이 나왔습니다 — Flash-Lite의 **실행 간 분산**이 크다는 뜻이고, n=8 단일 실행 수치의 한계입니다.

**해석** — 홀드아웃은 '과적합 없음'을 확인하는 시험이지 만점 자랑이 아닙니다. 두 세트로
(1) 규칙을 새 사건에 옮길 때 무너지는 지점(요약 보고→침묵 붕괴, 14일 경계 산수, 일정 취소 인용)을 찾았고,
(2) 그중 요약 보고→침묵은 프롬프트로 고쳐 회귀 없이 통과했습니다. 남은 지점은 §9에 한계로 적었습니다.

### 7-3. 보완 2건과 홀드아웃 C (2026-12-12 11:44~11:47)

B가 남긴 두 결함을 고치고, **보완한 뒤에 새로 쓴 사건(C 8건)** 으로 다시 쟀습니다(`DESIGN.md` §19).

| 보완 | 무엇이 문제였나 | 무엇을 바꿨나 | 결과 |
|---|---|---|---|
| ① 날짜 산수 | B05에서 모델이 D-15를 "D-13"으로 다시 계산해 14일 지평을 넘김 | 서버가 판단 입력에 `server_timing`(`"2026-12-21 → 남은 15일 (D-15)"`)을 문장으로 주고, "다시 계산하지 말라"고 지시 | B05 재실행 `digest / NCR_DUE_CHANGED` (통과) |
| ② 취소 표기 | B04에서 취소를 읽고도 원문에 `STATUS:CANCELLED`가 없어 g6가 `hold`로 강등 | 수집본(`revisions/<uid>#latest`)을 iCalendar 블록으로 반환(`STATUS:CANCELLED`, `SEQUENCE:2`), 관문 2 문구가 수집본을 최신으로 안내, 한 줄 인용의 공백 표기 정규화 | B04 재실행 `digest / SCHEDULE_CANCELLED` (통과) |

- **C 8건(Flash-Lite)**: action **7/8 (88%)** · 발화/침묵 **8/8** · 침묵 P/R **100/100** · reason 7/8 · LLM 무호출 1/8.
  오프라인 참조 판단기는 같은 세트 8/8.
- 보완 ②가 통한 증거: C07(취소 D-9)은 B04와 같은 유형인데 `digest / SCHEDULE_CANCELLED`로 통과했고,
  인용이 `revisions/…#latest`의 `STATUS:CANCELLED` 한 줄이었습니다.
- 남은 1건(C01, D-2 기한 단축)은 판단이 아니라 **인용 규율**입니다. 모델이 긴 CSV 행을 `ncr_id=… | ... | due_date=…`처럼
  '…'로 줄여 인용해 g6가 `hold`로 강등했습니다(2회 재현). **방어가 설계대로 동작한 것**이고, 고칠 곳은 프롬프트의
  "행 전체 인용" 지시입니다. C 측정 뒤에 프롬프트를 바꾸면 조건이 흐려지므로 **이번에는 손대지 않고 남은 일로 적었습니다**(`DESIGN.md` §19.5).
- 보완 뒤 평가셋 20건은 **20/20 · reason 20/20 · 침묵 100/100 · LLM 무호출 10/20**으로 그대로였고 pytest는 **97건**입니다.

| 터미널 실모델 실행 로그 | 대시보드 전체 페이지 |
|---|---|
| ![터미널 실행 로그](screenshots/09_터미널_실모델_실행로그.png) | [전체 페이지 보기](screenshots/00_대시보드_전체페이지.png) |

## 8. 개인정보·익명화 체크리스트

공개 저장소에는 **합성 데이터와 공개 표준**만 들어갑니다.

- [x] 회사명·현장 국가/도시·발주처 0% (`PJT-A`, `PJT-B`, "해외 현장")
- [x] 실제 설비명·도면·사진 미포함 (설비 태그는 `V-1201` 같은 가상 태그)
- [x] 인명·사번·연락처 대체 (`검사원 P.`, `kim.gs`, `insp-001`)
- [x] 자격번호 `SYN-` 접두어 가상 번호 (`SYN-570-00874`)
- [x] 실제 NCR·문서번호 미포함 (`NCR-2026-0xx`, `ncr/2026/…`)
- [x] WPS/PQR 대장·원본 발췌 모두 가상 (`WPS-2026-07`)
- [x] 협력사 메일 주소·도메인 가상 (`sales@vendor02.example`)
- [x] 공개 표준 명칭(ASME VIII Div.1 UW-51, ASME IX QW-200, API 510/570, API 650, SSPC-SP10)만 실제
- [x] 공개 전 전수 검사: 실명·회사명·개인 이메일·API 키·내부 절대경로·SQLite 상태 DB 0건, Git 이력·커밋 메시지도 동일 기준

## 9. 알려진 한계

1. 합성 데이터 규모가 작습니다(NCR 11건·일정 4건·메일 4건 + 평가 3건). 실제 현장(수백 건) 성능은 미검증입니다.
2. 실모델은 무료 등급 Flash-Lite로 측정했습니다. 상위 모델에서는 판단 품질이 달라질 수 있습니다.
3. 외부 승인 주장 방어는 **정규식 + g6 강제**입니다. 정규식을 비껴가는 완전히 새로운 표현, 첨부 PDF 내부 문장은 여전히 모델 판단에 맡겨집니다.
4. 억제 경계: 반려 억제는 같은 견적 객체·같은 금액에만 적용됩니다(다른 견적번호로 같은 금액이 오면 새 사안).
5. 실시간 감시(IMAP·파일 워처), 다중 사용자, 웹 UI, 결재 시스템 연동은 **v1 범위 밖**입니다. 입력 이벤트는 로컬 재생으로 같은 장면을 재현합니다.
6. 최종 품질 판정·기술 적합성·승인·외부 발송은 담당 엔지니어가 수행합니다.
7. 홀드아웃은 8건 × 3세트 단일 실행입니다. Flash-Lite는 같은 사건에도 판단이 흔들렸고(§7-2: 일정 취소가 `hold`였다가
   재실행에서 `digest`), 14일 경계 산수도 어긋났습니다. 그 두 가지는 서버 보완으로 줄였지만(§7-3) C의 1건은
   **긴 CSV 행을 '…'로 줄여 인용**해 보류가 됐습니다 — 판단은 맞고 인용 규율이 남은 문제입니다. 반복 평균·상위 모델 측정은 다음 단계입니다.

## 10. 디렉터리 구조

```text
inspector-agent/
├── README.md                  # 이 문서
├── DESIGN.md                  # 설계서(7관문·시나리오·데이터 스키마·보완 이력)
├── DEMO_SCRIPT.md             # 2분 45초 데모 영상 대본
├── LICENSE                    # MIT
├── app/
│   ├── README.md              # 구현 문서 — 실행법·실측 결과·설계 대비 차이·한계
│   ├── pyproject.toml · requirements.txt
│   ├── inspector/
│   │   ├── graph.py           # 7관문 StateGraph + 승인 노드
│   │   ├── collect.py         # 4종 수집·정규화·diff·원문 재확인·72h 문맥
│   │   ├── policy.py          # 사전 차단·억제·외부 승인 주장 가드·별칭 정규화·전달 정책
│   │   ├── verify.py          # 인용 대조·금액 재계산·스키마
│   │   ├── artifacts.py       # 산출물 3종 렌더러
│   │   ├── deliver.py · store.py · sources.py · replay.py · evaluate.py · cli.py
│   │   └── judge/             # agents · tools · prompts · reference · fixtures · models
│   ├── tests/                 # pytest 97건
│   ├── live_holdout.py        # 홀드아웃 A·B·C·평가셋 20건 재측정 러너
│   ├── runs/ · runs_live/     # 실행 기록(trace.json · trace.md · 산출물)
│   ├── eval_results/          # 20건·홀드아웃 채점 결과(모든 회차 보존)
│   └── ui/                    # 실행 기록으로 만든 단일 파일 대시보드 + 스크린샷 빌더
├── samples/                   # ICS·CSV·JSON·EML·WPS 발췌(전부 가상) + profile.json + policy.yaml
├── eval/labels.jsonl          # 평가셋 20건 라벨
├── eval/holdout{,/_b,_c}.jsonl# 홀드아웃 A·B·C 각 8건(라벨 미열람 작성)
├── scenarios/01~05_*.json     # 5대 시나리오 사양
├── screenshots/               # 실모델 구동 화면 12장
└── skeleton/graph_skeleton.py # 최초 골격(설계 확인용, app/ 구현으로 대체됨)
```

## 11. 라이선스

MIT License — Copyright (c) 2026 tessios. 전문은 [`LICENSE`](LICENSE).
외부 라이브러리와 참조 자료는 각 원저작자의 라이선스를 따릅니다.

---

## English Summary

Inspector is a personal AI agent for plant quality inspection engineers (API 510/570, welding, NDE).
It watches four local inputs — inspection schedule (ICS), NCR log (CSV), certification/WPS registry (JSON),
and quotation mail (EML) — and speaks only when a genuinely new fact appears.
Built with LangGraph 1.3, Deep Agents 0.7, and SQLite: a 7-gate graph keeps the LLM to one node,
a server gate blocks prompt-injected approval claims before the model is called,
and every citation is verified against the source text before delivery.
It produces drafts only (NCR action plan, approval request, verification request); no send tool exists.
Offline fixtures reproduce all five scenarios and the 20-case evaluation without an API key.

Live re-measurement (Gemini Flash-Lite, 2026-12-12) reached 20/20 action and reason-code accuracy with 100/100
silence precision/recall and 10/20 cases decided without an LLM call; the regression suite is 97 tests.
Three holdout sets (8 cases each, written without opening the 20-case labels) were the generalization check.
Set A scored 6/8 exact / 8/8 speak-vs-quiet and exposed two "digest collapsed into silent" errors; after a prompt
hardening that keeps bundle-worthy facts as `digest`, the 20-case set stayed 20/20 and a freshly written set B scored
6/8, its two misses showing date arithmetic at the 14-day horizon and an unverifiable citation on a cancelled inspection.
Both defects were then fixed on the server side — the prompt now carries `server_timing`
("2026-12-21 → 15 days left (D-15)") so the model never re-does D-day math, and the collected ICS revision is returned
as an iCalendar block containing `STATUS:CANCELLED`, which the citation check can verify.
Re-runs of B04/B05 pass, the 20-case set stays 20/20, and a newly written set C scored 7/8 exact with 8/8
speak-vs-quiet and 100/100 silence precision/recall; C's single miss is a model abbreviating a long CSV row with "…",
which the server citation gate correctly demoted to `hold` (a citation-discipline gap, disclosed in `DESIGN.md` §19.5).
All sets and every run are kept under `app/eval_results/`.

Two labels were revised twice: D-9 due-date acceleration and D-9 venue change were `digest` on 12-11 and are `act`
since 12-12, when the horizon for "important changes" (deadline pull-in, inspection venue change) was extended to
14 days and made profile-configurable (`important_change_within_days`). The label history is disclosed in
`DESIGN.md` §15–§16, and all live runs are kept under `app/eval_results/`.

Action labels used in the UI: `act` = immediate alert, `ask_approval` = approval request, `hold` = hold / needs confirmation,
`digest` = bundled summary report, `silent` = silence (record kept).
