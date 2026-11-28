from types import SimpleNamespace
from fastapi.testclient import TestClient
from app.agent.language import ask_localized
from app.agent.state import initial_state
from app.agent.nodes.analysis import classify_case, safe_questions
from app.agent.nodes.report import escalate_case, hold_case, citation_issues
from app.agent.schemas import Classification, QueryPlan, EvidenceJudgment, Draft, ReportJudgment
from app.api.server import create_app


def test_korean_policy_on_all_structured_schemas_and_auto_unchanged():
    calls = []
    svc = SimpleNamespace(ask=lambda schema, prompt, payload: calls.append((schema,prompt,payload)))
    payload = {'documents':[{'content':'English source','chunk_id':'issue-1-000-000'}]}
    for schema in (Classification, QueryPlan, EvidenceJudgment, Draft, ReportJudgment):
        ask_localized({'output_language':'ko'}, svc, schema, 'Original prompt.', payload)
        assert 'Korean (한국어)' in calls[-1][1]
        assert 'English technical search phrases' in calls[-1][1]
        assert calls[-1][2] is payload
        ask_localized({}, svc, schema, 'Original prompt.', payload)
        assert calls[-1][1] == 'Original prompt.'


def test_korean_input_and_english_queries_are_preserved():
    state = initial_state('위젯 값이 초기화됩니다.','case',output_language='ko')
    def ask(schema, prompt, payload):
        assert '한국어' in prompt
        assert payload['input_text']=='위젯 값이 초기화됩니다.'
        return Classification(category='usage',symptom='위젯 초기화',streamlit_version='',environment='',reproduction='',error_text='',search_ready=True,questions=['버전이 무엇인가요?'],queries=['Streamlit widget resets session_state'])
    update=classify_case(state,SimpleNamespace(ask=ask))
    assert update['search_queries']==['Streamlit widget resets session_state']
    assert update['classification']['questions']==['버전이 무엇인가요?']
    assert 'output_language' not in initial_state('English','case')


def test_localized_secret_warning_hold_escalation_and_validation():
    state=initial_state('Gmail 비밀번호 초기화','case',output_language='ko')
    state['classification']={'category':'out_of_scope','symptom':'Gmail 로그인 문제'}
    assert '비밀정보는 제공하지 마세요' in safe_questions(['API 키를 알려주세요'],state)[0]
    assert '기술지원 범위를 벗어난' in escalate_case(state)['final_report']['reason']
    assert '실제 외부 티켓을 등록하지 않았습니다' in escalate_case(state)['final_report']['note']
    assert '반려' in hold_case(state)['hold_reason']
    assert '누락된 보고서 항목' in citation_issues({'claims':[]},[],state=state)[0]


def test_web_language_default_explicit_auto_and_resume(tmp_path):
    class Engine:
        def run(self,row,reply=None):
            assert row['text']=='한국어 문의'
            lang=row['output_language']
            if reply is None:
                return {'output_language':lang}, {'kind':'clarification','questions':['추가 정보가 필요한가요?']}
            assert reply['answer']=='한국어 답변'
            return {'execution_status':'ON_HOLD','output_language':lang},None
    c=TestClient(create_app(tmp_path,live_engine=Engine(),ready_check=lambda _:True))
    for params,expected in [({},'ko'),({'output_language':'auto'},'auto')]:
        r=c.post('/api/cases',json={'mode':'live','text':'한국어 문의',**params}).json()
        assert r['output_language']==expected
        r=c.post('/api/cases/'+r['id']+'/resume',json={'revision':r['revision'],'kind':'clarification','answer':'한국어 답변'}).json()
        assert r['state']['output_language']==expected
    assert c.post('/api/cases',json={'mode':'live','text':'한국어 문의','output_language':'fr'}).status_code==422
