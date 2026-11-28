"""Local single-worker API. Live uses V2 graph; demo is a labeled UI fixture."""
import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from app.config import DATA, ROOT
from app.io import read_jsonl
from app.privacy import redact

log = logging.getLogger(__name__)
Mode = Literal['demo', 'live']

class CreateCase(BaseModel):
    mode: Mode = 'demo'
    text: str | None = Field(default=None, max_length=20000)
    issue_number: int | None = Field(default=None, gt=0)
    search_mode: Literal['hybrid', 'dense', 'sparse'] = 'hybrid'
    output_language: Literal['ko', 'auto'] = 'ko'

    @model_validator(mode='after')
    def one_input(self):
        if bool(self.text and self.text.strip()) == bool(self.issue_number):
            raise ValueError('Supply exactly one of text or issue_number')
        if self.mode == 'demo' and self.issue_number:
            raise ValueError('Demo accepts text only')
        return self

class ResumeCase(BaseModel):
    revision: int = Field(ge=0)
    kind: Literal['clarification', 'review', 'resolution']
    answer: str = Field(default='', max_length=10000)
    status: Literal['APPROVED','REVISION_REQUESTED','REJECTED','yes','no','unknown'] | None = None
    feedback: str = Field(default='', max_length=10000)

    def reply(self):
        if self.kind == 'clarification':
            if self.status is not None:
                raise HTTPException(422, 'Clarification accepts answer only')
            return {'answer': redact(self.answer)}
        valid = ('APPROVED','REVISION_REQUESTED','REJECTED') if self.kind == 'review' else ('yes','no','unknown')
        if self.status not in valid:
            raise HTTPException(422, 'Invalid decision for this step')
        if self.status in ('REVISION_REQUESTED','no') and not self.feedback.strip():
            raise HTTPException(422, 'Feedback is required')
        return {'status':self.status,'feedback':redact(self.feedback)}


def now():
    return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, updated TEXT NOT NULL, payload TEXT NOT NULL)')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, row):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO cases VALUES (?,?,?)', (row['id'], row['updated_at'], json.dumps(row, ensure_ascii=False)))

    def get(self, case_id):
        with self.connect() as db:
            r = db.execute('SELECT payload FROM cases WHERE id=?',(case_id,)).fetchone()
        if not r:
            raise HTTPException(404, 'Case not found')
        return json.loads(r[0])

    def all(self):
        with self.connect() as db:
            return [json.loads(r[0]) for r in db.execute('SELECT payload FROM cases ORDER BY updated DESC')]


def live_ready(data):
    import importlib.util
    return bool(os.getenv('OPENAI_API_KEY')) and all((data / f).exists() for f in ('index_manifest.json','chunks.jsonl','corpus.jsonl')) and all(importlib.util.find_spec(m) is not None for m in ('langgraph','langchain_openai','langchain_chroma','rank_bm25'))

class LiveEngine:
    def __init__(self, data):
        self.data = data

    def run(self, row, reply=None):
        from langgraph.checkpoint.sqlite import SqliteSaver
        from langgraph.types import Command
        from app.agent.graph import build_graph
        from app.agent.state import initial_state
        from app.main import config, bind_snapshot, assert_snapshot
        with SqliteSaver.from_conn_string(str(self.data/'web_checkpoints.sqlite')) as saver:
            graph = build_graph(saver)
            cfg = config(row['id'])
            if reply is None:
                graph.invoke(bind_snapshot(initial_state(row['text'],row['id'],row['issue_number'],row['search_mode'], output_language=row.get('output_language','auto'))), cfg)
            else:
                before = graph.get_state(cfg)
                if not before.interrupts:
                    raise RuntimeError('No pending checkpoint')
                assert_snapshot(before.values)
                graph.invoke(Command(resume=reply), cfg)
            snap = graph.get_state(cfg)
            return dict(snap.values), snap.interrupts[0].value if snap.interrupts else None

class DemoEngine:
    """Explicitly synthetic UI rehearsal, not an agent or technical advice."""
    def run(self, row, reply=None):
        s = row.get('state') or {'input_text':row['text'],'trace':[],'classification':{'category':'demo_fixture'},'retrieved_docs':[], 'execution_status':'RUNNING'}
        event = row.get('interrupt')
        def step(node, message):
            s['trace'].append({'node':node,'message':message})
        def draft():
            step('retrieve_guidance','UI fixture: no retrieval executed')
            step('evaluate_evidence','UI fixture: no model evaluation')
            s['evidence_assessment']={'demo':True,'reason':'Synthetic UI fixture; no evidence retrieved'}
            s['draft_report']={'summary':'[DEMO] 화면 및 승인 흐름 검증용 가상 보고서','claims':[],'limitations':['실제 검색/LLM/진단이 실행되지 않았습니다.'], 'next_action':'guide'}
            s['validation_result']={'demo':True,'passed':None,'issues':[]}
            step('create_draft','Synthetic report')
            return {'kind':'review','draft_report':s['draft_report']}
        if reply is None:
            step('classify_case','UI fixture: classification not executed')
            return s, {'kind':'clarification','questions':['[DEMO] 사용 버전과 실행 환경을 입력해 보세요.']}
        kind=event['kind']
        if kind=='clarification':
            step('request_more_info','Demo reply received')
            if not reply['answer'].strip():
                s.update(execution_status='ON_HOLD',hold_reason='Demo: no information')
                return s,None
            s.setdefault('clarification_answers',[]).append(reply['answer'])
            return s,draft()
        if kind=='review':
            step('human_review',reply['status'])
            if reply['status']=='REJECTED':
                s.update(execution_status='ON_HOLD',hold_reason='Demo: rejected')
                return s,None
            if reply['status']=='REVISION_REQUESTED':
                s['revision_count']=s.get('revision_count',0)+1
                if s['revision_count']>2:
                    s.update(execution_status='ON_HOLD',hold_reason='Demo: revision limit')
                    return s,None
                return s,draft()
            return s,{'kind':'resolution','question':'[DEMO] 해결 여부 입력 화면 테스트','draft_report':s['draft_report']}
        step('confirm_resolution',reply['status'])
        if reply['status']=='no':
            s['diagnostic_count']=s.get('diagnostic_count',0)+1
            if s['diagnostic_count']<=1:
                return s,draft()
        # Demo is never counted as a real resolved issue.
        s.update(execution_status={'yes':'DEMO_COMPLETE','no':'ESCALATED','unknown':'UNCONFIRMED'}[reply['status']], final_report={'summary':'[DEMO] UI 흐름 검증 완료','demo':True,'simulated_feedback':reply['status']})
        return s,None


