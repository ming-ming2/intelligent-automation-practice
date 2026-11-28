from fastapi.testclient import TestClient
from app.api.server import create_app
from app.io import write_jsonl


def test_demo_flow_and_persistence(tmp_path):
    c=TestClient(create_app(tmp_path,ready_check=lambda _:False))
    assert c.get('/api/health').json()['live_ready'] is False
    r=c.post('/api/cases',json={'text':'Test fixture','mode':'demo'}).json()
    assert r['status']=='WAITING' and r['interrupt']['kind']=='clarification'
    url='/api/cases/'+r['id']
    old=r['revision']
    r=c.post(url+'/resume',json={'revision':old,'kind':'clarification','answer':'Version 1.0'}).json()
    assert r['interrupt']['kind']=='review'
    assert c.post(url+'/resume',json={'revision':old,'kind':'clarification','answer':'again'}).status_code==409
    assert c.post(url+'/resume',json={'revision':r['revision'],'kind':'review','status':'yes'}).status_code==422
    r=c.post(url+'/resume',json={'revision':r['revision'],'kind':'review','status':'APPROVED'}).json()
    assert r['interrupt']['kind']=='resolution'
    r=c.post(url+'/resume',json={'revision':r['revision'],'kind':'resolution','status':'yes'}).json()
    assert r['status']=='DEMO_COMPLETE'
    assert c.get('/api/metrics').json()['resolved']==0
    restarted=TestClient(create_app(tmp_path,ready_check=lambda _:False))
    assert restarted.get(url).json()['status']=='DEMO_COMPLETE'
    assert restarted.get('/api/cases').json()[0]['id']==r['id']


def test_live_requires_data_and_valid_inputs(tmp_path):
    c=TestClient(create_app(tmp_path,ready_check=lambda _:False))
    assert c.post('/api/cases',json={'text':'test','mode':'live'}).status_code==503
    assert c.post('/api/cases',json={'text':' ','mode':'demo'}).status_code==422
    assert c.post('/api/cases',json={'text':'x','issue_number':1}).status_code==422
    assert c.get('/api/cases/unknown').status_code==404


def test_reference_answers_never_exposed(tmp_path):
    write_jsonl(tmp_path/'eval_cases.jsonl',[{'issue_number':42,'input_text':'Observed issue','source_url':'https://github.com/streamlit/streamlit/issues/42','reference_comments':['HIDDEN'], 'labels_reference':['hidden']}])
    class Engine:
        def run(self,row,reply=None):
            assert row['text']=='Observed issue'
            return {'execution_status':'ESCALATED','trace':[]},None
    c=TestClient(create_app(tmp_path,live_engine=Engine(),ready_check=lambda _:True))
    assert 'HIDDEN' not in c.get('/api/issues').text
    assert c.post('/api/cases',json={'mode':'live','issue_number':42}).json()['status']=='ESCALATED'
    assert c.get('/api/metrics').json()['escalated']==1
    assert c.post('/api/cases',json={'mode':'live','issue_number':43}).status_code==404


def test_demo_reject_and_missing_information(tmp_path):
    c=TestClient(create_app(tmp_path))
    r=c.post('/api/cases',json={'text':'sample'}).json()
    url='/api/cases/'+r['id']+'/resume'
    assert c.post(url,json={'revision':r['revision'],'kind':'clarification','answer':''}).json()['status']=='ON_HOLD'
    r=c.post('/api/cases',json={'text':'sample'}).json()
    url='/api/cases/'+r['id']+'/resume'
    r=c.post(url,json={'revision':r['revision'],'kind':'clarification','answer':'details'}).json()
    assert c.post(url,json={'revision':r['revision'],'kind':'review','status':'REJECTED'}).json()['status']=='ON_HOLD'
