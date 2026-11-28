"""Compare initial triage outputs on held-out public issues (not actual resolution).

Outputs are for human review; no automatic approval, no reference comments sent to models.
"""
import argparse
import json
from pathlib import Path
from hashlib import sha256 as hash_bytes
from importlib.metadata import version, PackageNotFoundError
import sys
from time import perf_counter
from uuid import uuid4
from typing import Literal
from pydantic import BaseModel
from app.config import DATA, settings
from app.io import read_jsonl, write_jsonl, write_json, sha256


class BaselineAnswer(BaseModel):
    action: Literal['guide', 'duplicate_candidate', 'escalate', 'clarification']
    summary: str
    questions: list[str]
    proposed_steps: list[str]
    citation_ids: list[str]
    limitations: list[str]


def case_input(case):
    # Never include labels, closed status, or reference comments in model input.
    return {'input_text':case['input_text']}


def baseline(case, ask, search=None):
    payload=case_input(case)
    docs=[] if search is None else [d for d in search(payload['input_text'], mode='hybrid') if d['document_id']!=f"issue-{case['issue_number']}"]
    result=ask(BaselineAnswer, 'Produce the first useful technical support response. Ask for missing material facts, propose a safe applicable solution only if justified, flag possible duplicates without closing tickets, or escalate. Cite only provided chunk IDs; no invented sources. No claim of actual resolution.', {**payload,'documents':docs}).model_dump()
    allowed={d['chunk_id'] for d in docs}
    return {'output':result,'unknown_citations':sorted(set(result['citation_ids'])-allowed),
            'retrieved_sources':[{k:d[k] for k in ('chunk_id','source_url','title')} for d in docs]}


def agent(case, graph):
    from app.main import config, waiting, result, bind_snapshot
    from app.agent.state import initial_state
    cid=uuid4().hex; cfg=config(cid)
    graph.invoke(bind_snapshot(initial_state(case['input_text'],cid,case['issue_number'])),cfg)
    event=waiting(graph,cfg); state=result(graph,cfg)
    # Stop at first real human input boundary. Do NOT auto-approve or simulate resolution.
    action='clarification' if event and event['kind']=='clarification' else state.get('draft_report',{}).get('next_action') if event and event['kind']=='review' else 'escalate' if state.get('execution_status')=='ESCALATED' else 'hold'
    return {'action':action,'interrupt':event,'output':state.get('draft_report') if event and event['kind']=='review' else state.get('final_report') if not event else None,
            'trace':state.get('trace',[]),'validation':state.get('validation_result',{}),'status':state.get('execution_status'),
            'retrieved_sources':[{k:d[k] for k in ('chunk_id','source_url','title')} for d in state.get('retrieved_docs',[])]}



MODES = ('plain_llm', 'one_shot_hybrid', 'agentic_hybrid')
SCOPE = 'first response only, no user outcome inferred; errors retained'


def run_spec(cases, modes):
    app_dir = Path(__file__).resolve().parent
    files = {p.relative_to(app_dir).as_posix(): sha256(p)
             for p in sorted(app_dir.rglob('*.py'))}
    dependencies = {}
    for package in ('langgraph', 'langchain-openai', 'langchain-chroma',
                    'chromadb', 'rank-bm25', 'pydantic', 'openai'):
        try:
            dependencies[package] = version(package)
        except PackageNotFoundError:
            dependencies[package] = None
    return {
        'checkpoint_version': 1,
        'model': settings.openai_model,
        'embedding_model': settings.embedding_model,
        'index_sha256': sha256(DATA / 'index_manifest.json'),
        'eval_sha256': sha256(DATA / 'eval_cases.jsonl'),
        'corpus_sha256': sha256(DATA / 'corpus.jsonl'),
        'chunks_sha256': sha256(DATA / 'chunks.jsonl'),
        'settings': {k: getattr(settings, k) for k in
                     ('chunk_size', 'chunk_overlap', 'top_k', 'candidate_k')},
        'code_sha256': hash_bytes(json.dumps(files, sort_keys=True).encode()).hexdigest(),
        'python': sys.version.split()[0],
        'dependencies': dependencies,
        'modes': list(modes),
        'issue_numbers': [c['issue_number'] for c in cases],
        'scope': SCOPE,
    }


