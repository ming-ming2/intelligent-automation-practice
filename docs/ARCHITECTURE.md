# SafeFind AI 아키텍처

| 항목 | 내용 |
|---|---|
| 요구사항 | [PRD.md](PRD.md) |
| 검증 | [TEST_PLAN.md](TEST_PLAN.md) |
| 디자인 | [DESIGN.md](DESIGN.md) |
| 구현 상태 | Phase 1(LangGraph 시스템) 구현·검증 완료 · Phase 2(웹 Console) 구현·실행 확인 |

이 문서는 현재 코드의 구현을 설명한다.

---

## 1. 시스템 구성

```mermaid
flowchart TB
    USER["문의자 / 모의 담당자"]
    UI["웹 Console (Phase 2)"]
    API["FastAPI (Phase 2)"]

    subgraph AGENT["LangGraph Agent (app/agent)"]
        GRAPH["Graph · State · Routing"]
        CKPT[("Checkpointer")]
    end

    subgraph DATA["외부 데이터와 모델"]
        SAFE["안전Dream Open API<br/>(실제 / 모의)"]
        CHROMA[("ChromaDB<br/>공식 문서")]
        LLM["OpenAI<br/>LLM · Embedding"]
    end

    USER --> UI --> API --> GRAPH
    GRAPH <--> CKPT
    GRAPH --> SAFE
    GRAPH --> CHROMA
    GRAPH --> LLM
    CHROMA -.-> LLM
```

| 구성요소 | 역할 | 위치 | 상태 |
|---|---|---|---|
| LangGraph Agent | 업무 단계와 조건부 분기 제어 | `app/agent/` | 구현 |
| RAG | 공식 문서 적재·검색, 인용 규칙 검사 | `app/rag/` | 구현 |
| 안전Dream 클라이언트 | 실종경보·실종검색 조회, 응답 표준화 | `app/services/police_api.py` | 구현 (실제 호출 확인) |
| LLM 연결 | 구조화된 출력 호출, 임베딩 | `app/llm.py` | 구현 |
| 시나리오 실행기 | 테스트 시나리오를 실제 Graph로 실행 | `app/scenario_runner.py` | 구현 |
| FastAPI | 화면과 Graph 연결, 백그라운드 실행, 실행 재개 | `app/main.py`, `app/api/` | 구현 (실행 확인) |
| 웹 Console | 문의 입력, 실행 경로·근거·보고서 표시, 검토 | `console/` | 구현 (실행 확인) |

---

## 2. 디렉터리 구조

```text
safefind-ai/
├── app/
│   ├── config.py              # .env 설정
│   ├── llm.py                 # OpenAI 호출(구조화된 출력, 임베딩)
│   ├── scenario_runner.py     # 테스트 시나리오 실행기
│   ├── main.py                # FastAPI 앱(API와 화면 제공)
│   ├── api/                   # 사례 실행·조회, 처리 흐름, 근거 문서, 테스트 결과 API
│   ├── agent/
│   │   ├── graph.py           # Node·Edge 연결
│   │   ├── routing.py         # 분기 함수와 반복 한도
│   │   ├── state.py           # SafeFindState, 초기 State
│   │   ├── evidence_topics.py # 유형별 필수 근거 항목
│   │   ├── case_profiles.py   # 유형별 법적 구분과 신고자 역할
│   │   ├── prompting.py       # LLM 입력용 문의·근거 구성 및 근거 번호 변환
│   │   ├── trace.py           # 실행 기록
│   │   └── nodes/             # Node 16개
│   ├── rag/
│   │   ├── ingest.py          # 원문 적재
│   │   ├── retriever.py       # 검색과 결과 병합
│   │   ├── article_scopes.py  # 조문별 적용 대상 유형
│   │   └── validation.py      # 인용 규칙 검사
│   ├── services/
│   │   └── police_api.py      # 안전Dream 클라이언트(실제·모의)
│   └── schemas/
│       └── case.py            # LLM 출력 형식
├── data/
│   ├── official_docs/         # 원문과 sources.json
│   ├── chroma/                # 벡터 DB (저장소 제외)
│   └── mock/police_api.json   # 모의 API 가상 데이터
├── console/                   # 웹 콘솔 프런트엔드(Vue 3)
├── docs/                      # PRD, ARCHITECTURE, TEST_PLAN, DESIGN
├── results/                   # 시나리오 실행 결과 (실행 시 생성)
├── tests/
│   ├── scenarios.json         # 시나리오 실행기용 테스트 시나리오
│   ├── conftest.py            # 단위 테스트 공용 준비물(LLM mock)
│   └── test_*.py              # 단위 테스트
├── requirements.txt
└── .env.example
```

---

## 3. LangGraph Workflow

### 3.1 전체 흐름

```mermaid
flowchart TD
    START([START]) --> URG[check_urgency]
    URG -->|긴급| EMG[show_emergency_guidance]
    URG -->|일반| CLS[classify_case]
    EMG -->|분류 전| CLS
    EMG -->|분류 후| INFO[check_required_info]
    CLS -->|긴급 유형인데 안내 전| EMG
    CLS -->|OTHER| HOLD[hold_case]
    CLS -->|그 외| INFO
    INFO -->|충분| LOOK[lookup_police_api]
    INFO -->|부족, 질문 한도 내| ASK[request_more_info]
    INFO -->|부족, 질문 한도 초과| HOLD
    ASK -->|답변| INFO
    ASK -->|답변 없음| HOLD
    LOOK --> RET[retrieve_guidance] --> EVAL[evaluate_evidence]
    EVAL -->|충분| DRAFT[create_draft]
    EVAL -->|부족, 재검색 한도 내| REF[refine_search]
    EVAL -->|부족, 재검색 한도 초과| HOLD
    REF -->|새 검색어 확보| RET
    REF -->|새 검색어 없음| HOLD
    DRAFT --> VAL[validate_report]
    VAL -->|통과| REV[human_review]
    VAL -->|실패, 재작성 한도 내| RW[rewrite_draft]
    VAL -->|실패, 재작성 한도 초과| HOLD
    RW --> VAL
    REV -->|승인| FIN[finalize_report]
    REV -->|수정 요청, 수정 한도 내| RVS[revise_report]
    REV -->|반려 또는 수정 한도 초과| HOLD
    RVS --> VAL
    FIN --> END([END])
    HOLD --> END
```

