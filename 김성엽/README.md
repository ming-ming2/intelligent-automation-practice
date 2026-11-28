# TechResolve AI

**공개 기술지원 지식을 활용하는 RAG + LangGraph 기반 Streamlit 기술지원 워크스페이스**

TechResolve AI는 사용자의 Streamlit 문의를 분석하고, 기존 GitHub 이슈와 공식 문서 및 릴리스 노트를 검색하여 기술지원 안내 또는 중복 이슈 후보, 추가 질문, 담당자 검토용 이관 초안을 제공한다. 사람의 검토와 실제 해결 여부 확인을 별도 단계로 관리한다. 실제 GitHub 티켓 등록·종료, 사용자 환경의 코드 실행 및 자동 복구는 수행하지 않는다.

## 주요 기능

- Dense Retrieval(ChromaDB) + BM25 + Reciprocal Rank Fusion(RRF)
- LangGraph 조건부 분기, 검색 질의 재구성, 근거 평가, 보고서 검증 및 제한된 자동 재작성
- Human-in-the-Loop: 추가 정보, 승인/수정/반려, 해결 여부 확인
- Vue 3 + FastAPI 기반 로컬 웹 서비스, SQLite 처리 이력 및 체크포인트
- 한국어 기본 응답 또는 문의 언어에 맞춤; 한국어 설정에서 영어 기술 검색 질의 생성 지시
- 원문 인용 연결, 제한적 Markdown 렌더링, 코드 펜스의 코드 강조·복사, JSON 내보내기
- 벤치마크 진행률, 사례별 저장, 설정 검증 및 중단 후 재개

## 개발 및 평가 결과 (2026-11-27 기준)

| 항목 | 결과 |
|---|---|
| 수집 문서 | 6,264개 (이슈 6,152, 공식 문서 8, 릴리스 104) |
| 최종 인덱스 | 42,305 Chunk |
| Retrieval 기본 관련성 평가 (15개 질의) | Hybrid Precision@5 0.4933, Recall@5 0.4874, MRR@5 0.8222 |
| Retrieval 엄격 관련성 평가 (7개 질의) | BM25 MRR@5 0.7500, Hybrid 0.6476 |
| 업무 판단 개선 전후 (동일 15개 사례) | 선호 행동 일치 3/15 → 8/15 |
| 실행 기록 | V1 비교군 포함 45건 + V2 15건 |
| 자동화 검증 | Python 93개, JavaScript 6개 통과; Vue build 성공 |

위 성능은 영문 기반 V1/V2 실험의 기록이다. 한국어 및 UI 개선 이후 동일 벤치마크를 재실행하지 않았다. 평가 기준은 AI 보조 검토 초안이며, V2는 동일 사례를 참고해 개선한 결과로 독립 일반화 평가가 아니다. 일반 Hybrid RAG의 선호 행동 일치율(10/15)은 V2(8/15)보다 높았다. 실제 해결률은 측정하지 않았다. 자세한 결과는 [평가 문서](docs/EVALUATION.md) 참조.

## 기술 구성

```mermaid
flowchart TD
  UI[Vue 3] <--> API[FastAPI]
  API <--> DB[SQLite: 사례 및 체크포인트]
  API <--> G[LangGraph]
  G <--> L[OpenAI LLM]
  G <--> R[Hybrid Retriever]
  R <--> C[ChromaDB]
  R <--> B[BM25 / chunks.jsonl]
  S[공개 GitHub 이슈 / 공식 문서 / 릴리스] --> P[수집 및 정제] --> C
  P --> B
```

| 구성 | 기술 / 기본값 |
|---|---|
| LLM | `gpt-5-mini` |
| Embedding | `text-embedding-3-small` |
| Retrieval | Chroma cosine, BM25, RRF k=60 |
| Chunk | 900자, overlap 150자 (character splitter) |
| Retrieval 후보 | candidate_k=20, top_k=6, 문서당 최대 2 Chunk |
| 검증된 환경 | Windows, Python 3.11.9, Node.js 24.19.0, npm 11.17.0, Vite 6.4.6 |

## 설치 및 실행 (Windows PowerShell)

모든 Python 명령은 프로젝트 루트에서 실행한다. 이미 설치된 로컬 환경에서는 설치와 데이터 수집을 반복하지 않는다.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

`requirements-lock.txt`는 검증된 Windows 환경의 `pip freeze` 기록이다. 설치 전 로컬 경로/인증정보가 포함되지 않았는지 확인하고, 동일 환경 재현에 사용할 수 있다. 다른 OS에 그대로 설치됨을 보장하지 않는다.

`.env`가 없을 때만 다음을 실행하고, 로컬에서 필요한 키를 입력한다.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

LIVE 모드는 `OPENAI_API_KEY`와 데이터 및 인덱스가 필요하다. GitHub 토큰은 수집 시 rate limit 완화를 위해 사용한다. 실제 키는 문서나 Git에 저장하지 않는다.

**터미널 1 — 백엔드**

```powershell
python -m uvicorn app.api.server:app --host 127.0.0.1 --port 8000
```

**터미널 2 — 프론트엔드**

```powershell
cd frontend
npm ci
npm run dev
```

이미 설치된 프론트엔드에서는 `npm ci`를 생략할 수 있다. 접속: http://127.0.0.1:5173, API 상태: http://127.0.0.1:8000/api/health, API 문서: http://127.0.0.1:8000/docs.

