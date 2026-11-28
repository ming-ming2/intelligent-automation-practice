"""Compare retrieval modes using manually reviewed qrels. No labels are fabricated."""
import argparse
import json
from pathlib import Path
from app.config import DATA
from app.io import read_jsonl, write_json


def metrics(ranking, relevant, k):
    # Retrieval unit is unique source document, not chunk.
    ranks=list(dict.fromkeys(ranking))[:k]
    hits=[i for i,d in enumerate(ranks,1) if d in relevant]
    return {'precision':len(hits)/k,'recall':len(hits)/len(relevant),'rr':1/hits[0] if hits else 0.0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--qrels',type=Path,required=True); p.add_argument('--k',type=int,default=5)
    a=p.parse_args()
    if a.k<1: raise ValueError('k >= 1')
    qrels=read_jsonl(a.qrels)
    if not qrels: raise ValueError('Manually annotate nonempty qrels first')
    from app.rag.retriever import get_retriever
    retriever=get_retriever()
    cases={c['issue_number']:c for c in read_jsonl(DATA/'eval_cases.jsonl')}
    doc_ids={d['document_id'] for d in retriever.rows}
    rows=[]
    for row in qrels:
        issue=row['issue_number']; query=row['query'].strip(); relevant=set(row['relevant_document_ids'])
        if issue not in cases or not query or not relevant or not relevant <= doc_ids or f'issue-{issue}' in relevant:
            raise ValueError(f'Invalid qrels for {issue}')
        for mode in ('dense','sparse','hybrid'):
            import time
            start=time.perf_counter()
            docs=retriever.search(query,mode=mode,top_k=max(a.k*5,a.k))
            ranking=list(dict.fromkeys(d['document_id'] for d in docs if d['document_id']!=f'issue-{issue}'))[:a.k]
            rows.append({'issue_number':issue,'query':query,'mode':mode,'ranked_documents':ranking,'seconds':time.perf_counter()-start,**metrics(ranking,relevant,a.k)})
    summary={mode:{key:sum(r[key] for r in rows if r['mode']==mode)/len(qrels) for key in ('precision','recall','rr','seconds')} for mode in ('dense','sparse','hybrid')}
    report={'k':a.k,'queries':len(qrels),'summary':summary,'rows':rows,'note':'MRR is mean of rr; human annotation required; current snapshots are retrospective, not prospective.'}
    write_json(DATA.parent/'results'/'retrieval_evaluation.json',report)
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
