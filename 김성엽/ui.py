"""Local demo UI. In-memory checkpoint only; CLI provides persistent SQLite."""
import streamlit as st
from uuid import uuid4
from app.config import DATA
from app.io import read_jsonl
from app.agent.graph import build_graph
from app.agent.state import initial_state
from app.main import config, waiting, result, bind_snapshot, assert_snapshot
from langgraph.types import Command

st.set_page_config(page_title='TechResolve AI',layout='wide')
st.title('TechResolve AI')
st.caption('Streamlit 기술지원 · Hybrid RAG + LangGraph · 실제 수정/이슈 등록은 수행하지 않음')
# Graph is per session, not a global cross-user cache.
if 'graph' not in st.session_state:
    st.session_state.graph=build_graph()
if 'case_id' not in st.session_state:
    st.session_state.case_id=None
graph=st.session_state.graph
path=DATA/'eval_cases.jsonl'
if not path.exists() or not (DATA/'index_manifest.json').exists():
    st.error('먼저 실제 데이터 수집 및 인덱싱을 수행하세요. README 참조.'); st.stop()
cases=read_jsonl(path)
options={str(x['issue_number']):x for x in cases}
selected=st.selectbox('평가용 실제 이슈', ['직접 입력',*options])
if selected=='직접 입력':
    text=st.text_area('기술 문의 (비밀번호, 토큰 등 입력 금지)')
else:
    case=options[selected]; text=case['input_text']; st.markdown(f"[원본 이슈]({case['source_url']})"); st.text(text[:4000])
mode=st.selectbox('검색 방법',['hybrid','dense','sparse'])
if st.button('새 문의 분석',disabled=not text.strip()):
    st.session_state.case_id=uuid4().hex
    cfg=config(st.session_state.case_id)
    with st.spinner('분석 중'):
        try:
            graph.invoke(bind_snapshot(initial_state(text,st.session_state.case_id,None if selected=='직접 입력' else int(selected),mode)),cfg)
        except Exception as exc:
            st.error(f'실행 실패: {type(exc).__name__}. 환경 설정/네트워크/인덱스를 확인하세요.'); st.stop()
if st.session_state.case_id:
    cfg=config(st.session_state.case_id)
    event=waiting(graph,cfg)
    state=result(graph,cfg)
    if event:
        st.subheader('입력 대기: '+event['kind'])
        with st.form('reply_'+event['kind']):
            if event['kind']=='clarification':
                st.write(event['questions']); reply={'answer':st.text_area('추가 정보')}
            elif event['kind']=='review':
                st.json(event['draft_report']); reply={'status':st.selectbox('검토 결정',['APPROVED','REVISION_REQUESTED','REJECTED']), 'feedback':st.text_area('검토 의견')}
            else:
                st.json(event['draft_report']); reply={'status':st.selectbox('실제 해결 여부',['unknown','yes','no']), 'feedback':st.text_area('실제 관찰 결과')}
            submitted=st.form_submit_button('제출하고 실행 재개')
        if submitted:
            try:
                assert_snapshot(state)
                with st.spinner('실행 재개 중'): graph.invoke(Command(resume=reply),cfg)
            except Exception as exc:
                st.error(f'실행 실패: {type(exc).__name__}'); st.stop()
            st.rerun()
    else:
        st.subheader('처리 결과: '+str(state.get('execution_status','UNKNOWN')))
        st.json(state.get('final_report') or {'hold_reason':state.get('hold_reason')})
    with st.expander('실행 경로 및 근거'):
        st.json(state.get('trace',[])); st.json(state.get('evidence_assessment',{}))
        for d in state.get('retrieved_docs',[]):
            st.markdown(f"[{d['title']}]({d['source_url']}) · `{d['chunk_id']}` · {d['role']}")
            st.text(d['content'])