- DEMO: 합성 UI 시나리오. 실제 검색·LLM·성능 측정이 아니다. 새 환경에서 API 키/인덱스 없이 UI를 체험할 수 있다 (`requirements-web-demo.txt` 사용 가능).
- LIVE: 실제 LLM, 인덱스 검색 및 LangGraph. 기존 스냅샷을 복원하거나 별도로 수집·인덱싱해야 한다.
- `npm run build` 후 백엔드를 재시작하면 `frontend/dist/`가 존재할 때 FastAPI가 정적 파일을 제공한다. 로컬 단일 워커용 구현이며 공개 서비스 배포용 인증/권한 체계는 포함하지 않는다.

## 데이터 준비 및 재현

기존 로컬 데이터가 있다면 **수집 및 인덱싱을 다시 하지 않는다**. `data/corpus.jsonl`, `chunks.jsonl`, `collection_manifest.json`, `index_manifest.json`, `chroma/`, `eval_cases.jsonl`을 하나의 일치하는 스냅샷으로 보존한다. 검색기는 해시, 임베딩 모델 및 Chunk ID 일치 여부를 검사한다.

새로운 실험은 별도 프로젝트 복사본 또는 별도 작업 환경에서 진행한다. 아래는 기존 전체 수집에 사용한 설정이며, 새로 수집하면 데이터 및 성능이 달라질 수 있다. 기존 결과와 동일한 스냅샷을 생성한다는 의미가 아니다.

```powershell
python -m app.services.collect --all --state all --order newest --eval-ids 16773 17029 16429 16270 16630 16686 16783 16523 14799 16729 16570 17074 16697 16997 16281 --exclude-ids 14917 15407 15893 16358 17249 15892 15894 16341 16342 15420 17305
python -m app.rag.ingest
```

수집은 공개 데이터와 캐시를 사용하며 PR·평가 대상·직접 참조를 제외/정리한다. 인덱싱은 민감 패턴을 검사한 후 임베딩을 생성하므로 API 비용이 발생한다. 현 스냅샷은 회고적 자료로 시점 일치(PIT)를 보장하지 않는다. 평가용 qrels, rubric 및 결과는 별도 로컬 자료이며 수집만으로 자동 재생성되지 않는다.

## 검증 명령

```powershell
python -m pytest -q
cd frontend
node --test tests/markdown.test.mjs
npm run build
cd ..
```

CLI 예시 (LIVE 비용 발생):

```powershell
python -m app.main list-cases
python -m app.main run --mode hybrid --text "How can I preserve Streamlit widget state?"
```

대기 중인 CLI 사례는 `python -m app.main resume CASE_ID`로 재개할 수 있다. 완료된 사례를 재개하는 명령은 아니다. Web과 CLI의 체크포인트는 별도이다.

평가 및 벤치마크 재실행 명령은 [EVALUATION.md](docs/EVALUATION.md) 참조. 현재 결과 파일을 덮어쓰지 않는다.

## 디렉터리 구성

```text
app/agent/       State, Node, Edge, 분기 및 보고서 검증
app/api/         FastAPI 및 로컬 사례 저장
app/rag/         인덱싱 및 검색
app/services/    공개 데이터 수집
app/benchmark.py, evaluate.py, main.py
frontend/        Vue, Markdown 렌더러, JS 테스트
tests/          Python 테스트
docs/           설계, 평가, 웹 사용법
data/           로컬 데이터와 평가 자료 (일부 제외 대상)
results/        V1/V2 결과 및 CLI 결과 (로컬)
archive/        이전 구현 백업 (로컬, 버전 검증 필요)
```

`ui.py`는 기존 보조 Streamlit UI이며 주 웹 서비스는 Vue/FastAPI이다. `results/baseline_v1/`은 V1 결과, `results/agent_v2/`는 V2 결과, `results/cli_cases/`는 정리 당시의 개별 CLI 실행 결과이다. 새 CLI 실행 결과는 코드상 `results/` 루트에 생성된다.

## 데이터 공개 및 한계

원본 수집 데이터, 캐시, SQLite, 평가 원문/정답 댓글, 보고서 및 `.env`는 공개하지 않는다. 공개 이슈에도 민감정보가 포함될 수 있으며 정규식 검사는 완전한 익명화가 아니다. `.gitignore`는 이미 추적 중인 파일이나 과거 Git 기록을 제거하지 않는다. Git에 올리기 전 추적 파일과 공개 범위를 검토한다. 출처 링크와 집계 수치 중심으로 성과를 공유하고 원문 재배포는 별도 검토한다.

- 모델의 비결정성, 버전 호환성 및 근거 의미 일치 오류 가능성
- V2의 추가 질문 과다 및 일반 RAG 대비 낮은 선호 행동 일치율
- HITL 수정 전후 비교는 현재 페이지 실행 중 메모리에 유지되며 새로고침 시 사라짐
- 독립 전문가 평가 및 신규 사례 평가, 실제 문제 해결률은 미확정

## 문서

- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — 데이터·RAG·State·Node·Edge
- [EVALUATION.md](docs/EVALUATION.md) — 실험 절차, 수치, 한계
- [V2_DESIGN.md](docs/V2_DESIGN.md) — 판단 개선 과정
- [WEB_GUIDE.md](docs/WEB_GUIDE.md) — 실행 및 시연
