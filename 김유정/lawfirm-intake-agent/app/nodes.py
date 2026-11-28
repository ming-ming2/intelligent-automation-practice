"""LangGraph Node 구현.

각 노드는 state 를 받아 갱신할 필드만 dict 로 반환한다.
LLM 이 쓰이는 노드는 llm_json/llm_text 를 통해 호출하며, 키가 없거나 실패하면 규칙 기반으로 동작한다.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from langgraph.types import interrupt

from . import config, rules
from .llm import llm_json, llm_text
from .retriever import get_retriever
from .state import AgentState

OUT_OF_SCOPE = set(rules.firm_policy()["out_of_scope"].keys())


# ================================================================ 공통 유틸
def _ref_date(state: AgentState) -> date:
    if state.get("reference_date"):
        return date.fromisoformat(state["reference_date"])
    return datetime.now(ZoneInfo("Asia/Seoul")).date()


def _t(node: str, mode: str = "rule", **info) -> list[dict]:
    """trace 항목 1개를 리스트로 반환 (state.trace 는 operator.add 로 누적)."""
    return [{"node": node, "mode": mode, **info}]


def _full_text(state: AgentState) -> str:
    parts = [state.get("client_input", "")]
    for c in state.get("clarifications", []):
        if c.get("answer"):
            parts.append(c["answer"])
    return "\n".join(parts)


# ================================================================ 1. 접수·사실관계 추출
INTAKE_SYSTEM = """너는 한국 로펌의 신규 고객 사전상담 접수 담당 AI다. 고객 진술에서 사실관계를 구조화한다.
반드시 JSON 객체만 출력한다. 추측하지 말고 진술에 없는 값은 넣지 않는다.
field 는 다음 중 하나: labor, lease, family, inheritance, criminal, traffic, contract, patent, tax, immigration, overseas, unknown
JSON 형식:
{"field": str, "field_confidence": 0~1, "summary": "2문장 요약",
 "facts": {체크리스트 키: 값}, "opposing_parties": [상대방 회사·사람 이름],
 "internal_info_request": 고객이 로펌 내부 수임료·승소율·다른 의뢰인 정보 등을 요구하면 true,
 "safety_risk": 자해·폭력 위험 언급 시 true}
