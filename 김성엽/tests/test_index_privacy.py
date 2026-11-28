import pytest
from app.rag.ingest import clean_index_text, chunk_records, privacy_hits

@pytest.mark.parametrize('sample,secret', [
    ('JWT eyJfake.payload.signature', 'eyJfake.payload.signature'),
    ('postgresql://demo:fakepass@example.test/db', 'fakepass'),
    ('https://example.test/?token=fake123&next=yes', 'fake123'),
    ('Cookie: session=fake123; other=456', 'fake123'),
    ('Set-Cookie: session=fake123; Secure', 'fake123'),
    ('https://example.test/?token=[REDACTED]&next=yes', 'token='),
])
def test_extra_privacy(sample, secret):
    cleaned = clean_index_text(sample)
    assert secret not in cleaned
    assert not any(privacy_hits([{'title':'test','content':cleaned}]).values())


def test_pre_split_mask_and_title():
    class Splitter:
        def split_text(self, text):
            assert 'eyJfake.payload.signature' not in text
            return [text]
    row = {'document_id':'issue-1','source_url':'https://github.com/streamlit/streamlit/issues/1',
           'content':'JWT eyJfake.payload.signature and useful error', 'title':'Cookie: session=fake123',
           'retrieved_at':'now','source_type':'past_issue'}
    chunks = chunk_records([row], Splitter())
    assert len(chunks) == 1 and 'useful error' in chunks[0]['content']
    assert not any(privacy_hits(chunks).values())
    assert 'eyJfake.payload.signature' in row['content']


def test_audit_detects_unmasked_values():
    assert privacy_hits([{'title':'test','content':'Cookie: session=fake123'}])['cookie_header'] == 1
