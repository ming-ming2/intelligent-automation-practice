# ChainGuard AI

공개 이더리움 거래와 공식 AML 문서를 연결해 **사전 조사 → 추가 확인 → 보고서 초안 → 담당자 검토 → 최종 확정**을 수행하는 학술 데모입니다.

블록체인의 거래 공개성과 별개로 남아 있는 조사 업무를 지원합니다. 거래 목적·실제 소유자·범죄 여부를 확정하지 않습니다. 모든 사례의 접수 사유와 담당자 의견은 시연용 업무 상황이며, 공개 주소에 대한 혐의를 의미하지 않습니다.

## 현재 구현 상태

| 기능 | 상태 |
|---|---|
| Next.js 조사 화면·이력·공식 문서 현황 | 구현·브라우저 확인 |
| 실제 Blockscout 거래 스냅샷 | 수집 완료·조회 확인 |
| 공식 OFAC 목록 ETH 주소 정확 일치 | 124개 주소 수집·테스트 |
| 공식 문서 페이지별 청킹·Chroma 검색 | OFAC 28p + FinCEN 12p → 61 chunks |
| 한국어 근거 읽기 | 61개 구간 편집 요약·조사 활용 표시·영어 원문 펼치기 |
| LangGraph 조건부 재검색·상대방 추가 조회 | 실제 실행·테스트 |
| 보고서 초안·JSON 다운로드·브라우저 인쇄 | 구현·초안/최종본 화면 확인; 인쇄 출력은 미검증 |
| Human Review interrupt/resume | 추가 조사·완료·보류 구현·검증 |
| SQLite 조사 저장·영속 체크포인트 | 구현·재시작 후 재개 테스트 |
| OpenAI 의미 임베딩·질의·행동 판단·보고서 요약 | 연결 코드 구현, 실제 키 호출은 미검증 |
| Etherscan 실시간 일반 거래 조회 | 연결 코드 구현, 실제 키 호출은 미검증 |
| FATF PDF 수집 | 403 응답으로 실패·실패 상태 공개 |

### 중요한 실행 모드 구분

**키 없이 실행:** 실제 공식 문서를 로컬 어휘 해싱 벡터로 Chroma에서 검색합니다. 후속 행동은 공개된 프로젝트 규칙으로 선택하고, 보고서 요약은 코드로 생성합니다. UI에 `LOCAL_RULES / LLM 미사용`으로 표시합니다. 이 모드를 LLM 기반 Agentic AI 성능 검증으로 주장하지 않습니다.

**OpenAI 키 설정 후 실행:** `text-embedding-3-small`로 문서를 인덱싱하고 LLM이 검색 질의, 재검색, 근거 기반 후속 행동, 보고서 요약을 생성합니다. 서버가 근거 ID·추가 조회 대상·반복 한도를 검증합니다. 로컬 인덱스와 별도 컬렉션을 사용합니다. 발표 전 이 모드에서 다섯 사례를 추가 검증해야 합니다.

## 빠른 실행

필요 환경: Python 3.12+, Node.js 22+. 현재 검증 환경은 macOS / Python 3.12 / Next.js 16입니다.

이 프로젝트는 팀 과제 저장소의 `박정엽/chainguard-ai/` 폴더에 있습니다. 저장소를 복제한 뒤 아래 폴더로 이동하세요. 이후 모든 실행·설치 명령은 이 프로젝트 폴더에서 실행합니다.

```bash
cd "박정엽/chainguard-ai"
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

수집된 스냅샷을 포함하므로 기본 실행에는 데이터 재수집이나 API 키가 필요하지 않습니다.

```bash
bash scripts/dev.sh
```

접속: [데모 화면](http://127.0.0.1:3100), [FastAPI 문서](http://127.0.0.1:8100/docs).

각각 다른 터미널에서 실행할 수도 있습니다.

```bash
# 터미널 1 / chainguard-ai 폴더
PYTHONPATH=backend .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

```bash
# 터미널 2 / chainguard-ai 폴더
npm --prefix frontend run dev
```

### LLM 모드 설정

```bash
cp .env.example .env
```

루트 `.env`의 `OPENAI_API_KEY`에 자신의 키를 입력하고 백엔드를 재시작합니다. 키는 채팅이나 브라우저 폼에 입력하지 않습니다. 기본 모델은 `gpt-4.1-mini`이며 계정에서 사용할 수 있는 모델로 `OPENAI_MODEL`을 변경할 수 있습니다. 인덱싱과 LLM 호출에는 API 비용이 발생합니다.

`ETHERSCAN_API_KEY`를 추가하면 실시간 조회 선택이 활성화됩니다. 스냅샷 데모에는 필요하지 않습니다. 실시간 API 요청은 조사 주소당 최대 3페이지·300건으로 제한합니다. ETH 일반 거래만 지원하며 ERC-20·내부 거래는 포함하지 않습니다.

