from app.agent import routing as r
from app.agent.graph import Services
from app.agent.nodes.analysis import classify_case
from app.agent.schemas import Classification


def state(ready=True, questions=None, retries=0, clarifications=0, sufficient=False):
    return {'classification': {'category':'bug','search_ready':ready,'questions':['Debug logs?'] if questions is None else questions},
            'search_queries':['st.tabs collapse 1.59.0'] if ready else [], 'retry_count':retries,
            'clarification_count':clarifications,'evidence_sufficient':sufficient}


def test_searchable_case_with_questions_searches_first():
    assert r.after_classify(state()) == 'search'


def test_vague_case_asks_first_and_stops_at_limit():
    assert r.after_classify(state(ready=False)) == 'ask'
    assert r.after_classify(state(ready=False, clarifications=2)) == 'escalate'


def test_searchable_feature_request_checks_existing_capability():
    s = state(); s['classification']['category'] = 'feature_request'
    assert r.after_classify(s) == 'search'
    s['classification']['search_ready'] = False
    assert r.after_classify(s) == 'escalate'

def test_out_of_scope_does_not_search():
    s = state(); s['classification']['category'] = 'out_of_scope'
    assert r.after_classify(s) == 'escalate'


def test_evidence_routes_with_pending_questions():
    assert r.after_evidence(state(sufficient=True)) == 'draft'
    assert r.after_evidence(state(retries=1)) == 'refine'
    assert r.after_evidence(state(retries=2)) == 'ask'
    assert r.after_evidence(state(retries=2, clarifications=2)) == 'escalate'
    assert r.after_evidence(state(retries=2, questions=[])) == 'escalate'


def test_no_novel_query_asks_or_escalates():
    s = state(); s['search_queries'] = []
    assert r.after_search_refine(s) == 'ask'
    s['clarification_count'] = 2
    assert r.after_search_refine(s) == 'escalate'
    assert r.after_refine(s) == 'escalate'


def test_blank_queries_do_not_allow_search():
    def ask(schema, instructions, payload):
        assert schema == Classification
        return schema(category='bug', symptom='', streamlit_version='', environment='', reproduction='',
                      error_text='', search_ready=True, questions=['What fails?'], queries=['  '])
    s = classify_case({}, Services(ask, None))
    assert not s['classification']['search_ready']
    assert r.after_classify(s) == 'ask'