### 3.2 분기 조건

분기 함수는 `app/agent/routing.py`에 정의한다.

| 분기 함수 | 출발 Node | 조건 | 다음 Node |
|---|---|---|---|
| `route_urgency` | check_urgency | `is_urgent` | show_emergency_guidance |
| | | 그 외 | classify_case |
| `route_after_emergency` | show_emergency_guidance | `case_type` 없음(분류 전) | classify_case |
| | | `case_type` 있음(분류 후) | check_required_info |
| `route_after_classify` | classify_case | 긴급 유형이며 `is_urgent`가 `False` | show_emergency_guidance |
| | | `OTHER` | hold_case |
| | | 그 외 | check_required_info |
| `route_required_info` | check_required_info | `missing_information` 없음 | lookup_police_api |
| | | 부족, `clarification_count < 2` | request_more_info |
| | | 부족, 한도 초과 | hold_case |
| `route_after_answer` | request_more_info | `hold_reason` 있음(답변 없음) | hold_case |
| | | 그 외 | check_required_info |
| `route_evidence` | evaluate_evidence | `evidence_sufficient` | create_draft |
| | | 부족, `retry_count < 2` | refine_search |
| | | 부족, 한도 초과 | hold_case |
| `route_refined_search` | refine_search | 새 검색어 확보 | retrieve_guidance |
| | | 새 검색어 없음 | hold_case |
| `route_validation` | validate_report | `validation_result.passed` | human_review |
| | | 실패, `rewrite_count < 2` | rewrite_draft |
| | | 실패, 한도 초과 | hold_case |
| `route_review` | human_review | `APPROVED` | finalize_report |
| | | `REVISION_REQUESTED`, `revision_count < 2` | revise_report |
| | | `REJECTED` 또는 수정 한도 초과 | hold_case |

긴급 안내 대상 유형은 `FOUND_CHILD`, `MISSING_CHILD`, `MISSING_ELDERLY`, `MISSING_ADULT`이다.

### 3.3 반복 한도와 종료 상태

| 한도 | 값 | 횟수 기록 필드 |
|---|---:|---|
| 재검색 (`MAX_RETRIES`) | 2 | `retry_count` |
| 검증 실패 후 재작성 (`MAX_REWRITES`) | 2 | `rewrite_count` |
| 보고서 수정 (`MAX_REVISIONS`) | 2 | `revision_count` |
| 추가 질문 (`MAX_CLARIFICATIONS`) | 2 | `clarification_count` |

| 종료 상태 (`execution_status`) | 의미 | 기록 Node |
|---|---|---|
| `COMPLETED` | 담당자 승인으로 최종 보고서 확정 | finalize_report |
| `ON_HOLD` | 근거 부족, 정보 부족, 반려 등으로 보고서를 확정하지 못함 | hold_case |
| `EMERGENCY_ONLY` | 긴급 안내 후, 실종 관련 분석 대상이 아니어서 종료 | hold_case |

Graph는 답변이나 담당자 검토를 기다릴 때 `interrupt`로 실행을 일시 중단한다. API는 `interrupt.kind`에 따라 `WAITING_INFO` 또는 `WAITING_REVIEW` 상태를 반환하고, 웹 콘솔은 각각 「답변 대기」와 「검토 대기」로 표시한다.

시나리오 실행기가 결과에 기록하는 `WAITING_REVIEW`(준비된 검토 결정 소진)와 `STOPPED`(`stop_after` 지점에서 중단)는 실행기가 붙이는 상태이며, Graph의 `execution_status` 값이 아니다.

### 3.4 기준 설계 대비 구현 결정 사항

항목 1~3과 5는 기준 설계 문서 3.2절의 분기 보완 사항을 반영한 내용이다. 항목 4는 구현 과정에서 구체화한 판단 기준이다.

1. **문의 분류에 앞서 규칙 기반 긴급 판단을 수행한다.** 기준 설계의 다이어그램에는 긴급 판단이 분류 이후에 배치되어 있으나, 3.2절은 LLM 호출 전 규칙 검사를 요구한다. 규칙에서 탐지하지 못한 긴급 유형은 분류 이후에 추가로 확인하여 안내한다.
2. **긴급 안내 이후의 분석 진행 여부는 분류 결과로 판단한다.** 분류 결과가 `OTHER`이면 `hold_case`로 이동하여 종료 사유를 기록한다.
3. **수정된 보고서는 근거 검증 단계로 이동한다.** 기준 설계의 다이어그램처럼 초안 작성 단계로 복귀하면 수정본을 유지하지 못하고 보고서를 새로 생성할 수 있으므로, 수정 결과를 직접 재검증한다.
4. **분류·정보 확인·근거 평가의 판단 기준을 구체화한다.**
   - 유형별 필수 정보(5.1절)를 정의한다.
   - 유형별 필수 근거 항목(5.2절): 각 항목의 충족 여부를 기준으로 근거 충분성을 판단한다. 초기 실행에서는 평가 범위를 제한하지 않아 LLM이 수집 문서의 범위를 벗어난 근거까지 요구하고 재검색 한도에 도달했다(TC-01 첫 실행).
   - 공개 API 조회 대상은 분류 단계에서 LLM이 선택하되, `FOUND_CHILD`와 `MISSING_ADULT`는 코드의 규칙으로 조회 대상에서 제외한다. 발견 아동의 신원 대조를 방지하고, 일반 성인은 API 명세의 요청 대상 범위에 없어 공식 지침 검색으로 안내한다. 초기 실행에서는 발견 아동의 조회 금지 지시가 준수되지 않았다(TC-01 첫 실행).
   - 조문별 적용 대상 유형(5.4절)을 정의하고, 적용 대상이 아닌 조문은 근거 판단 전에 규칙으로 제외한다. 지시문에 혼동 사례를 명시한 이후에도 같은 조문이 잘못 적용되었다(TEST_PLAN 실패 사례 4).
   - 유형별 법적 구분과 신고자 역할(5.3절)을 정의하고 모든 LLM 입력에 포함한다. 근거 판단, 초안 작성, 근거 검증은 이 구분에 적용되는 근거만 사용하도록 판단한다. 1차 전체 실행에서 적용 대상이 다른 조문을 대응 안내로 제시한 사례가 14건 확인되었다(TEST_PLAN 실패 사례 2).
