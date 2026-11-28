# ARTTRACE

Getty의 Knoedler 장부에서 작품 후보를 비교하고, 거래 기록의 근거와 후속 조사 과정, 검토 이력을 확인하는 로컬 조사 콘솔이다.

## 실행

Python 3.11 이상과 uv가 필요하다. 프로젝트 루트에서 다음 명령을 실행한다.

```powershell
uv sync --locked
New-Item -ItemType Directory -Force .arttrace
curl.exe --fail --location "https://jpgt-or-prd-provenance-index-csv.s3.us-west-2.amazonaws.com/knoedler/knoedler.csv" --output .arttrace/knoedler.csv
uv run python -m arttrace ingest .arttrace/knoedler.csv
uv run python -m arttrace serve
```

브라우저에서 `http://127.0.0.1:8765`를 연다. **조사 현황**에서 검토 대기 건과 최근 갱신한 조사를 확인한다. **작품 카탈로그**에서 작품명·작가·소장번호를 검색하고 연결된 장부 행으로 조사를 시작한다. **자료 검색**에서는 소장번호가 없는 기록을 포함해 전체 Getty 장부를 조회할 수 있다.

**작품 카탈로그 → 예시로 조사해 보기**에서 *The Coming Storm* 조사를 시작할 수 있다. **조사 리플레이**에서 재고 번호 `12705` 조회로 새 기록을 찾은 단계와 사건에 반영한 단계를 확인한다. 기록 상세에서 전사 필드와 Getty 원본 주소를 볼 수 있다. 조사 대상을 선택하거나 후보를 기각하려면 **기록 대조**로 돌아간다.

`.arttrace/`에는 원본 CSV, 장부 스냅샷, 조사 체크포인트가 저장된다. 원본과 로컬 실행 데이터는 [Getty의 Knoedler 데이터셋 및 이용 조건](https://github.com/thegetty/provenance-index-csv/tree/main/knoedler)을 참조한다.

전시실 회화 이미지는 [National Gallery of Art](https://www.nga.gov/artworks/105-george-iv-prince-wales)와 [The Metropolitan Museum of Art](https://www.metmuseum.org/art/collection/search/436482)의 공개 이미지다. 렌더러는 Three.js r187의 WebGPU 빌드이며 [MIT 라이선스](arttrace/web/vendor/three/LICENSE)를 함께 제공한다.

## 모델 설정

OpenAI 모델로 후속 검색 계획을 실행하려면 프로젝트 루트에서 `.env.example`을 `.env`로 복사하고 `OPENAI_API_KEY` 값을 채운 뒤 서버를 다시 시작한다. 기본 모델은 `gpt-6.1-terra`이며 `ARTTRACE_OPENAI_MODEL`로 변경할 수 있다. 환경 변수에 같은 이름의 값이 있으면 그 값이 우선한다. 키 없이 실행하면 재고 번호를 사용하는 기본 검색 규칙이 작동한다. 모델을 사용한 조사에서는 **조사 리플레이**에서 모델, 선택한 검색 조건, 장부 근거를 확인한다.

## 검증

```powershell
uv run pytest -q
```

실제 장부를 사용하는 통합 테스트는 `.arttrace/knoedler.csv`가 없으면 건너뛴다. 모델과 장부 스냅샷을 설정한 뒤 `uv run python -m arttrace.evaluation`을 실행하면 다섯 사례를 비교한다. 실제 모델 호출이 발생하며, 결과와 체크포인트는 새 `.arttrace/live-eval-*/` 폴더에 저장한다. 평가 절차는 [테스트 계획](docs/TEST_PLAN.md), 관찰된 결과는 [검증 기록](docs/TEST_RESULTS.md), 자료 출처와 적용 범위는 [자료 설명](docs/DATA.md)을 참고한다.