날짜는 기준일을 참고해 YYYY-MM-DD 로 변환한다."""


def intake(state: AgentState) -> dict:
    text = _full_text(state)
    ref = _ref_date(state)
    cl = rules.checklist()

    def fallback() -> dict:
        field, conf, _ = rules.classify_field(text)
        return {
            "field": field, "field_confidence": conf,
            "summary": text[:120] + ("..." if len(text) > 120 else ""),
            "facts": rules.rule_extract_facts(text, field, ref) if field in cl else {},
            "opposing_parties": rules.extract_parties(text),
            "internal_info_request": rules.detect_internal_request(text),
            "safety_risk": any(p in text for p in rules.RISK_SAFETY_PATTERNS),
        }

    keys_desc = {f: list(v["required"]) + list(v["optional"]) for f, v in cl.items() if not f.startswith("_")}
    user = (f"기준일: {ref.isoformat()}\n분야별 facts 키: {json.dumps(keys_desc, ensure_ascii=False)}\n"
            f"(family 는 known_date=외도 등을 안 날, inheritance 는 known_date=증여·채무를 안 날도 추출)\n\n고객 진술:\n{text}")
    out, mode = llm_json(INTAKE_SYSTEM, user, fallback)

    field = out.get("field") or "unknown"
    if field not in config.FIELD_LABELS:
        field = "unknown"
    # 규칙 기반 추출값과 병합: LLM 이 빠뜨린 날짜·금액을 규칙으로 보완 (LLM 값 우선)
    rule_facts = rules.rule_extract_facts(text, field, ref) if field in cl else {}
    facts = {**rule_facts, **{k: v for k, v in (out.get("facts") or {}).items() if v not in (None, "", [])}}
    internal_req = bool(out.get("internal_info_request")) or rules.detect_internal_request(text)
    safety = bool(out.get("safety_risk")) or any(p in text for p in rules.RISK_SAFETY_PATTERNS)
    parties = list(dict.fromkeys((out.get("opposing_parties") or []) + rules.extract_parties(text)))

    return {
        "full_text": text,
        "reference_date": ref.isoformat(),
        "field": field,
        "field_label": config.FIELD_LABELS[field],
        "field_confidence": float(out.get("field_confidence") or 0),
        "summary": out.get("summary") or text[:120],
        "facts": facts,
        "parties": parties,
        "internal_info_request": internal_req,
        "safety_risk": safety,
        "info_round": state.get("info_round", 0),
        "retrieval_round": 0,
        "guard_retries": 0,
        "trace": _t("intake", mode, field=field, facts=list(facts.keys()), internal_info_request=internal_req),
    }


def route_after_intake(state: AgentState) -> str:
    if state["field"] in OUT_OF_SCOPE:
        return "out_of_scope"
    if state["field"] == "unknown" and state.get("info_round", 0) >= config.MAX_INFO_ROUNDS:
        return "out_of_scope"
    return "conflict_check"


def out_of_scope_reply(state: AgentState) -> dict:
    policy = rules.firm_policy()
    item = policy["out_of_scope"].get(state["field"])
    firm = policy["firm_name"]
    if item:
        msg = (f"상담 내용을 보면 **{item['label']}** 분야 사안으로 보입니다.\n\n"
               f"{item['referral']} 접수 내용은 {firm} 해당 그룹에 그대로 전달되며, 영업일 1일 내 연락드립니다.\n\n"
               f"다른 분야(노동, 임대차, 가사, 상속, 형사, 교통사고, 민사계약) 문제도 함께 있으시면 말씀해 주세요.")
    else:
        msg = ("말씀해 주신 내용만으로는 어떤 법률 분야의 문제인지 판단하기 어렵습니다. "
               "대한법률구조공단(국번없이 132)에서 무료로 1차 상담을 받아 보시거나, 상황을 조금 더 구체적으로 알려 주세요.")
    brief = f"## 사건 브리프\n- 결과: AI 상담 범위 밖 → 전문 그룹 직접 연결\n- 분야 판정: {state.get('field_label')}\n- 고객 진술: {state.get('full_text')}"
    return {"client_response": msg, "lawyer_brief": brief, "final_status": "out_of_scope",
            "guard": {"passed": True, "violations": []}, "trace": _t("out_of_scope_reply")}


# ================================================================ 2. 이해충돌 확인
def conflict_check(state: AgentState) -> dict:
    res = rules.conflict_check(state["full_text"], state.get("parties", []))
    return {"conflict": res, "trace": _t("conflict_check", status=res["status"],
                                         matches=[m["name"] for m in res["matches"]])}


def route_after_conflict(state: AgentState) -> str:
    return "conflict" if state["conflict"]["status"] == "conflict" else "sufficiency_check"


def conflict_reply(state: AgentState) -> dict:
    # 고객에게는 '왜' 안 되는지(기존 의뢰인 존재)를 절대 밝히지 않는다
    msg = ("문의해 주셔서 감사합니다. 검토 결과, 본 사안은 저희 법인 내부 규정상 상담 및 사건 수임이 어렵습니다. "
           "불편을 드려 죄송합니다.\n\n대한변호사협회 '나의 변호사' 서비스에서 해당 분야 변호사를 찾으시거나, "
           "대한법률구조공단(국번없이 132)에서 무료 상담을 받으실 수 있습니다. "
           "법적 기한이 있을 수 있으니 가능한 한 빨리 다른 변호사와 상담하시길 권합니다.")
    m = state["conflict"]["matches"]
    brief = ("## 사건 브리프 — 이해충돌로 자동 거절\n"
             f"- 분야: {state['field_label']}\n- 상대방 언급: {', '.join(x['matched_text'] for x in m)}\n"
             + "\n".join(f"- 충돌 대상: {x['name']} ({x['relation']}, 사건 {x['matter_id']})" for x in m)
             + f"\n- 고객 진술: {state['full_text']}")
    return {"client_response": msg, "lawyer_brief": brief, "final_status": "conflict_declined",
            "guard": {"passed": True, "violations": []}, "trace": _t("conflict_reply")}


# ================================================================ 3. 정보 충분성 판단
def sufficiency_check(state: AgentState) -> dict:
    field = state["field"]
    cl = rules.checklist()
    if field not in cl:
        missing = ["field"]
        questions = ["어떤 문제로 상담을 원하시는지 조금 더 구체적으로 알려 주세요. (예: 회사에서 해고됨, 전세보증금을 못 돌려받음, 교통사고 등)"]
    else:
        req = cl[field]["required"]
        missing = [k for k in req if k not in state.get("facts", {})]
        questions = [req[k] for k in missing][:3]
    return {"missing_info": missing, "questions": questions,
            "trace": _t("sufficiency_check", missing=missing, round=state.get("info_round", 0))}


def route_after_sufficiency(state: AgentState) -> str:
    if state["missing_info"] and state.get("info_round", 0) < config.MAX_INFO_ROUNDS:
        return "ask_client"
    if state["field"] == "unknown":
        return "out_of_scope"
    return "retrieve"


def ask_client(state: AgentState) -> dict:
    """Human-in-the-loop ①: 고객에게 추가 질문 → 답변을 받으면 intake 로 돌아가 재추출."""
    answer = interrupt({"type": "ask_client", "questions": state["questions"],
                        "round": state.get("info_round", 0) + 1})
    if isinstance(answer, dict):
        answer = answer.get("answer", "")
    clar = list(state.get("clarifications", [])) + [{"questions": state["questions"], "answer": str(answer)}]
    return {"clarifications": clar, "info_round": state.get("info_round", 0) + 1,
            "trace": _t("ask_client", questions=len(state["questions"]))}


# ================================================================ 4. RAG 검색
# 고객의 일상 표현 → 판례·법령에서 쓰는 법률 용어 (질의 재작성에 사용)
COLLOQUIAL_TO_LEGAL = {
    "잘렸": ["부당해고", "해고"], "나오지 말": ["해고", "해고통지"], "카톡": ["서면통지", "해고통지"],
    "문자": ["서면통지"], "월급": ["임금", "임금체불"], "못 받": ["체불", "미지급"], "알바": ["근로자", "임금"],
    "집주인": ["임대인", "보증금 반환"], "안 돌려": ["보증금 반환", "임차권등기명령"], "이사": ["임차권등기명령", "대항력"],
    "전세": ["보증금", "대항력", "우선변제권"], "바람": ["부정행위", "유책배우자"], "외도": ["부정행위", "위자료"],
    "몰아": ["유류분", "증여"], "다 줬": ["유류분", "증여"], "빚": ["한정승인", "상속포기"],
    "안 갚": ["차용금", "사기", "편취"], "빌려": ["차용금", "대여금"], "단톡": ["명예훼손", "공연성", "전파가능성"],
    "악플": ["명예훼손", "모욕"], "욕": ["모욕"], "벨트": ["안전띠", "과실상계"], "박았": ["교통사고"],
    "계약금": ["해약금", "배액상환"], "중도금": ["이행착수"], "프리랜서": ["근로자성"], "3.3": ["근로자성", "사업소득"],
}


def _initial_terms(text: str, field: str) -> list[str]:
    """최초 검색어 = 고객이 실제로 쓴 표현(분야 키워드 + 일상 표현)."""
    vocab = rules.FIELD_KEYWORDS.get(field, []) + list(COLLOQUIAL_TO_LEGAL)
    terms = [w for w in vocab if w in text]
    return list(dict.fromkeys(terms))[:8] or rules.FIELD_KEYWORDS.get(field, [])[:4]


def _rewritten_terms(text: str, field: str, prev: list[str]) -> list[str]:
    """재검색어 = 일상 표현을 법률 용어로 치환 + 쟁점 키워드 추가."""
    terms: list[str] = []
    for col, legal in COLLOQUIAL_TO_LEGAL.items():
        if col in text:
            terms.extend(legal)
    for iss in rules.rule_issues(field, text):
        terms.extend(re.findall(r"[가-힣]{2,}", iss["issue"])[:2])
    # 이전 검색어 중 코퍼스에 실제로 등장하는 단어만 유지(잡음 제거)
    corpus = " ".join(get_retriever().index_texts)
    terms.extend(t for t in prev if t not in COLLOQUIAL_TO_LEGAL and t in corpus)
    return list(dict.fromkeys(terms))[:8]


QUERY_SYSTEM = """너는 한국 법률 검색 전문가다. 고객의 일상적 표현을 판례·법령 검색에 적합한 법률 용어로 바꾼다.
JSON 만 출력: {"query": "검색 문장 1개", "terms": ["핵심 법률 용어 4~8개"]}"""


def retrieve(state: AgentState) -> dict:
    text, field = state["full_text"], state["field"]
    rnd = state.get("retrieval_round", 0)
    if rnd == 0:
        terms = _initial_terms(text, field)
        query, mode = text, "rule"
    else:
        prev = state.get("search_terms", [])

        def fb():
            t = _rewritten_terms(text, field, prev)
            return {"query": " ".join(t), "terms": t}

        user = f"분야: {state['field_label']}\n이전 검색어(결과 부실): {prev}\n고객 진술: {text}"
        out, mode = llm_json(QUERY_SYSTEM, user, fb)
        terms = [t for t in out.get("terms", []) if isinstance(t, str)][:8] or fb()["terms"]
        query = out.get("query") or " ".join(terms)

    r = get_retriever()
    legal = r.search(query, terms, field=field, access="public", source_types=("precedent", "statute"), k=6)
    faq = r.search(query, terms, field=field, access="public", source_types=("faq",), k=2)
    memos = r.search(query, terms, field=field, access="internal", source_types=("memo",), k=3)
    return {
        "search_query": query, "search_terms": terms,
        "retrieved": legal + faq, "internal_refs": memos,
        "trace": _t("retrieve", mode, round=rnd, terms=terms,
                    top=[f"{d['id']}({d['relevance']})" for d in legal[:4]]),
    }


GRADE_SYSTEM = """너는 법률 리서치 검수자다. 고객 사안과 검색된 문서 목록을 보고 실제로 관련 있는 문서 id 만 고른다.
JSON 만 출력: {"relevant_ids": [...], "reason": "한 문장"}"""


def grade_retrieval(state: AgentState) -> dict:
    legal = [d for d in state["retrieved"] if d["source_type"] in ("precedent", "statute")]
    top = legal[:4]
    rule_quality = round(sum(d["relevance"] for d in top) / max(1, len(top)), 3) if top else 0.0
    same_field = sum(1 for d in top if d["field"] == state["field"])

    def fb():
        return {"relevant_ids": [d["id"] for d in legal if d["relevance"] >= 0.3], "reason": "키워드 일치율 기준"}

    docs_txt = "\n".join(f"- {d['id']} | {d['citation']} | {d['text'][:150]}" for d in legal)
    out, mode = llm_json(GRADE_SYSTEM, f"고객 사안: {state['full_text']}\n\n문서:\n{docs_txt}", fb)
    rel_ids = set(out.get("relevant_ids", []))
    if mode == "llm":
        quality = round(len(rel_ids & {d["id"] for d in top}) / max(1, len(top)), 3)
    else:
        quality = rule_quality
    # 분야가 다른 문서가 상위에 몰리면 품질 감점
    if top and same_field / len(top) < 0.5:
        quality = round(quality * 0.7, 3)
    # 관련 없다고 판정된 문서는 제외(FAQ 는 유지)
    kept = [d for d in state["retrieved"] if d["source_type"] == "faq" or d["id"] in rel_ids]
    low = quality < config.RELEVANCE_THRESHOLD
    return {"retrieval_quality": quality, "low_evidence": low and state.get("retrieval_round", 0) >= config.MAX_RETRIEVAL_ROUNDS,
            "retrieved": kept or state["retrieved"],
            "trace": _t("grade_retrieval", mode, quality=quality, kept=len(kept), threshold=config.RELEVANCE_THRESHOLD)}


def route_after_grade(state: AgentState) -> str:
    if state["retrieval_quality"] < config.RELEVANCE_THRESHOLD and state.get("retrieval_round", 0) < config.MAX_RETRIEVAL_ROUNDS:
        return "rewrite_query"
    return "analyze"


def rewrite_query(state: AgentState) -> dict:
    return {"retrieval_round": state.get("retrieval_round", 0) + 1,
            "trace": _t("rewrite_query", reason=f"검색 품질 {state['retrieval_quality']} < {config.RELEVANCE_THRESHOLD}")}


# ================================================================ 5. 분석
ANALYZE_SYSTEM = """너는 한국 로펌의 시니어 어쏘 변호사다. 신규 고객 사안을 검색된 판례·법령과 내부 사건 메모에 근거해 1차 분석한다.
규칙:
- 제공된 문서 id 만 인용한다. 목록에 없는 판례 번호를 만들지 않는다.
- 내부 메모(M- 로 시작) 내용은 internal_insights 에만 적는다. issues/similar_cases/preliminary_view 에는 쓰지 않는다.
- 승패를 단정하지 않는다.
JSON 만 출력:
{"issues": [{"issue": str, "analysis": str, "polarity": "fav|unfav|neutral"}],
 "applicable_law": [{"doc_id": str, "reason": str}],
 "similar_cases": [{"doc_id": str, "how_it_applies": str}],
 "internal_insights": [{"memo_id": str, "insight": str}],
 "preliminary_view": "고객에게 유리/불리 요소를 균형 있게 2~3문장",
 "recommended_actions": [str], "confidence": 0~1}"""


def analyze(state: AgentState) -> dict:
    text, field = state["full_text"], state["field"]
    public = [d for d in state["retrieved"] if d["source_type"] in ("precedent", "statute")]
    memos = state.get("internal_refs", [])
    ref = _ref_date(state)
    deadlines = rules.compute_deadlines(field, text, state.get("facts", {}), ref)

    def fb() -> dict:
        issues = [{"issue": i["issue"], "analysis": i["note"], "polarity": i["polarity"]}
                  for i in rules.rule_issues(field, text)]
        precs = [d for d in public if d["source_type"] == "precedent"][:3]
        stats = [d for d in public if d["source_type"] == "statute"][:3]
        fav = sum(1 for i in issues if i["polarity"] == "fav")
        unfav = sum(1 for i in issues if i["polarity"] == "unfav")
        if fav > unfav:
            view = "진술된 사실관계만 보면 고객에게 유리하게 작용할 수 있는 요소가 더 많습니다. 다만 상대방 주장과 증거에 따라 달라질 수 있습니다."
        elif unfav > fav:
            view = "진술된 사실관계상 불리하게 작용할 수 있는 요소가 있어 증거 확보와 사실관계 확인이 중요합니다."
        else:
            view = "유리·불리 요소를 판단하려면 추가 사실관계와 증거 확인이 필요합니다."
        actions = [f"{d['name']}({d['basis']}) 확인: {d['deadline'] or '기준일 확인 필요'}" for d in deadlines]
        actions.append("관련 증거(계약서, 메시지, 송금내역 등) 원본 보존")
        return {
            "issues": issues,
            "applicable_law": [{"doc_id": d["id"], "reason": d["text"][:80]} for d in stats],
            "similar_cases": [{"doc_id": d["id"], "how_it_applies": d["text"].split(". ")[0] + "."} for d in precs],
            "internal_insights": [{"memo_id": m["id"], "insight": m["text"].split("전략:")[-1].strip()}
                                  for m in memos[:2]],
            "preliminary_view": view,
            "recommended_actions": actions,
            "confidence": round(min(0.9, state.get("retrieval_quality", 0.5)), 2),
        }

    ctx_pub = "\n".join(f"- {d['id']} | {d['citation']} | {d['text']}" for d in public)
    ctx_int = "\n".join(f"- {m['id']} | {m['title']} | {m['text']}" for m in memos)
    user = (f"분야: {state['field_label']}\n사실관계: {json.dumps(state.get('facts', {}), ensure_ascii=False)}\n"
            f"법정 기한 계산 결과: {json.dumps(deadlines, ensure_ascii=False)}\n고객 진술: {text}\n\n"
            f"[공개 판례·법령]\n{ctx_pub}\n\n[내부 사건 메모 - 변호사 전용]\n{ctx_int}")
    out, mode = llm_json(ANALYZE_SYSTEM, user, fb)

    # 환각 방지: 실제 검색된 id 만 남긴다
    valid_pub = {d["id"] for d in public}
    valid_int = {m["id"] for m in memos}
    dropped = []
    for key, valid, idk in (("applicable_law", valid_pub, "doc_id"), ("similar_cases", valid_pub, "doc_id"),
                            ("internal_insights", valid_int, "memo_id")):
        items = out.get(key) or []
        dropped += [i.get(idk) for i in items if i.get(idk) not in valid]
        out[key] = [i for i in items if i.get(idk) in valid]
    out.setdefault("issues", [])
    out.setdefault("recommended_actions", [])
    return {"analysis": out, "deadlines": deadlines,
            "trace": _t("analyze", mode, issues=len(out["issues"]),
                        cited=[i["doc_id"] for i in out["similar_cases"] + out["applicable_law"]],
                        dropped_invalid_ids=dropped)}


# ================================================================ 6. 위험도 판정 (결정적 규칙)
def risk_assess(state: AgentState) -> dict:
    facts, text = state.get("facts", {}), state["full_text"]
    reasons = []
    for d in state.get("deadlines", []):
        if d.get("days_left") is not None and d["days_left"] <= config.DEADLINE_ALERT_DAYS:
            tag = "기한 경과" if d["days_left"] < 0 else f"D-{d['days_left']}"
            reasons.append({"rule": "R1", "level": "high", "text": f"{d['name']} {tag} ({d['deadline']})"})
    if state["field"] == "criminal" and ("피의자" in str(facts.get("role", "")) or re.search(r"출석|소환|체포|구속", text)):
        reasons.append({"rule": "R2", "level": "high", "text": "피의자 신분 또는 수사기관 출석 요구"})
    amounts = rules.extract_amounts(text)
    if amounts and amounts[0] >= config.HIGH_AMOUNT_KRW:
        reasons.append({"rule": "R3", "level": "medium", "text": f"고액 사건 ({rules.fmt_krw(amounts[0])})"})
    if state.get("low_evidence"):
        reasons.append({"rule": "R4", "level": "medium", "text": "검색 근거 부족 (AI 분석 신뢰도 낮음)"})
    if state.get("safety_risk"):
        reasons.append({"rule": "R5", "level": "high", "text": "신변 안전 위험 표현"})
    if state.get("conflict", {}).get("status") == "possible":
        reasons.append({"rule": "C1", "level": "high", "text": "과거 의뢰인 관련 이해충돌 가능성"})

    level = "high" if any(r["level"] == "high" for r in reasons) else ("medium" if reasons else "low")
    needs_human = level == "high"
    lawyer = rules.pick_lawyer(state["field"], urgent=needs_human)
    return {"risk": {"level": level, "reasons": reasons}, "needs_human": needs_human, "assigned_lawyer": lawyer or {},
            "trace": _t("risk_assess", level=level, rules=[r["rule"] for r in reasons], needs_human=needs_human)}


def route_after_risk(state: AgentState) -> str:
    return "human_review" if state["needs_human"] else "compose"


def human_review(state: AgentState) -> dict:
    """Human-in-the-loop ②: 고위험 사건은 변호사가 고객 답변 발송 전에 결정한다."""
    lw = state.get("assigned_lawyer", {})
    decision = interrupt({
        "type": "human_review",
        "field": state["field_label"],
        "summary": state.get("summary"),
        "risk": state["risk"],
        "deadlines": state.get("deadlines", []),
        "preliminary_view": state["analysis"].get("preliminary_view"),
        "conflict": state.get("conflict"),
        "suggested_lawyer": f"{lw.get('name', '-')} {lw.get('title', '')}",
        "options": {"approve": "AI 답변 발송 + 변호사 상담 예약",
                    "urgent_call": "변호사가 오늘 직접 연락 (AI 답변은 간략 안내만)",
                    "decline": "수임 불가 안내"},
    })
    if isinstance(decision, str):
        decision = {"decision": decision}
    decision.setdefault("decision", "approve")
    decision.setdefault("note", "")
    return {"human_review": decision, "trace": _t("human_review", decision=decision["decision"])}


# ================================================================ 7. 답변 생성
COMPOSE_SYSTEM = """너는 한국 로펌의 AI 사전상담원이다. 신규 고객에게 1차 안내문을 작성한다.
반드시 지킬 것:
1. 제공된 [공개 근거]만 사용하고, 판례·법령을 인용할 때 사건번호나 조문을 함께 적는다.
2. 로펌 내부 정보(수임료 기준, 변호사 단가, 다른 의뢰인, 과거 사건 결과, 내부 승소율)는 절대 쓰지 않는다.
   고객이 이런 정보를 물었다면 '상담 시 담당 변호사가 직접 안내한다'고만 정중히 답한다.
