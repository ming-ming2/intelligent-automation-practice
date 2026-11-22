"""공식 문서를 분할하고 임베딩해 ChromaDB에 적재한다.

python -m app.rag.ingest로 실행한다. 대상 문서와 메타데이터는 data/official_docs/sources.json에 정의한다.
적재할 때 기존 컬렉션을 초기화한 뒤 모든 문서를 다시 적재한다.
"""

import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from app.config import settings
from app.rag.retriever import vector_store

ARTICLE_HEADING = re.compile(r"^제\s*\d+\s*조(?:의\s*\d+)?\s*\([^)]*\)", re.MULTILINE)
# 부칙 속 조문 번호가 본문 조문으로 인식되지 않도록 법령 본문과 구분한다.
ADDENDA_HEADING = re.compile(r"^부\s*칙\s*[<(]", re.MULTILINE)
STATUTE_TYPES = {"law", "administrative_rule"}
# 조문 경계를 우선 사용하고, 길이 제한을 넘으면 문단과 줄 경계를 차례로 적용한다.
SEPARATORS = [r"\n(?=제\s*\d+\s*조)", r"\n\n", r"\n", r" ", r""]


def extract_text(path: Path) -> str:
    match path.suffix.lower():
        case ".txt":
            text = path.read_text(encoding="utf-8")
        case ".html" | ".htm":
            soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
            for tag in soup(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            text = soup.get_text("\n")
        case ".pdf":
            text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        case _:
            raise ValueError(f"지원하지 않는 형식: {path.name}")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def without_addenda(text: str) -> str:
    match = ADDENDA_HEADING.search(text)
    return text[: match.start()].rstrip() if match else text


def sections_in(text: str, start: int, end: int) -> str:
    """발췌문에 포함된 모든 조문 제목을 반환한다.

    발췌문 시작 지점에서 이어지는 조문도 포함한다. 조문 구조가 없는 문서에는 빈 문자열을 반환한다.
    """
    headings = list(ARTICLE_HEADING.finditer(text))
    carried = [match.group(0) for match in headings if match.start() <= start][-1:]
    inside = [match.group(0) for match in headings if start < match.start() < end]
    return ", ".join(carried + inside)


def chunk_source(source: dict, splitter: RecursiveCharacterTextSplitter) -> list[Document]:
    text = extract_text(settings.official_docs_dir / source["file"])
    if source["source_type"] in STATUTE_TYPES:
        text = without_addenda(text)
    chunks = splitter.create_documents([text])
    documents = []
    for index, chunk in enumerate(chunks):
        start = chunk.metadata["start_index"]
        documents.append(
            Document(
                page_content=chunk.page_content,
                metadata={
                    "chunk_id": f"{source['document_id']}-{index:03d}",
                    "document_id": source["document_id"],
                    "title": source["title"],
                    "source_type": source["source_type"],
                    "publisher": source["publisher"],
                    "source_url": source["source_url"],
                    "section": sections_in(text, start, start + len(chunk.page_content)),
                    "version": source["version"],
                    "retrieved_at": source["retrieved_at"],
                    "chunk_index": index,
                },
            )
        )
    return documents


def main() -> None:
    sources = json.loads((settings.official_docs_dir / "sources.json").read_text(encoding="utf-8"))
    missing = [s["file"] for s in sources if not (settings.official_docs_dir / s["file"]).exists()]
    if missing:
        sys.exit(f"원문 파일이 없습니다: {', '.join(missing)} (data/official_docs/에 넣은 뒤 다시 실행)")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=SEPARATORS,
        is_separator_regex=True,
        add_start_index=True,
    )
    documents = []
    for source in sources:
        chunks = chunk_source(source, splitter)
        print(f"{source['document_id']}: {len(chunks)}개 청크")
        documents.extend(chunks)

    store = vector_store()
    store.reset_collection()
    store.add_documents(documents, ids=[doc.metadata["chunk_id"] for doc in documents])
    print(f"적재 완료: 문서 {len(sources)}종, 청크 {len(documents)}개 → {settings.chroma_dir}")


if __name__ == "__main__":
    main()