5. **근거 검증 실패 시 초안을 재작성한다.** 현재 구현은 근거 충분성 평가 이후에 발견된 인용 및 서술 오류를 초안 재작성으로 처리한다. 기준 설계 문서 3.2절에 따라 근거 부족에 따른 재검색과 검증 실패에 따른 재작성의 횟수를 별도로 관리한다. 재검색 사유는 근거 부족으로 한정하므로 `retry_scope` 필드는 사용하지 않는다.

---

## 4. State

State는 `app/agent/state.py`의 `SafeFindState`로 정의한다. 기준 설계 문서 6.2절의 필드를 유지하되 `retry_scope`는 제외하고(3.4절 항목 5), 구현에 필요한 필드를 추가했다.

| 필드 | 타입 | 기록 Node | 설명 |
|---|---|---|---|
| `case_id` | str | 초기 State | 사례 식별자. Checkpointer의 `thread_id`로도 사용 |
| `input_text` | str | 초기 State | 문의 원문 |
| `is_urgent` | bool | check_urgency, show_emergency_guidance | 긴급 안내 대상 여부 |
| `emergency_notice` | str | show_emergency_guidance | 제공한 긴급 안내 문구 |
| `case_type` | CaseType | classify_case | 문의 유형. 키가 없으면 분류 이전 상태 |
| `case_summary` | str | classify_case | 문의 요약 |
| `case_facts` | dict | classify_case, request_more_info | 대상자·시각·장소·인상착의·현재 상황 |
| `public_lookup` | ALERT / SEARCH / NONE | classify_case | 공개 API 조회 대상. `FOUND_CHILD`는 항상 NONE |
| `search_queries` | list[str] | classify_case, refine_search | 현재 검색어. 첫 검색은 LLM 검색어 2개와 필수 근거 항목의 고정 검색어 |
| `missing_information` | list[str] | check_required_info | 부족한 필수 정보 |
| `clarification_answers` | list[str] | request_more_info | 추가 질문에 대한 답변 |
| `clarification_count` | int | request_more_info | 추가 질문 횟수 |
| `api_results` | list[dict] | lookup_police_api | 표준화한 공개 API 결과 |
| `api_status` | SUCCESS / NO_RESULT / FAILED / SKIPPED | lookup_police_api | 조회 결과 상태 |
| `retrieved_docs` | list[dict] | retrieve_guidance | 검색된 발췌문과 출처 |
| `evidence_assessment` | dict | evaluate_evidence | 판단 대상(`candidate_chunk_ids`), 항목별 채택 근거(`covered`), 미확보 항목(`missing_topics`), 채택·제외 ID(`relevant_chunk_ids`, `excluded_chunk_ids`) |
| `evidence_sufficient` | bool | evaluate_evidence | 필수 근거 항목 충족 여부 |
| `used_search_queries` | list[str] | retrieve_guidance | 실제 검색에 사용한 검색어 |
| `retry_count` | int | refine_search | 재검색 횟수 |
| `draft_report` | dict | create_draft, rewrite_draft, revise_report | 보고서 초안 |
| `validation_result` | dict | validate_report | 근거 검증 결과(`passed`, `issues`) |
| `rewrite_count` | int | rewrite_draft | 검증 실패 후 재작성 횟수 |
| `review_status` | ReviewStatus | validate_report, human_review | 검토 상태 |
| `review_feedback` | str | human_review | 담당자 의견 |
| `revision_count` | int | revise_report | 수정 횟수 |
| `final_report` | dict | finalize_report | 승인된 최종 보고서 |
| `execution_status` | ExecutionStatus | 초기 State, finalize_report, hold_case | 진행 또는 종료 상태 |
| `hold_reason` | str | request_more_info, hold_case | 보류 사유 |
| `user_notice` | str | show_emergency_guidance, hold_case | 화면 표시용 안내 |
| `execution_trace` | list[dict] | 모든 Node | 누적 실행 기록(`node`, `summary`, `at`) |
| `validation_history` | list[dict] | validate_report | 누적 근거 검증 결과. 재작성 시 `validation_result`가 갱신되어도 이전 지적 사항을 보존 |
| `review_history` | list[dict] | human_review | 누적 담당자 결정과 의견. 재검토 시 `review_feedback`이 갱신되어도 이전 의견을 보존 |

---

## 5. Node 명세