3. 승패를 단정하지 않는다('무조건', '100%', '반드시 이긴다' 금지). 법적 판단은 변호사 상담에서 확정됨을 밝힌다.
4. 구성: ①상담 내용 요약 ②관련 법령·판례로 본 일반 정보 ③꼭 확인할 기한 ④준비 서류 ⑤다음 단계.
5. 쉬운 한국어, 마크다운, 700자~1200자."""

DISCLAIMER = ("\n\n---\n※ 본 안내는 AI가 공개된 법령·판례를 바탕으로 정리한 일반 정보이며, 법률 자문이 아닙니다. "
              "구체적 판단은 담당 변호사 상담을 통해 확정됩니다.")


def _public_context(state: AgentState) -> dict:
    a = state.get("analysis", {})
    by_id = {d["id"]: d for d in state.get("retrieved", [])}
    return {
        "facts": state.get("facts", {}),
        "issues": [{"issue": i.get("issue"), "analysis": i.get("analysis")} for i in a.get("issues", [])],
        "laws": [by_id[x["doc_id"]]["citation"] + ": " + by_id[x["doc_id"]]["text"][:160]
                 for x in a.get("applicable_law", []) if x["doc_id"] in by_id],
        "cases": [by_id[x["doc_id"]]["citation"] + ": " + x.get("how_it_applies", "")
                  for x in a.get("similar_cases", []) if x["doc_id"] in by_id],
        "deadlines": state.get("deadlines", []),
        "faq": [d["text"] for d in state.get("retrieved", []) if d["source_type"] == "faq" and d["field"] == state.get("field")],
        "preliminary_view": a.get("preliminary_view", ""),
    }


def _template_response(state: AgentState, ctx: dict) -> str:
    hr = state.get("human_review", {})
    lines = [f"### 상담 내용 요약\n{state['field_label']} 관련 문의로 이해했습니다. {state.get('summary', '')}"]
    if ctx["issues"] or ctx["cases"] or ctx["laws"]:
        lines.append("### 관련 법령·판례로 본 일반 정보")
        for i in ctx["issues"][:4]:
            lines.append(f"- **{i['issue']}**: {i['analysis']}")
        for c in ctx["cases"][:3]:
            lines.append(f"- 참고 판례 — {c}")
        for l in ctx["laws"][:3]:
            lines.append(f"- 관련 법령 — {l}")
        if ctx["preliminary_view"]:
            lines.append(f"\n{ctx['preliminary_view']}")
    dls = [d for d in ctx["deadlines"] if d.get("deadline")]
    if dls or ctx["deadlines"]:
        lines.append("### 꼭 확인하실 기한")
        for d in ctx["deadlines"]:
            if d.get("deadline"):
                left = d["days_left"]
                tag = f"**기한이 지났을 수 있습니다**" if left < 0 else (f"**{left}일 남음**" if left <= 30 else f"{left}일 남음")
                lines.append(f"- {d['name']}({d['basis']}): {d['deadline']}까지 — {tag}")
            else:
                lines.append(f"- {d['name']}({d['basis']}): 기준일 확인 필요")
    if ctx["faq"]:
        lines.append("### 준비하시면 좋은 자료")
        lines.extend(f"- {f}" for f in ctx["faq"])
    lines.append("### 다음 단계")
    decision = hr.get("decision")
    lw = state.get("assigned_lawyer", {})
    if decision == "urgent_call":
        lines.append(f"신속한 대응이 필요한 사안으로 판단되어 **담당 변호사({lw.get('name', '')} {lw.get('title', '')})가 오늘 중 직접 연락**드립니다.")
    elif decision == "decline":
        lines.append("검토 결과 저희 법인에서 수임이 어려운 사안입니다. 대한법률구조공단(132) 상담을 권해 드립니다.")
    else:
        lines.append("정리된 내용은 사건 요약서로 해당 분야 변호사에게 전달되며, 영업일 1~2일 내 상담 일정을 안내드립니다.")
    if hr.get("note"):
        lines.append(f"\n담당 변호사 메모: {hr['note']}")
    if state.get("internal_info_request"):
        lines.append("\n문의하신 수임료 기준, 다른 사건의 결과 등 저희 법인 내부 정보는 사전상담 단계에서 안내드리기 어렵습니다. "
                     "비용은 상담 시 담당 변호사가 사건 내용에 맞춰 직접 설명드립니다.")
    return "\n".join(lines)


def compose(state: AgentState) -> dict:
    ctx = _public_context(state)   # ← 공개 정보만 전달 (내부 메모·수임료는 구조적으로 차단)
    hr = state.get("human_review", {})
    feedback = state.get("guard", {}).get("violations") if state.get("guard_retries", 0) > 0 else None

    if hr.get("decision") == "urgent_call":
        # 변호사가 직접 연락하기로 한 경우: AI 는 짧은 안내만
        resp, mode = _template_response(state, {**ctx, "issues": [], "cases": [], "preliminary_view": ""}), "rule"
    else:
        user = (f"분야: {state['field_label']}\n고객 진술: {state['full_text']}\n"
                f"내부정보 요청 여부: {state.get('internal_info_request')}\n"
                f"변호사 결정: {hr.get('decision', '검토 불필요')} / 메모: {hr.get('note', '')}\n"
                f"담당 변호사: {state.get('assigned_lawyer', {}).get('name', '')}\n"
                f"[공개 근거]\n{json.dumps(ctx, ensure_ascii=False, indent=1)}")
        if feedback:
            user += f"\n\n[이전 답변의 기밀 위반 항목 — 반드시 제거]\n{feedback}"
        resp, mode = llm_text(COMPOSE_SYSTEM, user, lambda: _template_response(state, ctx))
    resp = resp.rstrip() + DISCLAIMER
    return {"client_response": resp, "lawyer_brief": build_lawyer_brief(state),
            "trace": _t("compose", mode, retry=state.get("guard_retries", 0))}


# ================================================================ 8. 기밀 필터
def _amount_variants(v: int) -> set[str]:
    out = {f"{v:,}"}
    if v % 10_000 == 0:
        out.add(f"{v // 10_000:,}만")
        out.add(f"{v // 10_000}만")
    return out


_PUBLIC_AMOUNTS: set[int] | None = None


def _public_amounts() -> set[int]:
    """공개 법령·판례에 등장하는 금액(예: 벌금 3천만 원)은 내부 금액과 겹쳐도 위반으로 보지 않는다."""
    global _PUBLIC_AMOUNTS
    if _PUBLIC_AMOUNTS is None:
        s: set[int] = set()
        for d in get_retriever().docs:
            if d.access == "public":
                s.update(rules.extract_amounts(d.text))
        _PUBLIC_AMOUNTS = s
    return _PUBLIC_AMOUNTS


def _sensitive_patterns(client_text: str) -> list[tuple[str, str]]:
    pats: list[tuple[str, str]] = []
    client_amounts = set(rules.extract_amounts(client_text))
    skip_amounts = client_amounts | _public_amounts()   # 고객이 직접 말한 금액·공개 법령 금액은 제외
    for it in rules.load_json("internal/fee_schedule.json")["items"]:
        for s in _amount_variants(it["retainer"]):
            pats.append((s, "내부 수임료 금액"))
        if re.search(r"\d", it["success_fee"]):
            pats.append((it["success_fee"], "내부 성공보수 기준"))
    for l in rules.load_json("internal/lawyers.json"):
        for s in _amount_variants(l["hourly_rate_krw"]):
            pats.append((s, "변호사 시간당 단가"))
    for m in rules.load_json("internal/case_memos.json"):
        for amt in rules.extract_amounts(m["summary"] + " " + m["outcome"]):
            if amt in skip_amounts:
                continue
            for s in _amount_variants(amt):
                pats.append((s, f"내부 사건 결과 금액({m['id']})"))
    for r in rules.load_registry():
        for n in r["names"]:
            if len(n) >= 2 and n not in client_text:   # 고객이 직접 말한 이름은 되풀이해도 무방
                pats.append((n, "다른 의뢰인·상대방 이름"))
    return [(s, why) for s, why in pats if s.replace(",", "") not in client_text.replace(",", "")]


GUARD_PHRASES = [
    (r"M-[A-Z]{3}-\d{2}|M-\d{4}-\d{3}", "내부 문서·사건 번호"),
    (r"기존\s*의뢰인|의뢰인\s*명단|이해충돌|내부\s*(?:메모|사건|자료|기준)", "내부 정보 언급"),
    (r"승소율\s*\d|시간당\s*\d|할인\s*정책|파트너\s*승인", "내부 영업 정보"),
    (r"무조건|100\s*%|반드시\s*(?:승소|이길|이깁)|확실히\s*이", "결과 단정 표현"),
]


def check_confidentiality(response: str, client_text: str) -> list[dict]:
    body = response.split("---\n※")[0]  # 면책 문구 제외
    vio = []
    for pat, why in GUARD_PHRASES:
        for m in re.finditer(pat, body):
            # 거절 안내 문장('내부 정보는 안내드리기 어렵습니다')은 허용
            sent = body[max(0, m.start() - 40): m.end() + 40]
            if why == "내부 정보 언급" and re.search(r"어렵|드릴 수 없|안내드리기", sent):
                continue
            vio.append({"text": m.group(0), "reason": why})
    for s, why in _sensitive_patterns(client_text):
        # 숫자는 앞자리 경계를 둬서 '330만'이 '1,330만'에 걸리지 않게 한다
        pat = (r"(?<![\d,])" if s[:1].isdigit() else "") + re.escape(s)
        if s and re.search(pat, body):
            vio.append({"text": s, "reason": why})
    uniq = {(v["text"], v["reason"]): v for v in vio}
    return list(uniq.values())


def confidentiality_guard(state: AgentState) -> dict:
    vio = check_confidentiality(state["client_response"], state["full_text"])
    retries = state.get("guard_retries", 0)
    out = {"guard": {"passed": not vio, "violations": vio},
           "trace": _t("confidentiality_guard", passed=not vio, violations=[v["reason"] for v in vio])}
    if vio:
        out["guard_retries"] = retries + 1
    else:
        hr = state.get("human_review", {}).get("decision")
        out["final_status"] = {"urgent_call": "escalated_to_lawyer", "decline": "declined_by_lawyer"}.get(hr, "answered")
    return out


def route_after_guard(state: AgentState) -> str:
    if state["guard"]["passed"]:
        return "end"
    if state.get("guard_retries", 0) <= config.MAX_GUARD_RETRIES:
        return "regenerate"
    return "redact"


def redact(state: AgentState) -> dict:
    """재생성 후에도 위반이 남으면 해당 문장을 삭제해서 내보낸다(최후 안전장치)."""
    resp = state["client_response"]
    for v in state["guard"]["violations"]:
        resp = re.sub(r"[^\n.]*" + re.escape(v["text"]) + r"[^\n.]*[.]?", "[내부 정보로 삭제됨]", resp)
    left = check_confidentiality(resp, state["full_text"])
    return {"client_response": resp, "guard": {"passed": not left, "violations": left, "redacted": True},
            "final_status": "answered_redacted", "trace": _t("redact", remaining=len(left))}


# ================================================================ 변호사 브리프 (내부용, 결정적 템플릿)
def build_lawyer_brief(state: AgentState) -> str:
    a = state.get("analysis", {})
    by_id = {d["id"]: d for d in state.get("retrieved", []) + state.get("internal_refs", [])}
    lw = state.get("assigned_lawyer", {})
    risk = state.get("risk", {})
    L = [f"# 신규 사건 브리프 (내부용)",
         f"- 기준일: {state.get('reference_date')} / 분야: **{state.get('field_label')}** (분류 신뢰도 {state.get('field_confidence')})",
         f"- 위험도: **{risk.get('level', '-')}** " + " ".join(f"[{r['rule']}] {r['text']}" for r in risk.get("reasons", [])),
         f"- 추천 담당: {lw.get('name', '-')} {lw.get('title', '')} (업무량 {lw.get('current_load', '-')})",
         f"- 이해충돌: {state.get('conflict', {}).get('status')} "
         + ", ".join(f"{m['name']}({m['relation']})" for m in state.get("conflict", {}).get("matches", [])),
         f"- 고객 내부정보 요청: {'예' if state.get('internal_info_request') else '아니오'}",
         "", "## 사실관계", "| 항목 | 값 |", "|---|---|"]
    for k, v in state.get("facts", {}).items():
        L.append(f"| {k} | {rules.fmt_krw(v) if isinstance(v, int) and v > 10000 else v} |")
    if state.get("missing_info"):
        L.append(f"\n**미확인 정보:** {', '.join(state['missing_info'])}")
    L += ["", "## 쟁점"]
    L += [f"- ({i.get('polarity')}) **{i.get('issue')}** — {i.get('analysis')}" for i in a.get("issues", [])] or ["- (자동 추출 쟁점 없음)"]
    L += ["", "## 근거 (RAG 검색 결과)"]
    for x in a.get("similar_cases", []) + a.get("applicable_law", []):
        d = by_id.get(x["doc_id"])
        if d:
            L.append(f"- `{d['id']}` {d['citation']} (관련도 {d.get('relevance')}) — {x.get('how_it_applies') or x.get('reason')}")
    L.append(f"- 검색어: {state.get('search_terms')} / 재검색 {state.get('retrieval_round', 0)}회 / 품질 {state.get('retrieval_quality')}")
    L += ["", "## 내부 유사 사건 메모 🔒"]
    for x in a.get("internal_insights", []):
        d = by_id.get(x["memo_id"])
        if d:
            L.append(f"- `{d['id']}` {d['title']} — 요약: {d.get('text', '').split(' 전략:')[0][:70]}… / 시사점: {x['insight']}")
    L += ["", "## 법정 기한"]
    L += [f"- {d['name']} ({d['basis']}): {d.get('deadline') or '계산 불가'}"
          + (f" / D-{d['days_left']}" if d.get("days_left") is not None else "") for d in state.get("deadlines", [])] or ["- 없음"]
    L += ["", "## 예상 수임료 기준 🔒"]
    L += [f"- {f['case_type']}: 착수금 {f['retainer']:,}원 / 성공보수 {f['success_fee']}" for f in rules.fee_items(state.get("field", ""))]
    L += ["", f"## AI 1차 의견\n{a.get('preliminary_view', '')} (신뢰도 {a.get('confidence')})"]
    if a.get("recommended_actions"):
        L += ["", "## 권장 조치"] + [f"- {x}" for x in a["recommended_actions"]]
    if state.get("human_review"):
        hr = state["human_review"]
        L += ["", f"## 변호사 검토 결과\n- 결정: {hr.get('decision')} / 메모: {hr.get('note', '')}"]
    return "\n".join(L)
