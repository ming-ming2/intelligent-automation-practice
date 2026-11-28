from app.agent.graph import Services
from app.agent.nodes.evidence import evaluate_evidence, TOPICS_BY_ACTION
from app.agent.nodes.report import citation_issues
from app.agent.nodes.analysis import diagnose_again
from app.agent.routing import after_review, after_refine


def state():
    return {'input_text':'fixture','retrieved_docs':[{'chunk_id':'issue-a','source_type':'past_issue'}, {'chunk_id':'doc-b','source_type':'official_doc'}]}


def judge(disposition, duplicate_id='issue-a'):
    def ask(schema, instructions, payload):
        return schema(disposition=disposition, reason='fixture', duplicate_compatible=disposition=='duplicate_candidate', topics=[{'topic':t,'chunk_ids':[duplicate_id if t=='duplicate_match' else 'doc-b']} for t in TOPICS_BY_ACTION[disposition]])
    return Services(ask, None)


def test_duplicate_evidence_must_be_actual_issue():
    out=evaluate_evidence(state(),judge('duplicate_candidate','doc-b'))
    assert not out['evidence_sufficient'] and out['evidence_assessment']['missing']==['duplicate_match']
    assert evaluate_evidence(state(),judge('duplicate_candidate'))['evidence_sufficient']


def test_escalation_does_not_require_a_fix():
    out=evaluate_evidence(state(),judge('escalate'))
    assert out['evidence_sufficient']
    assert 'action_or_workaround' not in out['evidence_assessment']['coverage']


def test_claim_cannot_borrow_citation_from_other_topic():
    topics=['symptom_or_cause','triage_basis']; docs=[{'chunk_id':'a'},{'chunk_id':'b'}]
    draft={'next_action':'escalate','claims':[{'topic':t,'chunk_ids':['a']} for t in topics]}
    assert citation_issues(draft,docs,['a','b'],topics,{'symptom_or_cause':['a'],'triage_basis':['b']},'escalate')
    draft['claims'][1]['chunk_ids']=['b']
    assert not citation_issues(draft,docs,['a','b'],topics,{'symptom_or_cause':['a'],'triage_basis':['b']},'escalate')
    assert citation_issues(draft,docs,['a','b'],topics,None,'guide')


def test_duplicate_not_resolution():
    assert after_review({'review_status':'APPROVED','draft_report':{'next_action':'duplicate_candidate'}})=='duplicate'


def test_diagnosis_does_not_repeat_failed_queries():
    def ask(schema,*args): return schema(queries=['  OLD  '])
    out=diagnose_again({'draft_report':{'summary':'failed'}, 'used_search_queries':['old'], 'resolution_feedback':'still fails','diagnostic_count':0},Services(ask,None))
    assert out['failed_attempts'][0]['feedback']=='still fails'
    assert after_refine(out)=='escalate'


def test_benchmark_does_not_send_reference():
    from app.benchmark import baseline
    case={'issue_number':1,'input_text':'actual initial report','reference_comments':['secret answer'],'labels_reference':['bug']}
    def ask(schema, instructions, payload):
        assert payload=={'input_text':'actual initial report','documents':[]}
        return schema(action='clarification',summary='fixture',questions=['version?'],proposed_steps=[],citation_ids=[],limitations=[])
    assert baseline(case,ask)['unknown_citations']==[]
