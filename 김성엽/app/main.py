"""CLI for live public issue support, with SQLite checkpoint and explicit resume."""
import argparse
import json
from uuid import uuid4
from app.config import DATA
from app.io import read_jsonl, write_json
from app.agent.graph import build_graph
from app.agent.state import initial_state


def get_case(number):
    path = DATA / 'eval_cases.jsonl'
    if path.exists():
        for case in read_jsonl(path):
            if case['issue_number'] == number:
                return case['input_text']
    raise ValueError('Use an issue in data/eval_cases.jsonl (collect first). Do not use an indexed issue as evaluation input.')


def config(case_id):
    return {'configurable':{'thread_id':case_id},'recursion_limit':100}


def bind_snapshot(state):
    from app.rag.retriever import index_snapshot
    return {**state, 'index_snapshot': index_snapshot()}


def assert_snapshot(state):
    from app.rag.retriever import index_snapshot
    if state.get('index_snapshot') != index_snapshot():
        raise RuntimeError('Index changed or old checkpoint. Start a new case; do not mix evidence snapshots.')


def waiting(graph, cfg):
    snap = graph.get_state(cfg)
    return snap.interrupts[0].value if snap.interrupts else None


def result(graph,cfg):
    return graph.get_state(cfg).values


def interactive(graph, cfg):
    from langgraph.types import Command
    while (event := waiting(graph,cfg)) is not None:
        print(json.dumps(event,ensure_ascii=False,indent=2))
        kind = event['kind']
        if kind == 'clarification':
            reply = {'answer':input('Additional facts (empty -> hold): ')}
        elif kind == 'review':
            choice = input('Review approve/revise/reject: ').strip().lower()
            if choice not in ('approve','revise','reject'):
                print('Choose approve/revise/reject.'); continue
            reply = {'status':{'approve':'APPROVED','revise':'REVISION_REQUESTED','reject':'REJECTED'}[choice],
                     'feedback':input('Review feedback: ') if choice=='revise' else ''}
        else:
            status = input('Actual resolution yes/no/unknown: ').strip().lower()
            if status not in ('yes','no','unknown'):
                print('Choose yes/no/unknown.'); continue
            reply = {'status':status,'feedback':input('New observations: ') if status=='no' else ''}
        assert_snapshot(result(graph,cfg))
        graph.invoke(Command(resume=reply),cfg)
    state = result(graph,cfg)
    print(json.dumps({'status':state.get('execution_status'),'hold_reason':state.get('hold_reason'),
                      'report':state.get('final_report'),'trace':state.get('trace')},ensure_ascii=False,indent=2))
    write_json(DATA.parent / 'results' / (state['case_id']+'.json'),state)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    run=sub.add_parser('run'); inp=run.add_mutually_exclusive_group(required=True)
    inp.add_argument('--issue',type=int); inp.add_argument('--text')
    run.add_argument('--mode',choices=['dense','sparse','hybrid'],default='hybrid')
    res=sub.add_parser('resume'); res.add_argument('case_id')
    ls=sub.add_parser('list-cases')
    a=p.parse_args()
    if a.action=='list-cases':
        for x in read_jsonl(DATA/'eval_cases.jsonl'):
            print(x['issue_number'], x['source_url'], x['input_text'].splitlines()[0])
        return
    from langgraph.checkpoint.sqlite import SqliteSaver
    DATA.mkdir(exist_ok=True)
    with SqliteSaver.from_conn_string(str(DATA/'checkpoints.sqlite')) as saver:
        graph=build_graph(saver)
        case_id=uuid4().hex if a.action=='run' else a.case_id
        if not case_id.isalnum():
            raise ValueError('Invalid case ID')
        cfg=config(case_id)
        print('Case ID:',case_id,flush=True)
        if a.action=='run':
            text=get_case(a.issue) if a.issue else a.text
            graph.invoke(bind_snapshot(initial_state(text,case_id,a.issue,a.mode)),cfg)
        elif not graph.get_state(cfg).values:
            raise ValueError('Unknown case ID')
        assert_snapshot(result(graph,cfg))
        interactive(graph,cfg)

if __name__=='__main__':
    main()
