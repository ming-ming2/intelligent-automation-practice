# ARTTRACE

ARTTRACE는 경매에 위탁된 미술품의 소장·거래 이력을 조사하는 AI 에이전트입니다. Getty가 공개한 Knoedler 재고 장부에서 작품 후보를 찾고, 판매·미판매·반환 기록을 원문과 대조해 출품 심의를 지원합니다.

## 실행

Python 3.11~3.14와 uv를 설치한 환경에서 실행할 수 있습니다. 프로젝트 최상위 폴더에서 다음 PowerShell 명령을 실행합니다.

```powershell
uv sync --locked
New-Item -ItemType Directory -Force .arttrace | Out-Null
curl.exe --fail --location "https://jpgt-or-prd-provenance-index-csv.s3.us-west-2.amazonaws.com/knoedler/knoedler.csv" --output .arttrace/knoedler.csv
uv run python -m arttrace ingest .arttrace/knoedler.csv
uv run python -m arttrace serve
```

서버를 시작한 뒤 브라우저에서 `http://127.0.0.1:8765`에 접속합니다.

## 사용 방법

- **Investigations**에서 검토를 기다리는 조사와 최근에 수정한 조사를 확인합니다.
- **Collection**에서 작품명, 작가 또는 소장번호로 작품을 찾습니다. 작품 상세 화면에서 해당 작품의 장부 기록을 선택하면 조사를 시작합니다.
- **Stock Books**에서 작품명, 작가 또는 재고 번호로 장부 전체를 검색합니다. 소장번호가 없는 기록도 조회할 수 있습니다.

**Collection → 예시로 조사해 보기**에서 *The Coming Storm*의 장부 기록을 조사할 수 있습니다. **조사 리플레이**에서 재고 번호 `12705`로 장부를 다시 검색하고, 새로 찾은 판매 기록을 거래 이력에 반영하는 과정을 확인합니다.

**기록 상세**에는 장부 원문을 옮겨 적은 내용과 Getty 원본 링크가 있습니다. 조사 대상을 선택하거나 후보를 기각할 때는 **기록 대조**로 돌아갑니다.

## 모델 설정

추가 검색에 OpenAI 모델을 사용하려면 프로젝트 최상위 폴더의 `.env.example`을 `.env`로 복사한 뒤 `OPENAI_API_KEY`를 입력하고 서버를 다시 시작합니다. 기본 모델은 `gpt-6.1-terra`이며, `ARTTRACE_OPENAI_MODEL`로 변경할 수 있습니다. 환경 변수와 `.env`에 같은 항목을 설정한 경우에는 환경 변수의 값을 우선 사용합니다.

API 키 없이도 기본 검색 규칙으로 조사할 수 있습니다. 모델을 사용하면 **조사 리플레이**에서 모델이 선택한 검색 조건과 그 근거가 된 장부 기록을 확인할 수 있습니다.

## 검증

```powershell
uv run pytest -q
```

실제 장부를 사용하는 통합 테스트를 실행하려면 `.arttrace/knoedler.csv` 파일이 있어야 합니다. 파일이 없으면 해당 테스트는 생략됩니다. 장부 데이터를 불러오고 API 키를 설정한 뒤 `uv run python -m arttrace.evaluation`을 실행하면 OpenAI 모델로 다섯 가지 사례를 조사하고, 최초 검색 결과와 추가 조사 결과를 비교합니다. 실행할 때마다 `.arttrace/live-eval-*/` 폴더를 새로 생성해 결과와 체크포인트를 저장합니다. [테스트 계획](docs/TEST_PLAN.md) · [검증 기록](docs/TEST_RESULTS.md)

## 자료와 라이선스

다운로드한 CSV, 검색용 장부 스냅샷, 조사 체크포인트는 `.arttrace/`에 저장합니다. [Getty Knoedler 데이터셋](https://github.com/thegetty/provenance-index-csv/tree/main/knoedler) · [자료 출처와 이용 조건](docs/DATA.md)

전시 예시에는 미국 국립미술관과 메트로폴리탄 미술관의 공개 이미지를 사용합니다. 전시 화면은 Three.js r187의 WebGPU 빌드로 구현했습니다. [미국 국립미술관 작품 기록](https://www.nga.gov/artworks/105-george-iv-prince-wales) · [메트로폴리탄 미술관 작품 기록](https://www.metmuseum.org/art/collection/search/436482) · [Three.js MIT 라이선스](arttrace/web/vendor/three/LICENSE)
