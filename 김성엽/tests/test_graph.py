"""Deterministic workflow tests; fake responses are test fixtures, never production data."""
import pytest
pytest.importorskip('langgraph')
from langgraph.types import Command
from app.agent.graph import build_graph, Services
from app.agent.state import initial_state
from app.agent.schemas import Classification, QueryPlan, EvidenceJudgment, Draft, ReportJudgment
from app.agent.nodes.evidence import TOPICS, TOPICS_BY_ACTION

D={'chunk_id':'doc-a-000-000','document_id':'doc-a','title':'Fixture','source_url':'https://example.invalid','source_type':'official_doc','role':'original','content':'fixture'}

def services(*, insufficient=False, clarify=False, bad_first=False, disposition='guide'):
    calls={'draft':0,'refine':0}
    topics=TOPICS_BY_ACTION[disposition]
    doc={**D,'source_type':'past_issue'} if disposition=='duplicate_candidate' else D
    def ask(schema, _, payload):
        if schema==Classification:
            return schema(category='bug',symptom='example',streamlit_version='1.0',environment='test',reproduction='',error_text='',search_ready=not (clarify and not payload['clarification_answers']),questions=['Version?'] if clarify and not payload['clarification_answers'] else [],queries=[] if clarify and not payload['clarification_answers'] else ['query'])
        if schema==QueryPlan:
            calls['refine']+=1; return schema(queries=[f"new-{calls['refine']}"])
        if schema==EvidenceJudgment:
            return schema(disposition=disposition,reason='fixture',duplicate_compatible=disposition=='duplicate_candidate',topics=[{'topic':t,'chunk_ids':[] if insufficient else [D['chunk_id']]} for t in topics])
        if schema==Draft:
            calls['draft']+=1
            return schema(summary='Example',claims=[{'topic':t,'text':'fixture','chunk_ids':['bad' if bad_first and calls['draft']==1 else D['chunk_id']]} for t in topics],limitations=['fixture'],next_action=disposition)
        if schema==ReportJudgment:
            return schema(checks=[{'index':i,'supported':True,'applicable':True,'safe_to_suggest':True,'reason':''} for i in range(1,len(topics)+1)],case_facts_consistent=True,limitations_adequate=True,reason='')
        raise AssertionError(schema)
    return Services(ask, lambda *_args,**_kwargs:[doc])


def start(**opts):
    g=build_graph(services=services(**opts)); cfg={'configurable':{'thread_id':'t'},'recursion_limit':100}
    g.invoke(initial_state('fixture','t'),cfg)
    return g,cfg

def resume(g,cfg,reply): g.invoke(Command(resume=reply),cfg)
def snapshot(g,cfg): return g.get_state(cfg)

def test_review_and_actual_resolution():
    g,c=start(); assert snapshot(g,c).interrupts[0].value['kind']=='review'
    resume(g,c,{'status':'APPROVED'}); assert snapshot(g,c).interrupts[0].value['kind']=='resolution'
    resume(g,c,{'status':'yes'}); assert snapshot(g,c).values['execution_status']=='RESOLVED'

def test_clarification_then_rewrite():
    g,c=start(clarify=True,bad_first=True); assert snapshot(g,c).interrupts[0].value['kind']=='clarification'
    resume(g,c,{'answer':'1.0'}); assert snapshot(g,c).values['rewrite_count']==1
    assert snapshot(g,c).interrupts[0].value['kind']=='review'

def test_insufficient_evidence_escalation():
    g,c=start(insufficient=True); s=snapshot(g,c).values
    assert s['retry_count']==2 and s['execution_status']=='ESCALATED'

def test_rejected():
    g,c=start(); resume(g,c,{'status':'REJECTED'}); assert snapshot(g,c).values['execution_status']=='ON_HOLD'

def test_unconfirmed_not_resolved():
    g,c=start(); resume(g,c,{'status':'APPROVED'}); resume(g,c,{'status':'unknown'})
    assert snapshot(g,c).values['execution_status']=='UNCONFIRMED'

def test_retry_then_escalation():
    g,c=start(); resume(g,c,{'status':'APPROVED'}); resume(g,c,{'status':'no','feedback':'still broken'})
    assert snapshot(g,c).values['diagnostic_count']==1
    resume(g,c,{'status':'APPROVED'}); resume(g,c,{'status':'no','feedback':'still broken'})
    assert snapshot(g,c).values['execution_status']=='ESCALATED'


def test_duplicate_candidate_is_not_resolved():
    g,c=start(disposition='duplicate_candidate'); resume(g,c,{'status':'APPROVED'})
    assert snapshot(g,c).values['execution_status']=='DUPLICATE_CANDIDATE'
    assert not snapshot(g,c).interrupts

def test_evidence_based_escalation_without_remedy():
    g,c=start(disposition='escalate'); resume(g,c,{'status':'APPROVED'})
    assert snapshot(g,c).values['execution_status']=='ESCALATED'
    assert snapshot(g,c).values['final_report']['reviewed_triage']['next_action']=='escalate'


def test_search_first_with_pending_questions_reaches_review():
    svc = services()
    original = svc.ask
    def ask(schema, instructions, payload):
        if schema == Classification:
            return schema(category='bug', symptom='st.tabs collapses', streamlit_version='1.59.0', environment='',
                          reproduction='', error_text='', search_ready=True, questions=['Debug logs?'], queries=['st.tabs'])
        return original(schema, instructions, payload)
    g = build_graph(services=Services(ask, svc.search)); cfg={'configurable':{'thread_id':'search-first'},'recursion_limit':100}
    g.invoke(initial_state('st.tabs collapses','search-first'),cfg)
    snap = snapshot(g,cfg)
    assert snap.interrupts[0].value['kind'] == 'review'
    nodes = [t['node'] for t in snap.values['trace']]
    assert 'retrieve_guidance' in nodes and 'evaluate_evidence' in nodes and 'request_more_info' not in nodes


def test_search_first_insufficient_evidence_then_hold():
    svc = services(insufficient=True)
    original = svc.ask
    def ask(schema, instructions, payload):
        if schema == Classification:
            return schema(category='bug', symptom='st.tabs collapses', streamlit_version='1.59.0', environment='',
                          reproduction='', error_text='', search_ready=True, questions=['Debug logs?'], queries=['st.tabs'])
        return original(schema, instructions, payload)
    g = build_graph(services=Services(ask, svc.search)); cfg={'configurable':{'thread_id':'search-hold'},'recursion_limit':100}
    g.invoke(initial_state('st.tabs collapses','search-hold'),cfg)
    snap = snapshot(g,cfg)
    assert snap.interrupts[0].value['kind'] == 'clarification'
    assert snap.values['retry_count'] == 2
    assert 'retrieve_guidance' in [t['node'] for t in snap.values['trace']]
    resume(g,cfg,{'answer':''})
    assert snapshot(g,cfg).values['execution_status'] == 'ON_HOLD'