| Node | 파일 | 역할 | LLM 사용 |
|---|---|---|---|
| check_urgency | urgency.py | 규칙 4종(보호자 없는 아동, 아동 실종, 치매환자·장애인 실종, 즉각적 위험)으로 긴급 신호 감지 | 아니오 |
| show_emergency_guidance | urgency.py | 112·182 공식 신고 채널 안내 | 아니오 |
| classify_case | classify.py | 유형 분류, 정보 추출, 공개 API 조회 대상 선택(`FOUND_CHILD`, `MISSING_ADULT`는 규칙으로 제외), 검색어 생성 | 예 |
| check_required_info | required_info.py | 유형별 필수 정보 확인 | 아니오 |
| request_more_info | required_info.py | 추가 질문 후 실행 중단, 답변에서 정보 재추출 | 예(답변 수신 시) |
| lookup_police_api | police_lookup.py | 필요할 때만 공개 API 조회 | 아니오 |
| retrieve_guidance | retrieve.py | 검색어별로 ChromaDB 검색, 이전에 인정된 근거와 병합 | 임베딩만 |
| evaluate_evidence | evaluate.py | 적용 대상이 아닌 조문 발췌문 제외(규칙), 사안에 적용되는 항목별 근거 발췌문 선택(LLM), 필수 항목 충족 여부 판정(규칙) | 예(검색 결과가 있을 때) |
| refine_search | retrieve.py | 미확보 근거 항목을 대상으로 검색어 변경 | 예 |
| create_draft | report.py | 근거 발췌문으로 보고서 초안 작성 | 예 |
| validate_report | validate.py | 인용 규칙 검사(근거 존재, 조문 적용 대상) 후 근거 뒷받침 여부와 사안 적용 여부 판정 | 예(규칙 검사 통과 시) |
| rewrite_draft | report.py | 검증 지적 사항(담당자 수정 의견이 있으면 함께)을 반영하여 초안 재작성 | 예 |
| human_review | review.py | 초안 전달 후 실행 중단, 담당자 결정 반영 | 아니오 |
| revise_report | report.py | 담당자 의견을 반영하여 초안 수정 | 예 |
| finalize_report | report.py | 최종 보고서 확정 | 아니오 |
| hold_case | hold.py | 보류 또는 긴급 안내 후 종료, 사유 기록(5.5절) | 아니오 |

### 5.1 유형별 필수 정보 (check_required_info)

| 유형 | 필수 정보 |
|---|---|
| `FOUND_CHILD` | 발견 장소 |
| `MISSING_CHILD`, `MISSING_ELDERLY`, `MISSING_ADULT` | 마지막으로 본 시각, 마지막으로 본 장소 |
| `SIGHTING_REPORT` | 목격 시각, 목격 장소 |
| `GENERAL_INQUIRY` | 없음 |

### 5.2 유형별 필수 근거 항목 (evaluate_evidence)

필수 근거 항목은 `app/agent/evidence_topics.py`에 정의하며, 수집한 공식 문서 5종의 범위를 기준으로 구성한다. 고정 검색어가 정의된 항목은 첫 검색에 해당 검색어를 포함하여 검색 대상에서 누락되지 않도록 한다.

| 유형 | 필수 근거 항목 |
|---|---|
| `FOUND_CHILD` | 신고 채널, 발견한 아동의 보호 방법, 경찰의 발견 아동 처리 절차 |
| `MISSING_CHILD`, `MISSING_ELDERLY` | 신고 채널, 경찰의 실종 신고 처리 절차 |
| `MISSING_ADULT` | 가출인 신고 접수 절차, 경찰의 가출인 발견·수색 절차 |
| `SIGHTING_REPORT` | 제보 채널, 경찰의 실종자 발견·수색 절차 |
| `GENERAL_INQUIRY` | 문의한 제도·절차에 대한 공식 설명(고정 검색어 없음) |

### 5.3 유형별 법적 구분과 신고자 역할

법적 구분과 신고자 역할은 `app/agent/case_profiles.py`에 정의하며, `prompting.case_brief`를 통해 근거 판단, 검색어 변경, 초안 작성·재작성·수정, 근거 검증의 LLM 입력에 포함한다. 용어는 「실종아동등 및 가출인 업무처리 규칙」 제2조의 정의를 따른다.

| 유형 | 법적 구분 | 신고자 역할 |
|---|---|---|
| `FOUND_CHILD` | 보호자가 확인되지 않은 아동등. 경찰관이 보호하면 보호실종아동등에 해당하며, 찾는실종아동등이 아님 | 발견자(보호자 아님) |
| `MISSING_CHILD` | 찾는실종아동등 | 보호자 |
| `MISSING_ELDERLY` | 치매환자이면 찾는실종아동등, 치매가 확인되지 않은 18세 이상의 사람이면 가출인 | 보호자 |
| `MISSING_ADULT` | 일반 성인의 가출·실종. 18세 이상이며 실종아동등에 해당하지 않는 경우 가출인 절차 검토. 원문에 없는 나이·치매·장애 여부는 단정하지 않음 | 실종자를 찾는 신고자(보호자 여부는 원문에서 확인) |
| `SIGHTING_REPORT` | 이미 실종된 찾는실종아동등 또는 가출인에 대한 목격 정보 | 목격자(보호자 아님) |
| `GENERAL_INQUIRY` | 특정 사건이 아닌 제도·절차 문의 | 일반 문의자 |

근거 판단, 초안 작성, 근거 검증의 지시문에는 시나리오 실행에서 확인된 혼동 사례(`MISAPPLICATION_EXAMPLES`)를 함께 제시한다. 법적 구분과 신고자 역할은 근거 선택의 판단 기준으로만 사용하며, 보고서의 요약이나 안내 문장에 기재하지 않도록 지시한다(TEST_PLAN 실패 사례 3).

### 5.4 조문별 적용 대상

조문별 적용 대상 유형은 `app/rag/article_scopes.py`에 정의한다. 지시문으로 해소되지 않은 혼동이 확인되었고 법적으로 적용 대상이 명확한 조문만 등록하며, 등록하지 않은 조문은 모든 유형에 적용될 수 있는 것으로 본다. 발췌문의 `section`에 기록된 조문 번호로 판정하고, 한 발췌문에 여러 조문이 포함된 경우 모든 조문이 적용 대상이 아닐 때만 제외한다.

