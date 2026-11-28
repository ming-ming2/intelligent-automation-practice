# 조사 자료

ARTTRACE의 핵심 검색과 평가에는 공개 자료를 사용한다. 최종 평가 다섯 건은 실제 작품 또는 장부 행을 대상으로 했으므로 데이터 활용 수준은 **Level A**다.

| 자료 | 사용 목적과 처리 |
|---|---|
| Getty Provenance Index의 Knoedler 재고 장부 | 실제 전사본 40,253행을 SQLite에 적재한다. 검색용 제목·작가·번호를 정규화하며 전사 내용과 권·쪽·행은 보존한다. 장부 레코드 번호가 중복되는 행은 권·쪽·행을 포함한 키로 구분한다. CC0 1.0. [데이터와 이용 조건](https://github.com/thegetty/provenance-index-csv/tree/main/knoedler) |
| 소장기관 작품 정보 | 작품 열람과 출처 대조에 사용한다. 작가 표기, 소장번호, 작품 이미지와 기관 링크를 제공한다. [National Gallery of Art Open Data](https://github.com/NationalGalleryOfArt/opendata) · [The Met Open Access](https://www.metmuseum.org/hubs/open-access) |
| Getty 재고 번호 연구 사례 | 평가 전에 확인할 사건과 기대 근거를 정하는 데 사용한다. 조사 모델에는 평가용 정답으로 전달하지 않는다. [Getty 연구 사례](https://www.getty.edu/news/uniting-records-from-the-knoedler-archives-for-provenance-research/) |

평가에 사용한 CSV의 SHA-256은 `aeb2e5c283f819f50d47cd3ae6e12c80002deb9c09579b849aacf4151701b77b`다. 적재 과정에서 익명화나 가명화를 하지 않았다. 공개 역사 기록의 거래 당사자 표기를 출처와 함께 보존한다. 오류 주입과 단위 검증에 사용한 입력은 실제 사례 평가에서 제외했다.

검색 범위는 적재한 장부 사본으로 제한된다. 판매·반환의 날짜나 작품 귀속이 불확실하면 원문 필드와 판단 상태를 함께 남긴다. 지도는 장부 주소에서 확인한 도시와 거래 관계를 표시한다.

현재 스냅샷의 카탈로그는 소장기관과 소장번호가 모두 기록된 장부 행 1,063개에서 작품 항목 842개를 구성한다. 기관명과 소장번호가 같은 행을 한 항목에서 보여준다.

카탈로그 842개 항목 중 236개는 로컬 이미지가 있고, 159개는 공개 이미지의 원본 링크가 있다. 나머지 447개는 공개 이미지 출처를 확인하지 못했다. 작품 상세에는 소장기관 원문 또는 식별에 사용한 Wikidata 기록, 이미지 출처와 이용 조건을 표시한다. 신규 목록용 JPEG의 긴 변은 최대 360px, 확대용은 최대 1,400px이다. 수집 제한으로 파일을 내려받지 못한 항목은 **원본 링크** 필터로 찾을 수 있다.

미국 국립미술관, 메트로폴리탄 미술관, 클리블랜드 미술관, 미니애폴리스 미술관, Getty 미술관은 공식 소장번호와 공개 이용 표시를 대조한다. 장부의 `14.40.811.`은 메트의 `14.40.811`과 연결한다. 메트에서 번호가 중복되는 `40.40`, `47.12`는 장부 주석의 현재 작품명과 작가까지 확인했다. [미국 국립미술관 이미지 이용 정책](https://www.nga.gov/terms-and-notices) · [메트로폴리탄 미술관 Collection API](https://metmuseum.github.io/) · [클리블랜드 미술관 Open Access](https://www.clevelandart.org/open-access) · [미니애폴리스 미술관 Open Access](https://github.com/artsmia/collection-info/blob/gh-pages/open-access.md) · [Getty Open Content](https://www.getty.edu/projects/open-content-program/)

시카고 미술관 공개 API로 소장번호가 일치하는 18개 항목에 공식 작품명과 소장기관 페이지를 연결했다. *The Herring Net*과 *The Fountain*은 소장번호가 일치하는 Wikimedia Commons 공개 도메인 이미지를 축소해 함께 제공한다. 확대용 이미지는 긴 변 1,100px, 목록용 이미지는 200px이다. [Art Institute of Chicago API](https://api.artic.edu/docs/) · [The Herring Net 이미지](https://commons.wikimedia.org/wiki/File:1937.1039_-_The_Herring_Net.jpg) · [The Fountain 이미지](https://commons.wikimedia.org/wiki/File:Sargent_-_The_Fountain,_Villa_Torlonia,_Frascati,_Italy,_1907,_1914.57.jpg)

공식 이미지 경로 외에는 Wikidata에서 소장기관과 소장번호가 일치하는 작품을 찾고, Wikimedia Commons 파일이 공개 도메인 또는 CC0인지 확인한다. 여러 작품으로 해석되는 번호는 자동 연결하지 않는다. [Wikidata 데이터 접근](https://www.wikidata.org/wiki/Wikidata:Data_access) · [Wikimedia Commons 이미지 메타데이터](https://commons.wikimedia.org/wiki/Commons:Machine-readable_data)

미국 국립미술관과 메트로폴리탄 미술관의 이미지를 갱신할 때는 FFmpeg가 설치된 환경에서 `python scripts/import_collection_images.py <Getty CSV> <NGA objects.csv> <NGA published_images.csv> <MetObjects.csv>`를 실행한다. [미국 국립미술관 CSV](https://github.com/NationalGalleryOfArt/opendata/tree/main/data) · [메트로폴리탄 미술관 CSV](https://github.com/metmuseum/openaccess)

추가 기관은 `python -m scripts.import_museum_images <스냅샷 SQLite> --mia-zip <Mia 소장품 ZIP>`으로 대조한다. Wikimedia Commons는 `python -m scripts.import_commons_images <스냅샷 SQLite>`로 확인한다. 이전 대조 결과가 있으면 `--cached-only`를 사용한다. 응답이 재시도 대기 시간을 안내하면 다운로드를 일시 중단한다. [Mia 소장품 데이터](https://github.com/artsmia/collection)
