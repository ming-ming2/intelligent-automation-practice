from app.rag.retriever import diversify, rrf
from app.rag.ingest import clean_index_text, chunk_records


def test_document_cap_keeps_rank_order_and_fills_from_candidates():
    ids = ['a1', 'a2', 'a3', 'b1', 'b2', 'c1']
    rows = {x: {'document_id': x[0]} for x in ids}
    assert diversify(ids, rows, 5) == ['a1', 'a2', 'b1', 'b2', 'c1']
    assert diversify(ids, rows, 5, 0) == ids[:5]
    assert diversify(ids[:3], rows, 5) == ['a1', 'a2']


def test_rrf_scores_not_modified_by_diversification():
    rank, score = rrf([['a1', 'a2', 'b1'], ['a1', 'a2', 'b1']])
    rows = {x: {'document_id': x[0]} for x in rank}
    assert diversify(rank, rows, 2, 1) == ['a1', 'b1']
    assert score['a2'] > score['b1']


def test_notification_echo_removed_but_new_reply_preserved():
    mail = 'Cc: someone@example.com\nSubject: Re: [streamlit/streamlit] bug\nUser left a comment (https://github.com/streamlit/streamlit/issues/1)'
    assert clean_index_text('I reproduced the error on 1.2.3.\n\n' + mail, True) == 'I reproduced the error on 1.2.3.'
    assert clean_index_text(mail, True) == ''
    assert 'Subject: Widget behavior' in clean_index_text('Subject: Widget behavior\nActual technical text', True)


def test_local_profile_and_secret_mask_preserve_code_suffix():
    text = 'file:///C:/Users/test-user/project/main.py and C:\\Users\\test-user\\app.py and /home/test-user/app.py\npassword=secret12345'
    result = clean_index_text(text)
    assert 'test-user' not in result and 'secret12345' not in result
    assert 'main.py' in result and 'app.py' in result


def test_chunk_records_skips_noise_and_preserves_issue_metadata():
    class Splitter:
        def split_text(self, body):
            return ['}', 'a', 'actual code'] if body else []
    row = {'document_id':'issue-1','source_url':'https://github.com/streamlit/streamlit/issues/1','content':'actual code', 'title':'Test','retrieved_at':'now','source_type':'past_issue','state':'open'}
    chunks=chunk_records([row], Splitter())
    assert len(chunks)==1 and chunks[0]['issue_state']=='open'
    assert chunks[0]['content']=='actual code'
