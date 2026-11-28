from app.agent.schemas import EvidenceJudgment
from app.agent.language import ask_localized, local
from app.agent.nodes.analysis import trace, case_context, safe_questions

TOPICS = ['symptom_or_cause', 'action_or_workaround', 'applicability_or_version']
TOPICS_BY_ACTION = {
    'guide': TOPICS,
    'duplicate_candidate': ['symptom_or_cause', 'duplicate_match', 'applicability_or_version'],
    'escalate': ['symptom_or_cause', 'triage_basis'],
}


def required_topics(s):
    return TOPICS_BY_ACTION[s.get('evidence_assessment', {}).get('disposition', 'guide')]


def retrieve_guidance(s, svc):
    # Round-robin across queries so one query cannot crowd out all the others.
    found = {}
    queries = list(dict.fromkeys(q.strip() for q in s['search_queries'] if q.strip()))
    rankings = [list(svc.search(q, mode=s['search_mode'])) for q in queries]
    for i in range(max((len(r) for r in rankings), default=0)):
        for ranking in rankings:
            if i >= len(ranking):
                continue
            d = ranking[i]
            if s.get('source_issue') is not None and d['document_id'] == f"issue-{s['source_issue']}":
                continue
            found.setdefault(d['chunk_id'], d)
    relevant = set(s.get('evidence_assessment', {}).get('relevant_ids', []))
    # Preserve already accepted evidence before filling remaining budget.
    retained = {d['chunk_id']: d for d in s['retrieved_docs'] if d['chunk_id'] in relevant}
    retained.update(found)
    return {'retrieved_docs': list(retained.values())[:36], 'used_search_queries': [*s['used_search_queries'], *queries],
            **trace('retrieve_guidance', f'{len(found)} new candidates')}


def topic_coverage(items, topics, lookup):
    coverage = {topic: [] for topic in topics}
    for item in items:
        if item.topic in coverage:
            ids = [x for x in item.chunk_ids if x in lookup and
                   (item.topic != 'duplicate_match' or lookup[x]['source_type'] == 'past_issue')]
            coverage[item.topic] = list(dict.fromkeys([*coverage[item.topic], *ids]))
    return coverage


def evaluate_evidence(s, svc):
    docs = s['retrieved_docs']
    lookup = {d['chunk_id']: d for d in docs}
    disposition, reason = 'guide', local(s, 'No retrieved evidence', '검색된 근거가 없습니다.')
    judged = None
    if docs:
        judged = ask_localized(s, svc, EvidenceJudgment,
            'Compare guide, duplicate_candidate and escalate before selecting a disposition. '
            'Prefer a safe evidence-backed explanation or actionable conditional workaround over unnecessary escalation. '
            'A guide may explain expected behavior or suggest reversible diagnostics, without asserting a confirmed root cause or guaranteed fix. '
            'Check whether behavior is documented/intended before calling it a bug. Distinguish runtime behavior, static typing, and feature requests. '
            'Duplicate_candidate requires a prior issue with matching concrete observed trigger or reproduction conditions. A shared API, error message, or symptom alone is insufficient. '
            'Set duplicate_compatible=true only with positive evidence of matching conditions; do not treat missing or contradictory conditions as compatible. A confirmed root cause is not required for a tentative candidate. '
            'When essential facts must come from the user before any safe guide or credible duplicate can be offered, provide material_questions (at most 3, non-secret, not already answered). '
            'Do not ask for nonessential facts if useful conditional guidance is possible. '
            'For every disposition, evaluate whether a guide is viable and provide alternative_guide_topics with evidence for each guide topic if supported, otherwise leave missing topics empty. '
            'Escalate only if developer investigation is justified and no safe applicable guide or credible duplicate is available. '
            'For selected disposition return exact required topics and supporting IDs; empty IDs for missing evidence. '
            'For duplicate_match cite a past_issue, not docs. triage_basis must support why investigation is necessary. '
            'A closed issue is NOT proof of a fix. Distinguish official docs, release notes, maintainer statements and unverified comments. '
            'Unknown version must not be invented; separate confirmed remedies from conditional suggestions. '
            'If disposition is uncertain, select guide with missing topics so the graph can retrieve again.',
            {'case': case_context(s), 'topics_by_disposition': TOPICS_BY_ACTION, 'documents': docs})
        disposition, reason = judged.disposition, judged.reason
    topics = TOPICS_BY_ACTION[disposition]
    coverage = topic_coverage(judged.topics if judged else [], topics, lookup)
    proposed = disposition
    questions = safe_questions(judged.material_questions, s) if judged else []
    duplicate_ok = bool(judged and judged.duplicate_compatible and
                        disposition == 'duplicate_candidate' and all(coverage.values()))
    if judged and disposition == 'duplicate_candidate' and not judged.duplicate_compatible:
        coverage['duplicate_match'] = []
        reason += local(s, '; matching trigger/reproduction not established', '; 동일한 발생 조건과 재현 조건이 확인되지 않았습니다.')
    alternative = topic_coverage(judged.alternative_guide_topics if judged else [], TOPICS, lookup)
    # Keep credible duplicate candidates; otherwise prefer a complete supported guide.
    if disposition != 'guide' and not duplicate_ok and all(alternative.values()) and not questions:
        disposition, topics, coverage = 'guide', TOPICS, alternative
        reason += local(s, '; complete alternative guide preferred', '; 근거가 충분한 대안 안내를 우선합니다.')
    missing = [topic for topic, ids in coverage.items() if not ids]
    relevant = list(dict.fromkeys(x for ids in coverage.values() for x in ids))
    assessment = {'disposition': disposition, 'proposed_disposition': proposed, 'reason': reason,
                  'coverage': coverage, 'missing': missing, 'relevant_ids': relevant,
                  'duplicate_compatible': duplicate_ok, 'clarification_needed': bool(questions)}
    update = {'evidence_sufficient': not missing and not questions, 'evidence_assessment': assessment,
              **trace('evaluate_evidence', f'{disposition}: {len(topics)-len(missing)}/{len(topics)} supported; material_questions={len(questions)}; proposed={proposed}')}
    if questions:
        update['classification'] = {**s.get('classification', {}), 'questions': questions}
    return update