def create_app(data=DATA, live_engine=None, ready_check=live_ready):
    data=Path(data)
    store=Store(data/'web_cases.sqlite')
    lock=RLock()  # single local worker; prevents concurrent checkpoint mutation
    api=FastAPI(title='TechResolve AI API',version='3.0.0')
    live=live_engine or LiveEngine(data)
    demo=DemoEngine()

    def issues():
        path=data/'eval_cases.jsonl'
        if not path.exists():
            return []
        # Never expose reference answers to frontend or live model input.
        return [{'issue_number':x['issue_number'],'title':x['input_text'].splitlines()[0][:250], 'input_text':redact(x['input_text']), 'source_url':x['source_url']} for x in read_jsonl(path)]

    def advance(row, reply=None):
        row.update(status='RUNNING',updated_at=now(),revision=row['revision']+1,error=None)
        store.put(row)
        try:
            state,event=(demo if row['mode']=='demo' else live).run(row,reply)
            row.update(state=state,interrupt=event,status='WAITING' if event else state.get('execution_status','UNKNOWN'))
        except Exception as exc:
            log.warning('Case %s failed: %s',row['id'],type(exc).__name__)
            row.update(status='ERROR',error=f'{type(exc).__name__}: 실행 실패. 데이터/인덱스/API 설정 확인 후 새 문의를 생성하세요.',interrupt=None)
        row['updated_at']=now()
        store.put(row)
        return row

    @api.get('/api/health')
    def health():
        return {'status':'ok','live_ready':ready_check(data),'demo_available':True,'issue_count':len(issues()),'note':'Local single-worker application; no GitHub writes.'}

    @api.get('/api/issues')
    def issue_list():
        return issues()

    @api.get('/api/cases')
    def case_list():
        return [{k:r[k] for k in ('id','mode','status','created_at','updated_at','revision','issue_number','search_mode')} | {'title':r['text'].splitlines()[0][:150]} for r in store.all()]

    @api.get('/api/cases/{case_id}')
    def detail(case_id:str):
        return store.get(case_id)

    @api.post('/api/cases',status_code=201)
    def create(req:CreateCase):
        with lock:
            if req.mode=='live' and not ready_check(data):
                raise HTTPException(503,'Live mode requires data, index, dependencies and OPENAI_API_KEY')
            text=req.text
            if req.issue_number:
                issue=next((i for i in issues() if i['issue_number']==req.issue_number),None)
                if not issue:
                    raise HTTPException(404,'Collected evaluation issue not found')
                text=issue['input_text']
            row={'id':uuid4().hex,'mode':req.mode,'text':redact(text.strip()),'issue_number':req.issue_number,'search_mode':req.search_mode,'output_language':req.output_language,'status':'NEW','created_at':now(),'updated_at':now(),'revision':0,'state':{},'interrupt':None,'error':None}
            return advance(row)

    @api.post('/api/cases/{case_id}/resume')
    def resume(case_id:str,req:ResumeCase):
        with lock:
            row=store.get(case_id)
            if row['revision']!=req.revision or row['status']!='WAITING' or not row['interrupt'] or row['interrupt']['kind']!=req.kind:
                raise HTTPException(409,'Stale revision or no matching pending step; reload case')
            return advance(row,req.reply())

    @api.get('/api/metrics')
    def metrics():
        rows=store.all()
        live_rows=[r for r in rows if r['mode']=='live']
        terminal=['RESOLVED','UNCONFIRMED','DUPLICATE_CANDIDATE','ESCALATED','ON_HOLD']
        return {'total':len(live_rows),'demo_count':len(rows)-len(live_rows),'waiting':sum(r['status']=='WAITING' for r in live_rows),'resolved':sum(r['status']=='RESOLVED' for r in live_rows),'escalated':sum(r['status']=='ESCALATED' for r in live_rows),'terminal':sum(r['status'] in terminal for r in live_rows),'statuses':{s:sum(r['status']==s for r in live_rows) for s in [*terminal,'WAITING','ERROR','RUNNING']}}

    dist=ROOT/'frontend'/'dist'
    if dist.exists():
        api.mount('/',StaticFiles(directory=dist,html=True),name='frontend')
    return api

app=create_app()
