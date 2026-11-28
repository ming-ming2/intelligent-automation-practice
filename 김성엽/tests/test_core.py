from app.agent import routing as r
from app.agent.nodes.report import citation_issues
from app.agent.nodes.evidence import TOPICS
from app.rag.retriever import rrf, tokenize
from app.services.collect import refs_excluded, is_clean_historical, issue_doc
from app.evaluate import metrics
from app.privacy import redact


def test_rrf_prefers_consensus():
    rank,scores=rrf([['a','b'],['c','b']]); assert rank[0]=='b' and scores['b']>scores['a']

def test_rrf_duplicate():
    assert rrf([['a','a']])[1]['a']==1/61

def test_tokens():
    assert {'st.session_state','st','session_state','1.59.0'} <= set(tokenize('st.session_state 1.59.0'))

def test_evidence_routes():
    assert r.after_evidence({'evidence_sufficient':True,'retry_count':2})=='draft'
    assert r.after_evidence({'evidence_sufficient':False,'retry_count':1})=='refine'
    assert r.after_evidence({'evidence_sufficient':False,'retry_count':2})=='escalate'

def test_review_routes():
    assert r.after_review({'review_status':'APPROVED','draft_report':{'next_action':'guide'}})=='confirm'
    assert r.after_review({'review_status':'APPROVED','draft_report':{'next_action':'escalate'}})=='escalate'
    assert r.after_review({'review_status':'REVISION_REQUESTED','revision_count':2})=='hold'

def test_resolution_routes():
    assert r.after_confirmation({'execution_status':'RESOLVED'})=='finalize'
    assert r.after_confirmation({'execution_status':'UNCONFIRMED'})=='finalize'
    assert r.after_confirmation({'execution_status':'UNRESOLVED','resolution_feedback':'still broken','diagnostic_count':0})=='diagnose'
    assert r.after_confirmation({'execution_status':'UNRESOLVED','resolution_feedback':'still broken','diagnostic_count':1})=='escalate'

def test_citation_coverage():
    draft={'claims':[{'topic':t,'chunk_ids':['a']} for t in TOPICS]}
    assert citation_issues(draft,[{'chunk_id':'a'}],['a'])==[]
    assert citation_issues(draft,[{'chunk_id':'a'}],[])!=[]
    assert citation_issues({'claims':[]},[{'chunk_id':'a'}])!=[]

def test_reference_exclusion():
    assert refs_excluded('duplicate #15892',{15892})
    assert refs_excluded('github.com/streamlit/streamlit/issues/15892',{15892})
    assert not refs_excluded('#158920',{15892})

def test_historical_filter():
    assert is_clean_historical({'closed_at':'2025-01-01T00:00:00Z','updated_at':'2025-02-01T00:00:00Z'},'2025-03-01T00:00:00Z')
    assert not is_clean_historical({'closed_at':'2025-01-01T00:00:00Z','updated_at':'2026-02-01T00:00:00Z'},'2025-03-01T00:00:00Z')

def test_metrics():
    assert metrics(['a','a','b'],{'a','b'},2)=={'precision':1,'recall':1,'rr':1}

def test_secret_redaction():
    assert 'secret12345' not in redact('password=secret12345')

def test_bots_excluded():
    issue={'number':1,'html_url':'https://github.com/streamlit/streamlit/issues/1','title':'Example','body':'text','created_at':'2025-01-01','labels':[]}
    comments=[{'user':{'type':'Bot'},'body':'ignore'}, {'user':{'type':'User'},'body':'response','html_url':'https://github.com/example','author_association':'MEMBER'}]
    assert len(issue_doc(issue,comments,'now')['comments'])==1
