# SafeFind AI

| 항목 | 내용 |
|---|---|
| 아키텍처 | [ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| 검증 | [TEST_PLAN.md](docs/TEST_PLAN.md) |

---

## 1. 개요

SafeFind AI는 실종 문의·제보를 검토하는 담당자가 필수 정보를 확인하고 공식 근거를 찾도록 돕는다. 경찰청 안전Dream의 실종경보·실종검색 API와 공식 문서를 활용해 대응 보고서 초안을 작성하고, 모의 담당자가 검토한 뒤 확정한다. 시연과 테스트에는 합성 문의를 사용한다.

처리 흐름은 다음과 같다. 각 단계의 분기 조건은 [ARCHITECTURE.md](docs/ARCHITECTURE.md) 3절을 따른다.

1. 긴급 신고가 필요한 상황이면 112·182 공식 신고 채널을 먼저 안내한다.
2. 문의 유형을 분류하고, 유형별 필수 정보가 부족하면 문의자에게 추가 질문한다.
3. 필요한 경우 안전Dream 공개 API를 조회한다.
4. 공식 문서를 검색하고, 유형별 필수 근거 항목을 충족하지 못하면 검색어를 바꾸어 재검색한다.
5. 검색된 근거로 보고서 초안을 작성하고, 인용과 적용 대상을 검증한다. 검증에 실패하면 초안을 재작성한다.
6. 담당자가 보고서를 승인, 수정 요청 또는 반려한다.

---

## 2. 구성

| 구성요소 | 위치 | 역할 |
|---|---|---|
| LangGraph Agent | `app/agent/` | State, Node, 조건부 분기, Human-in-the-loop |
| RAG | `app/rag/` | 공식 문서 적재·검색, 인용 규칙 검사 |
| 안전Dream 클라이언트 | `app/services/police_api.py` | 실종경보·실종검색 조회(실제·모의) |
| 백엔드 | `app/main.py`, `app/api/` | Graph 실행·재개 API, 웹 Console 제공 |
| 웹 콘솔 | `console/` | 문의 입력·검토, 처리 흐름·보고서·검색 근거 확인, 시·도별 공개 실종정보 현황 |
| 시나리오 실행기 | `app/scenario_runner.py` | 테스트 시나리오를 실제 Graph로 실행 |
| 데이터 | `data/official_docs/`, `data/mock/` | 공식 문서 원문 5종, 모의 API 응답 |

전체 디렉터리 구조는 [ARCHITECTURE.md](docs/ARCHITECTURE.md) 2절을 따른다.

---

## 3. 요구 환경

| 항목 | 조건 |
|---|---|
| Python | 3.12 |
| Node.js | 20.19 이상인 20.x 또는 22.12 이상(웹 콘솔 빌드) |
| OpenAI API 키 | 문의 분석, 문서 적재, 검색어 임베딩에 사용 |
| 안전Dream Open API 인증키 | `POLICE_API_MODE=live`에서만 필요하다. 모의 모드는 인증키 없이 실행한다 |

---

## 4. 설치

프로젝트 루트에서 실행한다.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location console
npm.cmd ci
Pop-Location
```

`py` 명령이 없다면 `python --version`이 3.12인지 확인하고 `python -m venv .venv`를 사용한다.

### macOS·Linux

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
(cd console && npm ci)
```

---

## 5. 설정

`.env.example`을 복사하여 프로젝트 루트에 `.env`를 만들고 값을 입력한다. `.env`는 저장소에 포함하지 않는다.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

macOS·Linux에서는 `test -f .env || cp .env.example .env`로 복사한다. 시연과 시나리오 실행에는 `POLICE_API_MODE=mock`을 사용한다.

| 변수 | 기본값 | 설명 |
|---|---|---|
| `OPENAI_API_KEY` | — | 문의 분석과 임베딩을 실행할 때 필요 |
| `OPENAI_MODEL` | gpt-5-mini | 대화 모델 |
| `OPENAI_EMBEDDING_MODEL` | text-embedding-3-small | 임베딩 모델 |
| `POLICE_API_MODE` | mock | `mock`은 모의 응답, `live`는 안전Dream API 실제 호출 |
| `POLICE_API_MOCK_RESULT` | normal | 모의 응답 유형: normal(가상 데이터), empty(0건), error(연결 실패), rate_limited(조회 한도 초과) |
| `SAFE182_ESNTL_ID`, `SAFE182_AUTH_KEY` | — | 안전Dream 고유 ID와 인증키. `live`에서 필수 |

---

## 6. 공식 문서 적재

첫 실행에 `data/chroma/`가 비어 있거나 공식 문서를 갱신할 때 실행한다.

```powershell
& .\.venv\Scripts\python.exe -m app.rag.ingest
```

macOS·Linux에서는 `.venv/bin/python -m app.rag.ingest`를 사용한다.

이 명령은 공식 문서 5종을 분할하고 임베딩해 전체 컬렉션을 다시 만든다. 기존 검색 자료를 갱신할 때는 백엔드를 종료한 뒤 적재하고, 적재가 끝나면 서버를 시작한다.

---

## 7. 실행

### 7.1 웹 콘솔

웹 콘솔을 빌드한 뒤 백엔드를 시작한다. 명령은 프로젝트 루트에서 실행한다.

```powershell
Push-Location console
npm.cmd run build
Pop-Location
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

macOS·Linux에서는 `(cd console && npm run build)`로 빌드하고 `.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`으로 서버를 시작한다.

브라우저에서 [웹 콘솔](http://127.0.0.1:8000/)을 열고, [그래프 API](http://127.0.0.1:8000/api/graph)가 JSON을 반환하는지 확인한다. 8000번 포트를 사용 중이면 실행 명령의 `--port 8080`과 접속 주소의 `8080`을 함께 사용한다.

FastAPI가 빌드된 웹 콘솔과 API를 함께 제공한다. 처음 `console/dist`를 생성할 때는 빌드 후 백엔드를 시작한다. 백엔드 코드를 수정했다면 서버를 재시작한다. 인증 기능이 없는 시연용 서버이므로 `127.0.0.1`에 바인딩하고 워커 1개로 실행한다.

프런트엔드를 개발할 때는 별도 터미널에서 Vite를 실행하고, `SAFEFIND_API`에 백엔드 주소를 지정한다. 아래는 백엔드를 8080에서 실행한 예다.

```powershell
Set-Location console
$env:SAFEFIND_API = 'http://127.0.0.1:8080'
npm.cmd run dev
```

개발 화면은 Vite가 출력한 주소(기본 `http://localhost:5173`)에서 연다.

### 7.2 시나리오 실행

```powershell
$env:POLICE_API_MODE = 'mock'
& .\.venv\Scripts\python.exe -m app.scenario_runner
# 대표 사례만 실행
& .\.venv\Scripts\python.exe -m app.scenario_runner TC-01 TC-02 TC-04 TC-05 TC-06
```

- 시나리오마다 모의 응답 유형을 지정하므로 `POLICE_API_MODE=mock`에서 실행한다.
- 실행 결과는 `results/`에 시나리오별 JSON으로 저장된다. 웹 콘솔의 「테스트 결과」에서 핵심 경로와 종료 상태의 일치 여부를 확인할 수 있다. 보고서 내용은 인용한 발췌문과 대조해 별도로 검토한다.
- 시나리오 구성, 판정 기준 및 검증 결과는 [TEST_PLAN.md](docs/TEST_PLAN.md)를 따른다.

### 7.3 단위 테스트

```powershell
& .\.venv\Scripts\python.exe -m pytest -q tests/
```

단위 테스트에서는 외부 API와 LLM 호출을 모의 응답으로 대체한다. macOS·Linux에서는 7.2~7.3절의 `& .\.venv\Scripts\python.exe`를 `.venv/bin/python`으로 바꾸고, 모의 모드는 `export POLICE_API_MODE=mock`으로 설정한다.

---

## 8. 데이터

**Level B.** 실제 법령·행정규칙·경찰청 안내를 공식 근거로 활용하고, 테스트에는 실제 사건과 무관한 문의와 답변을 사용한다.

| 데이터 | 출처·구분 | 활용과 전처리 | 한계 |
|---|---|---|---|
| 법령·행정규칙·안내문 5종 | 국가법령정보센터·경찰청 안전Dream(실제 공개 문서). 출처와 시행일·수집일은 [sources.json](data/official_docs/sources.json)에 기록 | 본문을 분할·임베딩하고, 인용 시 원문과 조문 정보를 연결 | 검색 범위는 적재 문서의 내용에 한정된다. 법령 시행·개정 시 원문을 갱신해야 한다 |
| 실종경보·실종검색 응답 | 경찰청 안전Dream(실제 공개 목록) | 필요할 때 사례에서 조회한다. 서버에서 이름과 사진 등 불필요한 항목을 제외하고, 현황 화면에는 시·도별 건수만 전달한다 | 공개 목록의 등록 건수이며 시·도 정보가 없는 항목도 포함한다 |
| 문의·답변과 모의 API 응답 | [시나리오](tests/scenarios.json)와 [모의 응답](data/mock/police_api.json)(합성) | 추가 질문, 승인, 조회 0건, 연결 실패 등 검증할 분기마다 문의 내용과 모의 응답을 구성했다 | 실제 신고의 표현, 정보 누락·오류, 업무 상황을 모두 재현하지는 못한다 |

실제 신고 원문에는 개인을 식별할 수 있는 정보가 포함될 수 있어, 재현 가능한 가상 문의를 테스트에 사용한다. LLM 전송 전 전화번호 등 일정한 패턴의 식별 정보를 가리지만, 자유 형식으로 입력한 이름이나 간접 식별 정보까지 모두 가릴 수는 없다.

## 9. 시연

「새 문의」에서 TC-01을 선택한다. 긴급 안내와 실행 경로를 먼저 확인하고, 검색 근거에서 채택한 발췌문을 보고서의 같은 인용과 대조한다. 담당자가 승인하면 「최종 보고서」가 표시된다. 단계별로 무엇을 보여줄지와 영상 구간은 [PRD 9.4절](docs/PRD.md#94-시연-영상-구성)에 정리했다.

## 10. 문서

| 문서 | 내용 |
|---|---|
| [PRD.md](docs/PRD.md) | 업무 문제, 기능·데이터 요구사항, 최종 산출물 |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | 시스템 구성, LangGraph Workflow, State·Node 명세, RAG, 공개 API 연동, 웹 Console 구현 |
| [TEST_PLAN.md](docs/TEST_PLAN.md) | 테스트 시나리오, 판정 기준, 결과 기록, 실패 사례와 개선 |
| [DESIGN.md](docs/DESIGN.md) | 웹 Console의 디자인 원칙, 구성 요소, 화면 구성 |