def execute(cases, modes, target, spec, make_runner, resume=False):
    """Save each completed attempt atomically. Resume skips saved errors as well."""
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    result_path = target / 'triage_benchmark.jsonl'
    manifest_path = target / 'triage_benchmark_manifest.json'
    review_path = target / 'human_review_template.jsonl'
    if len({c['issue_number'] for c in cases}) != len(cases):
        raise ValueError('Duplicate evaluation issue numbers')
    if not modes or len(set(modes)) != len(modes) or not set(modes) <= set(MODES):
        raise ValueError('Invalid or duplicate modes')
    plan = [(c, mode) for c in cases for mode in modes]
    expected = [(c['issue_number'], mode) for c, mode in plan]
    total = len(plan)

    def save_manifest(rows, complete):
        write_json(manifest_path, {**spec, 'rows': len(rows),
                                   'expected_rows': total, 'complete': complete})

    if resume:
        if not manifest_path.exists():
            raise ValueError('No checkpoint manifest; start a new output directory')
        old = json.loads(manifest_path.read_text(encoding='utf-8'))
        if {k: v for k, v in old.items() if k not in ('rows', 'expected_rows', 'complete')} != spec:
            raise ValueError('Resume refused: model, data, code, settings or plan changed')
        rows = read_jsonl(result_path) if result_path.exists() else []
        # Manifest may lag result file by one row if interrupted during atomic writes.
        keys = [(r['issue_number'], r['mode']) for r in rows]
        if keys != expected[:len(keys)] or len(rows) > total:
            raise ValueError('Invalid checkpoint row order or duplicate rows')
        if old.get('rows', 0) > len(rows) or (old.get('complete') and len(rows) != total):
            raise ValueError('Checkpoint missing previously recorded results')
        if review_path.exists() and len(rows) != total:
            raise ValueError('Review file exists for an incomplete run')
    else:
        if any(p.exists() for p in (result_path, manifest_path, review_path)):
            raise FileExistsError('Output already exists; use --resume or a new --output-dir')
        rows = []
        save_manifest(rows, False)
        write_jsonl(result_path, rows)

    print(f'Progress: {len(rows)}/{total} saved; output={target}', flush=True)
    if len(rows) < total:
        runner = make_runner()
        for i, (case, mode) in enumerate(plan[len(rows):], len(rows) + 1):
            print(f'[{i:02d}/{total:02d}] #{case["issue_number"]} {mode} RUNNING', flush=True)
            start = perf_counter()
            try:
                out = runner(case, mode)
                error = None
            except Exception as exc:
                out = None
                error = type(exc).__name__
            elapsed = perf_counter() - start
            rows.append({'issue_number': case['issue_number'], 'source_url': case['source_url'],
                         'mode': mode, 'seconds': elapsed, 'result': out, 'error': error})
            write_jsonl(result_path, rows)
            save_manifest(rows, False)
            status = f'ERROR {error}' if error else 'DONE'
            print(f'[{i:02d}/{total:02d}] #{case["issue_number"]} {mode} {status} | '
                  f'{elapsed:.2f}s | checkpoint saved', flush=True)
    if not review_path.exists():
        write_jsonl(review_path, [{'issue_number': r['issue_number'], 'mode': r['mode'],
                                   'appropriate_action': None, 'facts_correct': None,
                                   'safe_and_applicable': None, 'citation_correct': None,
                                   'notes': ''} for r in rows])
    save_manifest(rows, True)
    print(f'{len(rows)} results saved; human scoring required. No actual resolution rate reported.', flush=True)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--limit', type=int, default=5)
    p.add_argument('--modes', nargs='+', choices=MODES, default=list(MODES))
    p.add_argument('--output-dir', type=Path, default=DATA.parent / 'results')
    p.add_argument('--resume', action='store_true')
    a = p.parse_args()
    if a.limit < 1 or len(set(a.modes)) != len(a.modes):
        p.error('limit must be positive and modes must be unique')
    cases = read_jsonl(DATA / 'eval_cases.jsonl')[:a.limit]
    if not cases:
        raise ValueError('Collect held-out issues first')
    spec = run_spec(cases, a.modes)

    def make_runner():
        from app.llm import ask
        from app.rag.retriever import get_retriever
        from app.agent.graph import build_graph
        retriever = get_retriever() if 'one_shot_hybrid' in a.modes else None
        graph = build_graph() if 'agentic_hybrid' in a.modes else None
        def run(case, mode):
            if mode == 'plain_llm':
                return baseline(case, ask)
            if mode == 'one_shot_hybrid':
                return baseline(case, ask, retriever.search)
            return agent(case, graph)
        return run

    execute(cases, a.modes, a.output_dir, spec, make_runner, a.resume)


if __name__ == '__main__':
    main()
