from collections import Counter
from typing import Any

from app import llm
from app.agent.case_profiles import MISAPPLICATION_EXAMPLES
from app.agent.prompting import case_brief
from app.agent.state import SafeFindState
from app.agent.trace import step
from app.rag.validation import citation_issues, out_of_scope_citations
from app.schemas.case import ClaimCheck, ReportCheck

VALIDATE_INSTRUCTIONS = f"""\
각 안내 문장을 두 가지로 판정한다.
- supported: 함께 제시된 근거 조각의 내용으로 실제로 뒷받침되는가.
  근거에 없는 의무, 절차, 수치, 조문 번호를 담고 있으면 false다.
- applicable: 그 근거가 이 사안의 법적 구분과 신고자 역할에 적용되는가.
  적용 대상이 다른 조문을 이 사안의 대응으로 제시하면 false다. 예: {MISAPPLICATION_EXAMPLES}.
둘 중 하나라도 false이면 reason에 이유를 적는다. 모든 안내를 빠짐없이 판정한다.
"""


def validate_report(state: SafeFindState) -> dict[str, Any]:
    """인용 근거의 존재와 조문 적용 대상을 규칙으로 검사한다.

    규칙을 통과하면 LLM으로 인용이 안내를 뒷받침하고 해당 사안에 적용되는지 검증한다.
    """
    guidance = state["draft_report"]["guidance"]
    docs = state["retrieved_docs"]
    if not guidance:
        issues = ["대응 안내가 작성되지 않았습니다."]
    else:
        issues = citation_issues(guidance, docs) + out_of_scope_citations(guidance, docs, state["case_type"])
    if not issues:
        check = llm.ask(
            ReportCheck,
            VALIDATE_INSTRUCTIONS,
            f"{case_brief(state)}\n\n[안내와 근거]\n{claims_with_evidence(state)}",
        )
        counts = Counter(item.index for item in check.checks)
        expected = set(range(1, len(guidance) + 1))
        missing = sorted(expected - counts.keys())
        duplicated = sorted(index for index, count in counts.items() if count > 1)
        unexpected = sorted(counts.keys() - expected)
        for label, indices in (
            ("판정 누락", missing),
            ("중복 판정", duplicated),
            ("범위를 벗어난 판정", unexpected),
        ):
            if indices:
                issues.append(f"{label}: {', '.join(map(str, indices))}번")
        issues.extend(issue_text(c) for c in check.checks if not (c.supported and c.applicable))

    passed = not issues
    record = {"passed": passed, "issues": issues}
    updates: dict[str, Any] = {"validation_result": record, "validation_history": [record]}
    if passed:
        updates["review_status"] = "WAITING_REVIEW"
        summary = f"근거 검증 통과(안내 {len(guidance)}건)"
    else:
        summary = f"근거 검증 실패({len(issues)}건)"
    return {**updates, **step("validate_report", summary)}


def issue_text(check: ClaimCheck) -> str:
    kind = "근거 불일치" if not check.supported else "적용 대상 불일치"
    return f"{check.index}번 안내({kind}): {check.reason}"


def claims_with_evidence(state: SafeFindState) -> str:
    docs_by_id = {doc["chunk_id"]: doc for doc in state["retrieved_docs"]}
    blocks = []
    for number, item in enumerate(state["draft_report"]["guidance"], start=1):
        evidence = "\n".join(f"[{cid}] {docs_by_id[cid]['content']}" for cid in item["chunk_ids"])
        blocks.append(f"안내 {number}: {item['text']}\n근거:\n{evidence}")
    return "\n\n".join(blocks)