| 문서 | 조문 | 적용 유형 | 사유 |
|---|---|---|---|
| 실종아동등 및 가출인 업무처리 규칙 | 제14조 | `MISSING_CHILD`, `MISSING_ELDERLY`, `GENERAL_INQUIRY` | 보호자의 찾는실종아동등 신고를 받고 출동한 경찰관의 절차 |
| 실종아동등 및 가출인 업무처리 규칙 | 제15조, 제16조 | `MISSING_ELDERLY`, `MISSING_ADULT`, `SIGHTING_REPORT`, `GENERAL_INQUIRY` | 가출인(18세 이상)의 신고 접수와 조치 |

- **evaluate_evidence:** 적용 대상이 아닌 발췌문은 LLM에 제공하기 전에 제외하고, 제외 건수를 실행 기록에 남긴다.
- **validate_report:** 규칙 검사에서 적용 대상이 아닌 조문을 인용한 안내를 「적용 대상 불일치」로 지적한다.

### 5.5 보류 사유 (hold_case)

다음 우선순위에 따라 최초로 해당하는 사유를 기록한다.

1. 이미 기록된 `hold_reason`(추가 질문 무응답)
2. `OTHER` 분류: 긴급 안내를 제공한 경우 `EMERGENCY_ONLY`로 종료하며, 그 외에는 분석 대상 제외 사유를 기록
3. 담당자 반려
4. 근거 검증 실패(재작성 한도 초과)
5. 수정 한도 초과
6. 추가 질문 한도에 도달한 이후에도 필수 정보 부족
7. 그 외: 현재 검색된 공식 자료만으로 충분한 근거를 확보하지 못함. 확보하지 못한 필수 근거 항목을 함께 기록한다.

---

## 6. Human-in-the-loop

추가 질문 및 담당자 검토 Node는 LangGraph의 `interrupt`로 실행을 중단한다. 동일한 `thread_id`에 `Command(resume=...)`를 전달하면 실행을 재개한다. 재개 시 중단된 Node를 처음부터 다시 실행하므로, `interrupt` 이전에는 중복 실행으로 부작용이 발생할 수 있는 처리를 배치하지 않는다.

| Node | interrupt 값 | resume 값 |
|---|---|---|
| request_more_info | `{"kind": "clarification", "questions": [...]}` | `{"answer": "..."}` (빈 문자열이면 무응답) |
| human_review | `{"kind": "review", "draft_report": {...}, "validation_result": {...}}` | `{"status": "APPROVED" \| "REVISION_REQUESTED" \| "REJECTED", "feedback": "..."}` |

시나리오 실행기와 단위 테스트는 `InMemorySaver`를 사용한다. Console 백엔드는 SQLite Checkpointer(`langgraph-checkpoint-sqlite`, `data/checkpoints.sqlite`)를 사용하여, 서버를 다시 시작한 뒤에도 답변·검토를 기다리는 사례를 재개할 수 있다.

---

## 7. RAG 파이프라인

### 7.1 적재 (`python -m app.rag.ingest`)

```mermaid
flowchart LR
    SRC["sources.json<br/>문서 목록·메타데이터"] --> EXT["텍스트 추출<br/>TXT · HTML · PDF"]
    EXT --> SPLIT["청킹<br/>700자 / 겹침 100자<br/>조문 경계 우선"]
    SPLIT --> EMB["임베딩<br/>text-embedding-3-small"]
    EMB --> DB[("ChromaDB<br/>official_docs · cosine")]
```

- 적재 실행 시 기존 컬렉션을 초기화하고 전체 문서를 다시 적재한다.
- 필수 원문 파일이 누락된 경우 적재를 중단한다.
- 현재 적재 범위는 법령·행정규칙의 본문으로 한정하며, 부칙은 제외한다. 시행일·경과조치가 포함된 부칙의 조문 번호를 본문 조문으로 오인하는 것을 방지하기 위한 설정이다. 부칙은 원문 파일에 보존한다.
- 법령은 `제N조`를 기준으로 조문 단위로 분할하며, 조문이 700자를 초과하는 경우 문단·줄 단위로 추가 분할한다. 각 발췌문에 포함된 모든 조문의 제목을 `section`에 기록한다. 짧은 조문 여러 개가 한 발췌문에 포함될 때 첫 조문 제목만 기록하면, 뒤 조문을 인용한 안내의 출처가 앞 조문으로 표시되기 때문이다(TEST_PLAN 실패 사례 2의 결함).

| 메타데이터 | 설명 |
|---|---|
| `chunk_id` | `{document_id}-{순번 3자리}` |
| `document_id`, `title` | 문서 식별자와 문서명 |
| `source_type` | law / administrative_rule / official_guidance |
| `publisher`, `source_url` | 제공 기관과 원문 URL |
| `section` | 발췌문에 포함된 모든 조문의 제목(조문 구조가 없는 문서는 빈 값) |
| `version` | 시행일 또는 개정 정보. 개정 정보가 없는 웹 안내 페이지는 빈 값 |
| `retrieved_at` | 수집일(`version`의 시행일·개정 정보와 구분) |
| `chunk_index` | 문서 내 순번 |

### 7.2 검색과 근거 판단

1. **retrieve_guidance:** 검색어별 상위 4개 발췌문을 조회하고, 중복 발췌문은 점수가 가장 높은 결과만 유지한다. 이전 검색에서 근거로 인정된 발췌문도 재검색 결과와 병합한다.
2. **evaluate_evidence:** 조문별 적용 대상(5.4절)에 따라 이 유형에 적용되지 않는 발췌문을 먼저 제외한다. 이후 LLM이 필수 근거 항목별로 해당 발췌문 번호를 선택하며, 이때 사안의 법적 구분과 신고자 역할에 적용되는 발췌문만 선택한다. 모든 항목에 근거 발췌문이 하나 이상 연결된 경우에만 규칙에 따라 충분으로 판정한다. 검색 결과가 없으면 모든 항목을 미충족으로 처리한다.
3. **refine_search:** 미확보 근거 항목을 입력받아 해당 항목에 대한 검색어를 생성한다.
4. **validate_report:** 안내의 존재 여부, 안내별 근거 연결 여부, 검색되지 않은 발췌문의 인용 여부, 적용 대상이 아닌 조문의 인용 여부(5.4절)를 규칙으로 검사한다. 규칙 검사를 통과하면 LLM이 안내별로 근거 뒷받침 여부(`supported`)와 사안 적용 여부(`applicable`)를 각각 판정한다. 지적 사항에는 「근거 불일치」와 「적용 대상 불일치」를 구분하여 기록하고, 검증 결과는 `validation_history`에 누적한다.
5. **rewrite_draft:** 검증 지적 사항을 반영하여 초안을 재작성하고, `validate_report`로 재검증한다. 담당자 수정 의견이 있으면 함께 전달하여, 수정 이후의 재작성에서 담당자의 요청이 되돌려지지 않도록 한다.

