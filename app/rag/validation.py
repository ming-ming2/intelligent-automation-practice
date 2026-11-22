"""보고서의 인용 존재 여부와 조문 적용 대상을 규칙으로 검사한다.

인용 내용이 안내를 뒷받침하는지는 validate_report에서 LLM으로 검증한다.
"""

from typing import Any

from app.rag.article_scopes import applies_to


def citation_issues(guidance: list[dict[str, Any]], docs: list[dict[str, Any]]) -> list[str]:
    retrieved_ids = {doc["chunk_id"] for doc in docs}
    issues = []
    for number, item in enumerate(guidance, start=1):
        if not item["chunk_ids"]:
            issues.append(f"{number}번 안내에 근거가 연결되지 않았습니다.")
        for chunk_id in item["chunk_ids"]:
            if chunk_id not in retrieved_ids:
                issues.append(f"{number}번 안내가 검색되지 않은 근거({chunk_id})를 인용했습니다.")
    return issues


def out_of_scope_citations(
    guidance: list[dict[str, Any]], docs: list[dict[str, Any]], case_type: str
) -> list[str]:
    docs_by_id = {doc["chunk_id"]: doc for doc in docs}
    issues = []
    for number, item in enumerate(guidance, start=1):
        for chunk_id in item["chunk_ids"]:
            doc = docs_by_id.get(chunk_id)
            if doc and not applies_to(doc, case_type):
                issues.append(
                    f"{number}번 안내(적용 대상 불일치): {doc['section']}은 {case_type} 사안에 적용되지 않는 조문입니다."
                )
    return issues
