import re
from app.agent.schemas import Classification, QueryPlan
from app.privacy import redact
from app.agent.language import ask_localized, local


def trace(name, message):
    return {'trace': [{'node': name, 'message': message}]}


def case_context(s):
    return {k:s.get(k) for k in ('input_text','classification','clarification_answers','resolution_feedback','failed_attempts')}


def safe_questions(questions, state=None):
    state = state or {}
    # Avoid requesting raw credentials, cookie values, or authorization headers.
    sensitive = re.compile(r"\bcookies?\b|\btokens?\b|\bpasswords?\b|\bcredentials?\b|\bsecrets?\b|\bapi[ _-]?keys?\b|\bauthorization[ _-]?headers?\b|쿠키|토큰|비밀번호|패스워드|인증 정보|인증정보|API[ _-]?키|비밀[ _-]?키|자격[ _-]?증명|인증[ _-]?헤더", re.I)
    safe = []
    for question in questions:
        question = question.strip()
        if not question:
            continue
        if sensitive.search(question):
            question = local(state, 'If relevant, describe authentication/session settings and cookie names or attributes only. Do not provide cookie values, tokens, passwords, API keys, authorization headers, or other secrets.', '관련이 있다면 인증 및 세션 설정, 쿠키 이름이나 속성만 알려 주세요. 쿠키 값, 토큰, 비밀번호, API 키, 인증 헤더 등 비밀정보는 제공하지 마세요.')
        if question not in safe:
            safe.append(question)
    return safe[:3]


def classify_case(s, svc):
    c = ask_localized(s, svc, Classification,
        'Classify only Streamlit technical inquiries. Distinguish current behavior/documentation mismatch or usage clarification (usage or bug) from a request for a new capability (feature_request). A request to clarify existing behavior is not a new feature. Extract version, environment, reproduction and error from supplied facts; use empty strings if unknown. '
        'Set search_ready=true when observed facts provide a specific symptom, named API, error or concrete usage task that can form a meaningful search. '
        'Missing debug logs, exact dependency versions, environment details or minimal reproduction code are not by themselves reasons to block retrieval. '
        'Set search_ready=false only if the inquiry lacks meaningful search anchors. Generate 1-4 concrete queries when ready; otherwise return an empty query list. '
        'Ask at most 3 material questions; questions can coexist with search_ready=true and are deferred until evidence is insufficient. '
        'Never ask for cookie values, tokens, passwords, API keys or authorization headers; ask for non-secret names/settings only. '
        'Never guess facts or include assumed versions in queries. Prefer English search terms with observed API/error/version names.', case_context(s)).model_dump()
    queries = list(dict.fromkeys(q.strip() for q in c['queries'] if q.strip()))
    c['search_ready'] = bool(c['search_ready'] and queries)
    c['queries'] = queries if c['search_ready'] else []
    c['questions'] = safe_questions(c['questions'], s)
    return {'classification': c, 'search_queries': c['queries'],
            **trace('classify_case', f"{c['category']}; search_ready={c['search_ready']}; pending_questions={len(c['questions'])}")}



def request_more_info(s):
    from langgraph.types import interrupt
    answer = interrupt({'kind': 'clarification', 'questions': s['classification']['questions']})
    text = redact(str(answer.get('answer', '') if isinstance(answer, dict) else answer).strip())
    update = {'clarification_answers': [*s['clarification_answers'], text] if text else s['clarification_answers'],
              'clarification_count': s['clarification_count']+1,
              'hold_reason': '' if text else local(s, 'No clarification supplied', '추가 정보가 입력되지 않았습니다.'), **trace('request_more_info', 'received' if text else 'empty')}
    # A real answer changes the case context. Do not reuse prior evidence judgments.
    # Keep clarification/diagnostic limits; reset the search budget for this round.
    if text:
        update.update(search_queries=[], used_search_queries=[], retrieved_docs=[],
                      evidence_assessment={}, evidence_sufficient=False, retry_count=0,
                      draft_report=None, validation_result={}, rewrite_count=0,
                      review_status='NOT_STARTED', review_feedback='', revision_count=0)
    return update



def refine_search(s, svc):
    q = ask_localized(s, svc, QueryPlan, 'Generate new concrete queries for missing evidence topics and decision gaps. Seek documented expected behavior, exact triggers, safe workarounds and version applicability. Preserve observed error names and version. Do not repeat prior queries. Use natural search phrases or exact API/error names, not web site: operators or punctuation-only queries.',
                {'case': case_context(s), 'missing': s['evidence_assessment']['missing'], 'decision_reason': s['evidence_assessment'].get('reason',''), 'previous': s['used_search_queries']}).queries
    used = {v.casefold().strip() for v in s['used_search_queries']}
    queries = [v for v in dict.fromkeys(x.strip() for x in q) if v and v.casefold() not in used]
    return {'search_queries': queries, 'retry_count': s['retry_count']+1, **trace('refine_search', str(queries))}


def diagnose_again(s, svc):
    q = ask_localized(s, svc, QueryPlan, 'Previous guidance did not resolve the issue. Generate alternative searches using actual user feedback, never repeat failed instructions.',
                {'case': case_context(s), 'previous_report': s['draft_report']}).queries
    used = {v.casefold().strip() for v in s['used_search_queries']}
    queries = [x for x in dict.fromkeys(x.strip() for x in q) if x and x.casefold() not in used]
    failed = [*s.get('failed_attempts', []), {'report':s['draft_report'],'feedback':s['resolution_feedback']}]
    return {'search_queries': queries, 'retrieved_docs': [], 'failed_attempts': failed,
            'retry_count': 0, 'rewrite_count': 0, 'revision_count': 0, 'review_feedback': '', 'review_status': 'NOT_STARTED',
            'evidence_assessment': {}, 'evidence_sufficient': False, 'validation_result': {},
            'diagnostic_count': s['diagnostic_count']+1, 'execution_status': 'RUNNING', 'final_report': None,
            **trace('diagnose_again', 'alternative diagnosis' if queries else 'no novel query')}
