import json
import pytest
from app.benchmark import execute
from app.io import read_jsonl

CASES = [{'issue_number': n, 'source_url': 'https://example.org/' + str(n)} for n in (1, 2, 3)]
MODES = ['agentic_hybrid']
SPEC = {'model': 'test', 'modes': MODES}


def test_resume_after_interrupt(tmp_path):
    calls = []
    def first(c, m):
        calls.append(c['issue_number'])
        if c['issue_number'] == 2:
            raise KeyboardInterrupt
        return {'action': 'guide'}
    with pytest.raises(KeyboardInterrupt):
        execute(CASES, MODES, tmp_path, SPEC, lambda: first)
    assert [r['issue_number'] for r in read_jsonl(tmp_path / 'triage_benchmark.jsonl')] == [1]
    def next_run(c, m):
        calls.append(c['issue_number'])
        return {'action': 'guide'}
    rows = execute(CASES, MODES, tmp_path, SPEC, lambda: next_run, resume=True)
    assert calls == [1, 2, 2, 3]
    assert len(rows) == 3
    assert json.loads((tmp_path / 'triage_benchmark_manifest.json').read_text())['complete']


def test_refuses_overwrite_and_changed_spec(tmp_path):
    execute(CASES, MODES, tmp_path, SPEC, lambda: lambda c, m: {})
    with pytest.raises(FileExistsError):
        execute(CASES, MODES, tmp_path, SPEC, lambda: None)
    with pytest.raises(ValueError, match='Resume refused'):
        execute(CASES, MODES, tmp_path, {**SPEC, 'model': 'changed'}, lambda: None, resume=True)


def test_error_retained_and_review_preserved(tmp_path):
    def run(c, m):
        raise TimeoutError
    rows = execute(CASES, MODES, tmp_path, SPEC, lambda: run)
    assert all(r['error'] == 'TimeoutError' for r in rows)
    review = tmp_path / 'human_review_template.jsonl'
    original = review.read_text()
    review.write_text(original.replace('"notes": ""', '"notes": "reviewed"'))
    def fail():
        pytest.fail('completed attempts should not be run again')
    assert execute(CASES, MODES, tmp_path, SPEC, fail, resume=True) == rows
    assert 'reviewed' in review.read_text()


def test_duplicate_checkpoint_rejected(tmp_path):
    execute(CASES, MODES, tmp_path, SPEC, lambda: lambda c, m: {})
    path = tmp_path / 'triage_benchmark.jsonl'
    path.write_text(path.read_text() + path.read_text().splitlines()[0] + '\n')
    with pytest.raises(ValueError, match='Invalid checkpoint'):
        execute(CASES, MODES, tmp_path, SPEC, lambda: None, resume=True)


def test_single_mode_selection(tmp_path):
    seen = []
    def run(c, m):
        seen.append(m)
        return {}
    execute(CASES, MODES, tmp_path, SPEC, lambda: run)
    assert seen == MODES * 3