**근거 번호:** LLM에 제공하는 근거 발췌문에는 `[1]`, `[2]`와 같은 번호를 부여한다. LLM이 번호로 인용하면 `prompting.chunk_ids_for`에서 이를 `chunk_id`로 변환한다. 이 방식은 모델이 존재하지 않는 식별자를 생성할 가능성을 줄인다. 범위를 벗어난 번호는 「없는 번호 N」으로 기록하여 근거 검증 단계에서 탐지한다.

---

## 8. 안전Dream API 연동

안전Dream API 클라이언트는 `app/services/police_api.py`에 구현하며, 공식 명세(`guide3`, `guide5`)를 기준으로 한다.

| 대상 | 엔드포인트 | 방식 |
|---|---|---|
| 실종경보 (`ALERT`) | `https://www.safe182.go.kr/api/lcm/amberList.do` | POST |
| 실종검색 (`SEARCH`) | `https://www.safe182.go.kr/api/lcm/findChildList.do` | POST |

- **요청:** `esntlId`, `authKey`, `rowSize`(20)를 전송한다. 조건에 따라 `writngTrgetDscds`(대상 코드: 010 아동, 070 치매질환자)와 `occrAdres`(장소)를 추가한다. 실종경보에는 명세상 필수인 `occrde`(발생일)를 요청 당일 날짜로 전송한다.
- **결과 코드:** `00`은 정상 응답으로 처리하며, `80`(일일 조회 건수 초과), `99`(필수항목 누락) 등 그 밖의 값은 `FAILED`로 처리한다.
- **표준 결과 형식:** `status`(SUCCESS / NO_RESULT / FAILED), `source`, `target`, `conditions`, `queried_at`, `total_count`, `items`, `error`.
- **개인정보 최소화:** 응답 항목 중 `occrde`, `occrAdres`, `age`, `ageNow`, `sexdstnDscd`, `writngTrgetDscd`, `alldressingDscd`만 유지한다. 이름, 사진, 신체 특징은 처리 대상에서 제외한다. 공개 API 응답은 LLM에 전달하지 않으며, 보고서의 공개 API 조회 항목은 코드로 구성한다.
- **모의 클라이언트:** `POLICE_API_MODE=mock`인 경우 사용한다. `POLICE_API_MOCK_RESULT`로 normal(가상 데이터), empty(0건), error(연결 실패), rate_limited(결과 코드 80) 중 응답 유형을 선택한다.
- **실제 호출 확인:** 실종경보(아동)와 실종검색(치매질환자)을 실제로 호출하여 두 엔드포인트에서 정상 응답(결과 코드 `00`)을 받았다. 이 확인은 실제 API 연결과 응답 수신을 대상으로 한다. 문의 처리 과정의 API 조회 생략, 결과 0건, 실패 처리는 [테스트 계획 4절](TEST_PLAN.md#4-분기-검증-범위)의 모의 시나리오에서 검증했다.
- **실종경보의 `occrde`:** 요청 당일, 30일 전, 1년 전 날짜로 조회한 결과가 같았다. `occrde`는 조회 결과에 영향을 주지 않으며, 명세상 필수 항목이므로 요청 당일 날짜를 전송한다.

---

## 9. LLM 사용

- 모델은 `OPENAI_MODEL`(기본 `gpt-5-mini`), 임베딩은 `OPENAI_EMBEDDING_MODEL`(기본 `text-embedding-3-small`)로 설정한다.
- 모델에 보낼 문의·답변·검토 의견 등의 입력과 검색용 임베딩 문구에서 전화번호, 이메일, 주민등록번호, 정해진 형식의 이름과 상세 주소를 패턴으로 가린다. 자유 형식의 이름과 간접 식별 정보는 남을 수 있으므로 시연에는 합성 문의를 사용한다.
- 재검색에서는 앞서 사용한 검색어를 제외한다. 새 검색어가 없으면 근거 부족 사유를 기록하고 보류한다. 근거 검증에서는 각 안내 번호에 대한 판정이 정확히 한 번씩 있어야 하며, 번호가 누락되거나 중복되거나 범위를 벗어나면 재작성 대상으로 처리한다.
- 모든 호출은 `app/llm.py`의 `ask(schema, instructions, content)`를 거치며, `app/schemas/case.py`의 Pydantic 형식으로 구조화된 출력을 받는다.
- 긴급 판단, 필수 정보 확인, 근거 충분 여부, 발견 아동의 공개 API 조회 금지, 조문별 적용 대상 제외, 분기는 규칙 기반 코드로 처리한다. 필수 정책의 준수 여부가 프롬프트 응답에 의존하지 않도록 코드에서 직접 제어한다.
- 실행 기록(`execution_trace`)의 요약은 정해진 형식으로 생성한다(예: 「필수 근거 2/3항목 확보, 부족: …」).
- 문의 유형별 법적 구분과 신고자 역할(5.3절)은 코드에서 정의하여 LLM 입력에 포함한다. LLM이 사안의 법적 구분을 스스로 추론하지 않도록 판단 기준을 명시적으로 제공한다.
- 공개 API 결과는 보고서 작성 LLM의 입력에서 제외하고 보고서의 별도 항목으로 추가한다. 이를 통해 법령·지침에 기반한 안내와 공개정보 조회 결과를 구분한다.

---

## 10. 보고서 구조

보고서 초안(`draft_report`)은 `create_draft`, `rewrite_draft`, `revise_report`에서 생성·갱신하며, 구조는 다음과 같다.

| 필드 | 출처 |
|---|---|
| `case_id`, `case_type` | State |
| `summary` | LLM |
| `emergency` | State (`provided`, `notice`) |
| `public_api` | State. 상태별 표시 문구(PRD 6.2), 조건, 조회 시각, 결과, 「자료 출처: 경찰청」 |
| `guidance` | LLM. 안내 문장과 근거 `chunk_ids`(LLM이 선택한 번호를 코드에서 변환) |
| `sources` | 인용된 발췌문의 문서명, 조문, 기관, URL, 버전, 수집일 |
| `unconfirmed` | LLM. 확인되지 않은 정보와 불확실성 |

`finalize_report`에서 생성하는 최종 보고서(`final_report`)는 `draft_report`에 `validation`(최종 근거 검증 결과), `validation_history`(근거 검증 이력), `review_history`(담당자 결정과 의견 이력), `status`(`COMPLETED`)를 추가한다.

---

## 11. 설정

환경 변수는 `.env`에서 관리하며, 설정 예시는 `.env.example`을 참조한다.

| 변수 | 기본값 | 설명 |
|---|---|---|
| `OPENAI_API_KEY` | — | OpenAI API 키 |
| `OPENAI_MODEL` | gpt-5-mini | 대화 모델 |
| `OPENAI_EMBEDDING_MODEL` | text-embedding-3-small | 임베딩 모델 |
| `POLICE_API_MODE` | mock | mock 또는 live |
| `POLICE_API_MOCK_RESULT` | normal | normal, empty, error, rate_limited |
| `SAFE182_ESNTL_ID`, `SAFE182_AUTH_KEY` | — | 안전Dream 고유 ID와 인증키 |

---

## 12. Phase 2 웹 Console

### 12.1 백엔드 (구현, 실행 확인)

실행 명령은 `uvicorn app.main:app --host 127.0.0.1 --port 8000`이다. `/api` 아래는 JSON API이며, 그 밖의 경로는 `console/dist`가 있을 때 빌드된 화면을 제공한다. 화면 주소로 직접 접근해도 `index.html`을 반환하되, `/api` 아래 경로와 확장자가 있는 파일 경로의 404는 그대로 404로 반환한다. `console/dist`의 존재 여부는 서버 시작 시에만 확인하므로, dist를 배치한 뒤에는 서버를 다시 시작한다.

기준 설계 문서 5.2절의 비동기 흐름에 따라, Graph 실행은 요청 스레드가 아닌 백그라운드 스레드에서 수행한다. SQLite Checkpointer가 Node마다 State를 저장하므로, 화면은 사례 상세를 주기적으로 조회하여 실행 경로의 진행을 표시한다. 사례 목록과 실행 오류는 `data/cases.sqlite`에 기록하며, 사례 저장소는 서버 시작 시(lifespan) 한 번 생성한다.

| 메서드 | 경로 | 내용 |
|---|---|---|
| POST | `/api/cases` | 문의(`input_text`)를 받아 실행을 시작하고 `case_id`를 반환(202) |
| GET | `/api/cases` | 사례 목록(상태, 유형, 긴급 여부) |
| GET | `/api/cases/{case_id}` | 사례 상세(상태, 대기 중인 입력(`waiting`, 대기 식별자 `id` 포함), 실행 중이거나 멈춘 Node(`next`), 공개 API 조회 결과(`public_api`), 화면 표시용 State). 실행 기록은 Node가 끝나야 남으므로 `next`로 현재 위치를 표시 |
| POST | `/api/cases/{case_id}/answer` | 추가 질문 답변(`interrupt_id`, `answer`)으로 재개 |
| POST | `/api/cases/{case_id}/review` | 담당자 결정(`interrupt_id`, `status`, `feedback`)으로 재개 |
| GET | `/api/graph` | Graph의 Node와 Edge(조건부 Edge의 분기 값 포함) |
| GET | `/api/documents` | 적재된 공식 문서와 발췌문 |
| GET | `/api/embedding-space` | 공식 발췌문의 PCA 3차원 좌표와 설명 분산 |
| GET | `/api/cases/{case_id}/retrieval-space` | 차수별 검색어 좌표와 검색 순위, 근거 채택·제외 및 보고서 인용 ID |
| GET | `/api/public-api/regions?source=ALERT&target=010` | 시·도별 및 미상 건수, 조회 시각, 모의 여부, 수신 범위 |
| GET | `/api/test-results` | 시나리오별 최근 실행 결과와 기대 결과 일치 여부. 결과 파일을 읽지 못한 시나리오는 `read_error`로 표시 |

| 사례 상태 | 의미 |
|---|---|
| `RUNNING` | 백그라운드에서 실행 중 |
| `WAITING_INFO`, `WAITING_REVIEW` | 추가 질문 답변, 담당자 검토 대기(`interrupt`의 `kind`로 구분) |
| `COMPLETED`, `ON_HOLD`, `EMERGENCY_ONLY` | Graph의 종료 상태(3.3절) |
| `FAILED` | 실행 중 오류. 오류 종류와 메시지는 사례 기록에, traceback은 서버 로그에 남김 |
| `STOPPED` | 실행 중 서버가 종료되거나 다시 시작되어 이어서 실행할 스레드가 없음(첫 Checkpoint 저장 전에 멈춘 경우 포함). 자동으로 이어서 실행하지 않음 |

- **입력 검증:** 문의·답변·의견은 최대 2,000자이며, 문의는 공백을 제외하고 1자 이상이어야 한다. 수정 요청(`REVISION_REQUESTED`)에는 의견이 필요하다.
- **재개 요청 검증:** 답변·검토 요청은 사례 상세에서 받은 `waiting.id`를 `interrupt_id`로 보낸다. 실행 중인 사례, 입력을 기다리지 않는 사례, 다른 종류의 입력을 기다리는 사례, `interrupt_id`가 현재 대기와 다른 요청(이미 처리된 대기에 대한 중복·지연 요청)에는 409를 반환한다. 대기 확인과 실행 시작 표시는 하나의 락 안에서 수행하므로, 동시에 들어온 재개 요청 중 하나만 실행된다.
- **운영 전제:** 실행 중인 사례 목록을 프로세스 메모리에서 관리하므로 워커 1개로 실행한다. 인증 기능이 없으므로 서버는 `127.0.0.1`에만 바인딩한다. 같은 서버의 다른 로컬 사용자의 접근은 막지 않으므로 시연 환경을 전제로 한다.

### 12.2 화면 (구현, 실행 확인)

- **빌드:** `console/package.json`의 `engines`를 충족하는 Node.js(20.19 이상인 20.x 또는 22.12 이상)를 사용한다. `console/`에서 `npm run build`를 실행하면 `vue-tsc`로 타입을 검사한 뒤 Vite가 `console/dist`에 결과물을 생성한다. `npm run dev`로 시작한 개발 서버는 `/api` 요청을 `SAFEFIND_API`에 지정한 백엔드로 전달한다. 기본 주소는 `http://127.0.0.1:8000`이다.
- **구조:** `console/src/`의 `views/`에 화면, `components/`에 레이아웃·상태 꼬리표·실행 경로 그래프(`FlowGraph`)·보고서(`CaseReport`)·공개 API 조회 결과(`PublicApiResult`)·답변·검토 입력(`CaseActions`)을 둔다. 주기 조회는 `composables/usePolling.ts`, API 호출과 응답 형식은 `api.ts`, 화면 표시 이름은 `labels.ts`에 모은다.
- **주기 조회:** 사례 상세는 상태가 `RUNNING`이면 2초마다, 사례 목록과 대시보드는 진행 중인 사례가 있으면 5초마다 다시 조회하며, 조회에 실패한 경우에도 같은 간격으로 다시 시도한다. `usePolling`은 새 조회를 시작하면 이전 조회의 응답을 버리므로, 다른 사례로 이동하는 중 늦게 도착한 이전 사례의 응답이 화면을 덮어쓰지 않는다. 화면을 떠나면 조회를 멈춘다.
- **실행 진행 표시:** 실행 기록이 끝난 Node를, `next`가 실행 중이거나 멈춘 Node를 나타내며, `FlowGraph`는 실행된 Node와 지나간 Edge를 강조하고 현재 Node에 테두리를 표시한다. 실행 기록의 현재 Node에는 사례 상태에 따라 「진행 중」, 「대기」, 「실패 위치」, 「중단 위치」를 표시한다. Node 위치는 업무 흐름이 위에서 아래로 읽히도록 직접 배치한다.
- **사례 상세 배치:** 검토 대기와 종료 상태의 사례는 보고서와 담당자 검토 입력을, 그 밖의 사례는 실행 경로를 먼저 표시한다(DESIGN 7.2절).
- **답변·검토 입력:** `CaseActions`는 `waiting.id`를 함께 보내며, 요청이 성공한 뒤에도 다음 상태를 받을 때까지 입력을 비활성화한다. 새 대기가 오면(`waiting.id` 변경) 입력을 초기화한다.
- **공개 API 조회 결과:** 보고서가 있으면 보고서 안에 표시하고, 보고서가 없는 동안(보고서 작성 전이거나 보류 등으로 보고서 없이 끝난 사례)에는 사례 상세에 별도 패널로 표시한다.
- **디자인:** 디자인 원칙, 디자인 값, 구성 요소, 실행 경로 그래프의 표현 규칙은 [DESIGN.md](DESIGN.md)를 따른다.
- **화면:** 대시보드, 사례 목록, 새 문의, 사례 상세(실행 경로·실행 기록·근거·보고서·추가 질문 답변·담당자 검토), 테스트 결과, 처리 흐름, 근거 문서, 검색 근거, 문서 분포, 공개 실종정보 현황. 실행 경로는 vue-flow로 Graph를 그리고 실행된 Node를 강조한다.

### 12.3 검색 근거·문서 분포와 공개 실종정보 현황

- **검색 근거와 문서 분포**는 단위 벡터로 정규화한 문서 임베딩에 PCA를 적용한다. 적재 내용이 같으면 기존 PCA 변환을 재사용한다. 사례의 검색 벡터와 순위는 검색 시점에 기록하므로 화면을 열 때 임베딩 API를 추가로 호출하지 않는다. 검색 차수별 검색어·순위·점수는 `retrieval_rounds`에, 채택·제외 기록은 `evidence_rounds`에 저장한다. 검색 순위와 유사도는 원본 임베딩으로 계산한다. 저장된 벡터는 사례 상세 JSON과 시나리오 결과 파일에서 제외한다. 이전 사례는 병합 뒤 남은 검색 결과만 표시하며 당시 순위와 검색어 좌표는 제공할 수 없다. 검색 근거는 사례별 실행 기록을 조회하는 화면이다.
- **공개 실종정보 현황**은 안전Dream의 공개 목록을 페이지당 최대 100건, 최대 10페이지까지 조회한다. 페이지가 겹치거나 API 보고 건수를 채우지 못하면 부분 집계로 표시한다. 서버는 집계를 30분간 저장하고, 그 안에 다시 조회하면 저장된 결과를 반환한다. 지도 API는 시·도별 집계만 반환한다.
- 시·도 경계는 [geoBoundaries KOR ADM1](https://www.geoboundaries.org/api/current/gbOpen/KOR/ADM1/)의 2021년 단순화 경계(Natural Earth, 공개 도메인)를 사용한다. 주소의 시·도 표기는 서버에서 문자열로 분류한다.
