import json
from pathlib import Path
import pytest
from app.io import read_jsonl, write_jsonl, sha256
from app.services import collect as c

@pytest.mark.parametrize('separator', ['\u0085', '\u2028', '\u2029'])
def test_jsonl_unicode_separators(tmp_path, separator):
    path = tmp_path / 'sample.jsonl'
    rows = [{'content': 'left' + separator + 'right'}, {'content': 'second'}]
    write_jsonl(path, rows)
    before = sha256(path)
    assert read_jsonl(path) == rows
    assert sha256(path) == before

def test_invalid_json_still_raises(tmp_path):
    path = tmp_path / 'bad.jsonl'
    path.write_text('{"broken": "value\n', encoding='utf-8')
    with pytest.raises(json.JSONDecodeError):
        read_jsonl(path)

def issue(n, body='original issue'):
    return dict(number=n, title=f'issue {n}', body=body, html_url=f'https://github.com/streamlit/streamlit/issues/{n}', state='closed', state_reason='completed', created_at='2025-01-01T00:00:00Z', updated_at='2025-01-02T00:00:00Z', closed_at='2025-01-02T00:00:00Z', labels=[])

def comment(i, body):
    return dict(html_url=f'https://github.com/streamlit/streamlit/issues/1#issuecomment-{i}', body=body, created_at='2025-01-01T00:00:00Z', updated_at='2025-01-01T00:00:00Z', author_association='NONE')

@pytest.mark.parametrize('historical', [False, True])
def test_reference_filter_policy(tmp_path, monkeypatch, historical):
    monkeypatch.setattr(c, 'DATA', tmp_path)
    class Fake:
        cache_hits=0
        network_requests=0
        def __init__(self, **kw): pass
        def issue(self, n):
            return {**issue(n), 'created_at':'2026-01-01T00:00:00Z'}
        def comments(self, n):
            if n == 1:
                return [comment(1, 'earlier helpful advice'), comment(2, 'duplicate #99'), comment(3, 'reply without explicit number')]
            return []
        def pages(self, path, **kw):
            if path == 'issues':
                yield from [issue(1), issue(2, 'same as #99'), issue(99), issue(3)]
    monkeypatch.setattr(c, 'GitHub', Fake)
    monkeypatch.setattr(c, 'fetch_docs', lambda *args: iter([]))
    manifest = c.collect(None, [99], [], historical=historical, releases=0)
    rows = read_jsonl(tmp_path / 'corpus.jsonl')
    assert manifest['corpus_sha256'] == sha256(tmp_path / 'corpus.jsonl')
    assert [r['issue_number'] for r in rows] == ([3] if historical else [1, 3])
    assert manifest['skipped_issues']['references_eval'] == (2 if historical else 1)
    assert manifest['reference_comments_removed'] == (0 if historical else 2)
    if not historical:
        assert [x['body'] for x in rows[0]['comments']] == ['earlier helpful advice']
        assert manifest['reference_comment_pruning'][0]['issue_number'] == 1
        assert not c.refs_excluded(json.dumps(rows), {99})
