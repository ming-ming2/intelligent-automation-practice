from app.agent.graph import Services
from app.agent.nodes.evidence import evaluate_evidence, TOPICS_BY_ACTION
from app.agent.routing import after_evidence


def fixture(disposition, *, compatible=False, guide=False, questions=(), unknown=False, retries=0, clarifications=0):
    s = {'input_text':'synthetic test', 'retrieved_docs':[{'chunk_id':'i','source_type':'past_issue'}, {'chunk_id':'d','source_type':'official_doc'}],
         'classification':{'questions':[]}, 'retry_count':retries,'clarification_count':clarifications}
    def ask(schema, _, payload):
        topics=[{'topic':t,'chunk_ids':['i' if t=='duplicate_match' else 'd']} for t in TOPICS_BY_ACTION[disposition]]
        alt=[{'topic':t,'chunk_ids':['missing' if unknown else 'd']} for t in TOPICS_BY_ACTION['guide']] if guide else []
        return schema(disposition=disposition,reason='fixture',topics=topics,duplicate_compatible=compatible,
                      alternative_guide_topics=alt,material_questions=list(questions))
    return {**s,**evaluate_evidence(s,Services(ask,None))}


def test_same_error_without_matching_conditions_is_not_duplicate():
    s=fixture('duplicate_candidate')
    assert not s['evidence_sufficient']
    assert 'duplicate_match' in s['evidence_assessment']['missing']
    assert after_evidence(s)=='refine'


def test_credible_duplicate_preserved_even_when_guide_available():
    s=fixture('duplicate_candidate',compatible=True,guide=True)
    assert s['evidence_sufficient'] and s['evidence_assessment']['disposition']=='duplicate_candidate'


def test_complete_guide_preferred_to_escalation():
    s=fixture('escalate',guide=True)
    assert s['evidence_sufficient'] and s['evidence_assessment']['disposition']=='guide'
    assert set(s['evidence_assessment']['coverage'])==set(TOPICS_BY_ACTION['guide'])


def test_complete_guide_preferred_to_unsubstantiated_duplicate():
    s=fixture('duplicate_candidate',guide=True)
    assert s['evidence_sufficient'] and s['evidence_assessment']['disposition']=='guide'


def test_unknown_alternative_ids_do_not_override_escalation():
    s=fixture('escalate',guide=True,unknown=True)
    assert s['evidence_assessment']['disposition']=='escalate'


def test_material_question_routes_to_clarification_without_repeated_search():
    s=fixture('duplicate_candidate',questions=['Which deployment environment?'])
    assert not s['evidence_sufficient'] and after_evidence(s)=='ask'
    assert s['classification']['questions']==['Which deployment environment?']


def test_material_question_respects_limit_and_no_secret_values():
    s=fixture('guide',questions=['What is your API key?'],clarifications=2)
    assert after_evidence(s)=='escalate'
    assert 'Do not provide' in s['classification']['questions'][0]