기본 프론트엔드 프록시는 `127.0.0.1:8100`을 사용합니다. 포트를 바꾸는 경우 프론트 실행 환경의 `BACKEND_URL`도 변경하세요. 루트 `.env`는 Python에서 읽으며 Next.js의 프로젝트 루트는 `frontend/`입니다.

## 권장 시연

1. `새 조사 접수`에서 `공개 거래 사전 조사`를 선택하고 시작합니다.
2. 거래 사실, 문서 원문·페이지, 조사 체크리스트를 확인합니다.
3. `실행 워크플로우`에서 실제 Node와 `report` 분기를 확인합니다.
4. 보고서 초안과 미확인 항목을 확인합니다.
5. 담당자 의견에 “상대방의 공개 거래 기록을 추가 확인해 주세요”를 입력하고 `추가 조사`를 누릅니다.
6. `rewrite → retrieve → expand` 경로, 근거 ID, 실제 상대방 거래 추가 조회를 확인합니다.
7. 보완된 보고서를 확인하고 `검토 완료`로 최종 확정합니다.

검색 실패 후 복구는 `검색 근거 보완` 사례로 별도 시연합니다. 의도적으로 실패 질의를 넣는 **통제 사례**이며 일반 검색 품질 평가가 아닙니다. 이 사례는 초기 검색 예산을 이미 사용하므로 기본 사례와 추가 조사 횟수가 다를 수 있습니다.

[5~7분 시연 순서](docs/demo-script.md) · [설계와 기업 가치](docs/architecture.md)

## 검증

```bash
.venv/bin/python -m pytest backend/tests -q
.venv/bin/python scripts/evaluate.py
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

`evaluate.py`는 실제 스냅샷·공식 문서를 사용해 다섯 업무 사례를 실행하고 결과를 `docs/evaluation-results.json`에 기록합니다. 키 없이 수행하는 규칙 기반 기준선 검증이며 LLM 성능 평가는 아닙니다. 단위 테스트의 합성 데이터와 외부 오류 통제는 별도로 명시했습니다.

[테스트 결과와 개선 실험](docs/test-results.md)

## 데이터

재수집은 인터넷 접근이 필요한 선택 단계입니다. 기본 수집기는 기존 원본을 재사용합니다. 목록의 최신화는 원본·스냅샷을 별도 백업한 뒤 새 실행 폴더에서 수집하는 방식으로 수행하세요.

```bash
.venv/bin/python scripts/collect_data.py
```

- 원본 PDF와 전체 SDN XML은 `data/raw/`에 저장하고 Git에서 제외합니다.
- `data/snapshots/`에는 출처·수집 시점·원본 해시가 있는 실제 거래와 ETH 주소 목록, 공식 문서에서 추출한 텍스트를 보관합니다.
- 공식 자료와 거래를 결합한 합성 업무 요청을 사용하므로 현재 설명 수준은 **Level B**입니다.
- 공개 주소와 실명을 연결하지 않습니다. 제재 데이터는 주소·공식 entry ID·프로그램만 저장합니다.
- 전체 기록 수집을 보장하지 않으며, 부분 조회라는 사실을 보고서에 표시합니다.

[데이터 설명](docs/data-description.md) · [데이터 매니페스트](data/data_manifest.csv)

## 구조

```text
backend/app/
  main.py          FastAPI, background execution, persistent cases
  graph.py         StateGraph, bounded routing, interrupt/resume
  knowledge.py     official-document Chroma retrieval
  blockchain.py    actual snapshots / Etherscan, Decimal calculations
  models.py        input and LLM output validation
frontend/          Next.js Korean investigation workspace
scripts/           collection, five-case evaluation, local launcher
data/snapshots/    actual source data + provenance
docs/              design, demo, validation, contributions
```

## 현재 한계와 제출 전 할 일

- 실제 OpenAI 키로 LLM 경로를 검증하고 선택 근거의 적용성을 사람이 확인해야 합니다. 근거 ID 일치만으로 문장의 사실성까지 보장하지는 않습니다.
- 현재 수집 성공 문서는 미국 기관의 두 문서입니다. 국제·국내 업무를 설명하려면 FATF·국내 공식 문서를 추가하고 적용 범위를 구분해야 합니다.
- 로컬 규칙 모드의 체크리스트는 프로젝트 정책으로 구성됩니다. LLM이 모든 조사 항목을 동적으로 생성하는 구현은 포함하지 않습니다.
- ETH 일반 거래만 분석하며 온체인 전체 자금 흐름을 재구성하지 않습니다.
- 로그인·권한·운영 보안·다중 사용자 기능은 데모 범위에서 제외했습니다. 로컬 인터페이스에만 바인딩합니다.
- 측정된 수동 업무 비교가 없으므로 시간·비용 절감률 또는 자금세탁 탐지 정확도를 주장하지 않습니다.
- 발표자료·시연 영상은 아직 제작하지 않았습니다. 팀원별 기여는 [기여도 문서](docs/contribution.md)에 실제 작업 기준으로 작성하세요.

의존성의 검증 시점 버전은 `backend/requirements.lock.txt`, `frontend/package-lock.json`에 기록했습니다.
