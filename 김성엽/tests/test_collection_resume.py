import json
from pathlib import Path
import pytest
import requests
from app.services import collect as c
from app.services.github import GitHub

class Response:
    def __init__(self, data, status=200, headers=None):
        self.data, self.status_code, self.headers = data, status, headers or {}
        self.text = json.dumps(data)
    def json(self): return self.data
    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


def issue(n, state='closed'):
    return {'id':n,'number':n,'state':state,'title':f'Issue {n}', 'body':'actual example body',
            'created_at':'2025-01-01T00:00:00Z','updated_at':'2025-01-02T00:00:00Z',
            'closed_at':'2025-01-02T00:00:00Z' if state=='closed' else None,
            'html_url':f'https://github.com/streamlit/streamlit/issues/{n}', 'labels':[],
            'user':{'login':'private-name','type':'User'}}


def test_cache_resume_after_interruption(tmp_path, monkeypatch):
    monkeypatch.setattr('app.services.github.time.sleep', lambda _:None)
    api = GitHub(token='',cache_dir=tmp_path)
    calls=[]
    def fail_second(url,params=None,**kw):
        calls.append(params.get('after'))
        if 'after' not in params:
            return Response([issue(n) for n in range(100)], headers={'Link': '<https://api.github.com/repositories/1/issues?state=all&per_page=100&after=cursor2>; rel="next"'})
        raise requests.ConnectionError('offline')
    monkeypatch.setattr(api.session,'get',fail_second)
    with pytest.raises(requests.ConnectionError):
        list(api.pages('issues',state='all'))
    assert calls==[None,'cursor2','cursor2','cursor2','cursor2']
    assert len(list(tmp_path.glob('*.json')))==1
    api2=GitHub(token='',cache_dir=tmp_path)
    calls2=[]
    def resume(url,params=None,**kw):
        calls2.append(params.get('after'))
        return Response([issue(100,'open')])
    monkeypatch.setattr(api2.session,'get',resume)
    rows=list(api2.pages('issues',state='all'))
    assert len(rows)==101 and calls2==['cursor2'] and api2.cache_hits==1
    assert 'login' not in rows[0]['user']


def test_rate_limit_long_wait_stops_without_retry(tmp_path,monkeypatch):
    api=GitHub(token='',cache_dir=tmp_path)
    monkeypatch.setattr(api.session,'get',lambda *a,**k: Response({},429,{'Retry-After':'120'}))
    with pytest.raises(RuntimeError,match='120 seconds'):
        api.get('issues')
    assert api.network_requests==1 and not list(tmp_path.glob('*.json'))


def test_transient_error_retries(tmp_path,monkeypatch):
    api=GitHub(token='',cache_dir=tmp_path)
    responses=iter([Response({},503),Response([issue(1)])])
    monkeypatch.setattr(api.session,'get',lambda *a,**k: next(responses))
    monkeypatch.setattr('app.services.github.time.sleep',lambda _:None)
    assert api.get('issues')[0]['number']==1
    assert api.network_requests==2


def test_full_collect_includes_both_states_excludes_eval_and_pr(tmp_path,monkeypatch):
    monkeypatch.setattr(c,'DATA',tmp_path)
    calls=[]
    class Fake:
        cache_hits=0; network_requests=0
        def __init__(self,**kw): pass
        def issue(self,n): return issue(n)
        def comments(self,n): return []
        def pages(self,path,**kw):
            calls.append((path,kw))
            if path=='issues':
                yield from [issue(1,'open'),issue(1,'open'),issue(2),issue(3),{**issue(4),'pull_request':True}]
            elif path=='releases':
                yield {'id':8,'tag_name':'1.0','body':'release notes','html_url':'https://github.com/streamlit/streamlit/releases/tag/1.0'}
    monkeypatch.setattr(c,'GitHub',Fake)
    monkeypatch.setattr(c,'fetch_docs',lambda *a: iter([]))
    manifest=c.collect(None,[3],[],releases=None)
    assert calls[0][1]['state']=='all' and 'labels' not in calls[0][1]
    assert manifest['issue_states']=={'open':1,'closed':1}
    assert manifest['issue_pagination_exhausted'] and manifest['skipped_issues']['duplicate']==1
    rows=[json.loads(x) for x in (tmp_path/'corpus.jsonl').read_text().splitlines()]
    assert [r['document_id'] for r in rows]==['issue-1','issue-2','release-8']


def test_limit_and_scope_refresh(tmp_path,monkeypatch):
    monkeypatch.setattr(c,'DATA',tmp_path)
    class Fake:
        cache_hits=0; network_requests=0
        def __init__(self,**kw): pass
        def issue(self,n): return issue(n)
        def comments(self,n): return []
        def pages(self,path,**kw): yield from [issue(1),issue(2)]
    monkeypatch.setattr(c,'GitHub',Fake)
    monkeypatch.setattr(c,'fetch_docs',lambda *a: iter([]))
    a=c.collect(1,[3],[],releases=0)
    b=c.collect(2,[3],[],releases=0)
    assert a['cache_key']==b['cache_key'] and not a['issue_pagination_exhausted']
    c.collect(2,[3],[],releases=0,refresh=True)
    assert len(list((tmp_path/'collection_cache').glob('*-archived-*')))==1


def test_newest_order_has_separate_cache(tmp_path,monkeypatch):
    monkeypatch.setattr(c,'DATA',tmp_path)
    calls=[]
    class Fake:
        cache_hits=0; network_requests=0
        def __init__(self,**kw): pass
        def issue(self,n): return issue(n)
        def comments(self,n): return []
        def pages(self,path,**kw):
            calls.append(kw)
            yield from ([issue(2),issue(1)] if kw['direction']=='desc' else [issue(1),issue(2)])
    monkeypatch.setattr(c,'GitHub',Fake)
    monkeypatch.setattr(c,'fetch_docs',lambda *a: iter([]))
    old=c.collect(1,[3],[],releases=0)
    new=c.collect(1,[3],[],releases=0,order='newest')
    extended=c.collect(2,[3],[],releases=0,order='newest')
    assert [x['direction'] for x in calls]==['asc','desc','desc']
    assert old['cache_key']!=new['cache_key']==extended['cache_key']
    assert new['issue_order']=='newest'
    assert (tmp_path/'collection_cache'/old['cache_key']).exists()
    assert [json.loads(x)['issue_number'] for x in (tmp_path/'corpus.jsonl').read_text().splitlines()]==[2,1]
