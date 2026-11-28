import hashlib
import json
import pytest
import requests
from app.config import REPO
from app.services.github import GitHub
from test_collection_resume import Response, issue


def link(n):
    return {'Link': f'<https://api.github.com/repositories/1/issues?state=all&sort=created&direction=desc&per_page=100&after=opaque%2B{n}>; rel="next"'}


def test_more_than_100_pages(tmp_path, monkeypatch):
    api = GitHub(token='', cache_dir=tmp_path)
    calls = []
    def fetch(url, params=None, **kw):
        assert 'page' not in params
        n = int(params['after'].split('+')[1]) if 'after' in params else 0
        calls.append(n)
        return Response([issue(n)], headers=link(n+1) if n < 104 else {})
    monkeypatch.setattr(api.session, 'get', fetch)
    args = dict(state='all', sort='created', direction='desc')
    assert [r['number'] for r in api.pages('issues', **args)] == list(range(105))
    assert len(calls) == 105
    api2 = GitHub(token='', cache_dir=tmp_path)
    monkeypatch.setattr(api2.session, 'get', lambda *a, **k: pytest.fail('cached next link not reused'))
    assert len(list(api2.pages('issues', **args))) == 105
    assert api2.cache_hits == 105


def test_legacy_comment_cache_preserved(tmp_path, monkeypatch):
    def legacy(path, params, rows):
        key = hashlib.sha256(json.dumps([REPO, path, params], sort_keys=True).encode()).hexdigest()
        (tmp_path / (key+'.json')).write_text(json.dumps(rows), encoding='utf-8')
    legacy('issues/42/comments', {'per_page':100,'page':1}, [{'id':123, 'body':'cached comment'}])
    legacy('issues', {'state':'all','per_page':100,'page':1}, [issue(999)])
    api = GitHub(token='', cache_dir=tmp_path)
    def fetch(url, params=None, **kw):
        assert url.endswith('/issues') and 'page' not in params
        return Response([issue(42)])
    monkeypatch.setattr(api.session, 'get', fetch)
    assert list(api.pages('issues', state='all'))[0]['number'] == 42
    assert api.comments(42)[0]['id'] == 123
    assert api.cache_hits == 1 and api.network_requests == 1
    assert len(list(tmp_path.glob('*.json'))) == 3


def test_repeated_cursor_fails(tmp_path, monkeypatch):
    api = GitHub(token='', cache_dir=tmp_path)
    monkeypatch.setattr(api.session,'get',lambda *a,**kw:Response([issue(1)], headers=link(1)))
    with pytest.raises(RuntimeError,match='Repeated'):
        list(api.pages('issues',state='all',sort='created',direction='desc'))


def test_bad_link_fails(tmp_path, monkeypatch):
    api = GitHub(token='', cache_dir=tmp_path)
    monkeypatch.setattr(api.session,'get',lambda *a,**kw:Response([issue(1)],headers={'Link':'<https://example.com/issues?after=1>; rel="next"'}))
    with pytest.raises(RuntimeError,match='Unexpected'):
        list(api.pages('issues',state='all'))


def test_http_error_not_silently_treated_as_end(tmp_path, monkeypatch):
    api = GitHub(token='', cache_dir=tmp_path)
    monkeypatch.setattr(api.session,'get',lambda *a,**kw:Response({},422))
    with pytest.raises(requests.HTTPError):
        list(api.pages('issues',state='all'))
