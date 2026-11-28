# 시스템 아키텍처

TechResolve AI는 공개 Streamlit 기술지원 데이터에 기반한 로컬 지원 업무 도구이다. 사용자 문의와 시스템의 가설, 검색 근거, 사람의 검토 및 실제 해결 결과를 구분한다. 외부 티켓 변경이나 사용자 코드를 자동 실행하지 않는다.

## 1. 데이터 흐름

`app/services/collect.py` → `data/corpus.jsonl` 및 `collection_manifest.json` → `app/rag/ingest.py` → `chunks.jsonl`, `index_manifest.json`, ChromaDB → `app/rag/retriever.py`.

- 데이터: Streamlit 공개 이슈 6,152개(수집 기록 기준 open 1,001, closed 5,151), 댓글 21,428개(이슈 문서 내부), 공식 문서 8개, 릴리스 104개. 총 6,264문서.
- 평가 사례 15개와 개발/관련 제외 이슈 11개를 인덱스에서 제외한다. 직접 참조를 포함하는 이슈는 제외하고 해당 댓글 및 후속 댓글을 정리하는 방식도 사용한다. 간접적인 정답 유출 가능성은 남는다.
- GitHub 페이지 단위 캐시 및 rate-limit 대응, 중복 식별자 관리, PR 제외. 수집 시점이 서로 다른 캐시와 최신 문서가 포함된 회고적 스냅샷이다.
- 인덱싱 시 알림 인용 일부 제거, 사용자 홈 경로 및 민감 패턴 마스킹, 의미 없는 짧은 텍스트 제거. 최종 42,305 Chunk는 9개 민감 패턴 검사에서 탐지 0으로 기록되었다. 완전한 익명화 또는 원본 안전성 보장은 아니다.
- 공식 문서 출처: https://docs.streamlit.io/ ; 공개 이슈: https://github.com/streamlit/streamlit/issues ; 릴리스: https://github.com/streamlit/streamlit/releases .

## 2. Hybrid RAG

RecursiveCharacterTextSplitter의 chunk_size=900, chunk_overlap=150. 제목과 본문을 함께 검색 표현으로 사용하고 인용 본문과 출처 메타데이터를 유지한다. ChromaDB cosine 검색과 BM25를 동일 Chunk 스냅샷에서 수행한다. BM25는 API 이름·버전 등의 원형과 분리 토큰을 활용한다.

RRF 점수: 각 검색기의 순위 r에 대해 `sum(1/(60+r))`. 점수의 단위가 다른 Dense/BM25를 순위로 통합한다. 기본 검색 후보 20개, 반환 6개, 동일 문서 최대 2 Chunk. 평가에서는 검색 결과를 문서 ID로 중복 제거한다.

Agent는 여러 질의를 순환 결합하고, 이전에 수용된 근거를 우선 보존하며 최대 36 Chunk를 상태에 유지한다. 평가 대상 자체의 문서는 검색 후 제외한다. 출처 종류, 작성자 역할, 버전 및 수집 시각을 판단에 활용하지만 출처 등급 자체가 정확성을 보장하지는 않는다.

## 3. LangGraph

`app/agent/graph.py`의 StateGraph는 실제 노드 함수와 조건부 Edge를 정의한다. `Services(ask, search)`로 모델·검색 의존성을 주입할 수 있어 모의 테스트와 LIVE 실행을 분리한다.

```mermaid
flowchart TD
  S[START] --> C[classify_case]
  C -->|검색 가능| R[retrieve_guidance]
  C -->|추가 사실 필요| Q[request_more_info]
  C -->|지원 범위 밖 등| E[escalate_case]
  Q -->|입력| C
  Q -->|빈 답변| H[hold_case]
  R --> A[evaluate_evidence]
  A -->|충분| D[create_draft]
  A -->|근거 부족| F[refine_search]
  F -->|신규 질의| R
  F -->|질의 없음| Q
  F -->|질문 불가| E
  A -->|필수 정보 필요| Q
  A -->|제한 도달| E
  D --> V[validate_report]
  V -->|통과| U[human_review]
  V -->|실패·재작성 가능| W[rewrite_draft]
  W --> V
  V -->|재작성 제한 도달| E
  U -->|수정| I[revise_report]
  I --> V
  U -->|승인·중복 후보| B[finalize_duplicate]
  U -->|승인·안내| K[confirm_resolution]
  U -->|승인·이관| E
  U -->|반려·수정 제한| H
  K -->|yes / unknown| T[finalize_report]
  K -->|no·관찰 결과 있음| N[diagnose_again]
  K -->|추가 진단 불가| E
  N -->|신규 질의| R
  N -->|질의 없음| E
  E --> Z[END]
  H --> Z
  B --> Z
  T --> Z
```

