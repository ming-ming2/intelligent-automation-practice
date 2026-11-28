from types import SimpleNamespace
from app.agent.nodes.report import validate_report, escalate_case
from app.agent.nodes.analysis import safe_questions
from app.agent.schemas import ReportJudgment

D = {'chunk_id':'d','source_url':'https://example.invalid','source_type':'official_doc'}
TOPICS = ['symptom_or_cause','triage_basis']
def state():
    return {'draft_report':{'summary':'Reviewed summary','claims':[{'topic':t,'text':'fact','chunk_ids':['d']} for t in TOPICS], 'limitations':['unknown'], 'next_action':'escalate'},
            'retrieved_docs':[D], 'evidence_assessment':{'relevant_ids':['d'],'coverage':{t:['d'] for t in TOPICS},'disposition':'escalate','reason':'investigate'},
            'input_text':'original','classification':{'symptom':'initial summary'},'clarification_answers':[],'resolution_feedback':''}
def result(indices, supported=True):
    return ReportJudgment(checks=[dict(index=i,supported=supported,applicable=True,safe_to_suggest=True,reason='check') for i in indices],case_facts_consistent=True,limitations_adequate=True,reason='')
def run(responses):
    calls=[]
    def ask(schema,instructions,payload):
        calls.append(payload)
        return responses[len(calls)-1]
    out=validate_report(state(),SimpleNamespace(ask=ask))
    return out,calls

def test_invalid_indices_retry_same_draft():
    out,calls=run([result([1,2,3]),result([1,2])])
    assert out['validation_result']['passed']
    assert calls[0]['claims']==calls[1]['claims']
    assert calls[1]['expected_claim_indices']==[1,2]
    assert 'judge index retry' in out['trace'][0]['message']

def test_second_invalid_response_fails_closed():
    out,calls=run([result([1,2,3]),result([1,1])])
    assert len(calls)==2 and not out['validation_result']['passed']

def test_retry_does_not_bypass_negative_judgment():
    out,calls=run([result([1,2,3]),result([1,2],False)])
    assert not out['validation_result']['passed']

def test_valid_response_no_retry():
    out,calls=run([result([1,2])]); assert len(calls)==1 and out['validation_result']['passed']

def test_bad_citation_blocks_judge():
    s=state(); s['draft_report']['claims'][0]['chunk_ids']=['missing']
    def ask(*args): raise AssertionError('must not call judge')
    assert not validate_report(s,SimpleNamespace(ask=ask))['validation_result']['passed']

def test_sensitive_question_replaced():
    q=safe_questions(['Paste cookie names and values','What OS?'])
    assert 'Do not provide cookie values' in q[0] and q[1]=='What OS?'

def test_reviewed_summary_and_unreviewed_classification():
    s=state(); s.update(review_status='APPROVED',validation_result={'passed':True})
    r=escalate_case(s)['final_report']
    assert r['case_summary']=='Reviewed summary' and not r['classification_reviewed'] and r['report_validated']

def test_failed_report_not_approved():
    s=state(); s.update(review_status='NOT_STARTED',validation_result={'passed':False,'issues':['bad']})
    r=escalate_case(s)['final_report']
    assert not r['report_validated'] and 'reviewed_triage' not in r and r['reason']=='Report validation failed'