도식은 실제 `routing.py`를 요약한 것이며 질문/이관 선택에는 질문 존재와 횟수 제한 조건이 함께 적용된다.

| State 그룹 | 주요 필드 |
|---|---|
| 문의 | `case_id`, `input_text`, `source_issue`, `classification`, `output_language` |
| 검색 | `search_mode`, `search_queries`, `used_search_queries`, `retrieved_docs`, `index_snapshot` |
| 평가 | `evidence_assessment`, `evidence_sufficient`, `validation_result` |
| 보고서 | `draft_report`, `final_report`, `review_status`, `review_feedback` |
| 실행 제어 | `clarification_count`, `retry_count`, `rewrite_count`, `revision_count`, `diagnostic_count` |
| 결과 | `execution_status`, `hold_reason`, `resolution_feedback`, `failed_attempts`, 누적 `trace` |

| 반복 제한 | 값 |
|---|---:|
| 추가 질문 | 2 |
| 재검색 | 2 |
| 자동 재작성 | 2 |
| 담당자 수정 | 2 |
| 추가 진단 | 1 |

위 값은 해당 코드 경로에서 검사하는 카운터 제한이다. LLM judge의 잘못된 주장 번호 반환 시 동일 초안을 한 번 다시 평가하는 별도 처리도 있다.

## 4. 행동별 근거 및 검증

- Guide: 증상/원인, 해결/우회법, 적용 조건/버전.
- Duplicate Candidate: 증상/원인, 동일 조건 비교, 적용 조건/버전. 중복 근거는 과거 이슈여야 하며 자동 중복 확정이 아니다.
- Escalate: 증상/원인, 조사 필요 근거. 지원 범위 밖 등 일부는 바로 종료한다.
- Clarification: 필수 추가 사실 요청. 빈 입력은 보류로 종료한다.

`validate_report`는 필수 topic, 인용 ID, 승인된 topic별 근거, 업무 판단 일치 여부를 검사한 뒤 LLM으로 주장 지지·적용 가능성·안전성·원문 일치·한계를 검토한다. 실패 시 재작성한다. 내부 검증 통과는 기술적 사실 정확도나 실제 해결 성공의 증명이 아니다.

## 5. API, 저장 및 다국어 처리

`GET /api/health`, `/api/issues`, `/api/cases`, `/api/cases/{case_id}`, `/api/metrics`; `POST /api/cases`, `/api/cases/{case_id}/resume`. API는 로컬 평가 이슈의 입력만 노출하며 참조 댓글은 노출하지 않는다. 재개 요청에는 revision 및 interrupt 종류를 확인한다. 로컬 단일 워커용 RLock을 사용한다.

`web_cases.sqlite`는 웹 사례, `web_checkpoints.sqlite`는 웹 그래프, `checkpoints.sqlite`는 CLI 그래프 상태를 저장한다. 인덱스 스냅샷 변경 시 기존 대기 사례 재개가 제한될 수 있다. 벤치마크 체크포인트는 별도 JSONL 결과 관리이다.

Web 기본 `output_language=ko`, 선택 `auto`는 문의 언어에 맞춤. 한국어 정책은 자연어 필드만 한국어로 생성하고 검색 질의는 영어 기술 표현을 사용하도록 지시한다. 내부 enum, schema key, 인용 ID, URL, 코드, 원문 오류는 유지한다. 모든 출력 언어를 강제 검증하는 방식은 아니다. Vue는 제한된 Markdown 파서를 사용하며 외부 HTML을 실행하지 않는다. 수정 전후 비교는 현재 페이지 메모리에만 유지한다.
