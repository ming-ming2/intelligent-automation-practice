"""Build immutable-version Chroma collections and a matching lexical snapshot."""
import json
import re
from app.config import DATA, settings
from app.io import read_jsonl, write_jsonl, write_json, sha256
from app.llm import embeddings
from app.privacy import PATTERNS, redact


# Narrow rules for the GitHub notification echo observed in pilot retrieval.
_MAIL_HEADER = re.compile(r'(?im)^[ \t]*(?:>[ \t]*)?(?:from|sent|to|cc|subject):[^\r\n]*')
_MAIL_SUBJECT = re.compile(r'(?im)^[ \t]*(?:>[ \t]*)?subject:[ \t]*(?:re:[ \t]*)?\[streamlit/streamlit\]')
_MAIL_NOTICE = re.compile(r'(?i)left a comment|notifications@github\.com|github\.com/streamlit/streamlit/issues/\d+|avatars\.githubusercontent\.com')
_HOME = re.compile(r'(?i)(?:(?:file:///)?[a-z]:[\\/]users[\\/]|/home/|/Users/)[^\\/\s<>"\'`]+(?=[\\/])')


# Apply these rules before splitting, so a credential crossing a chunk boundary
# is not partially transmitted. Examples and placeholders may also be masked.
EXTRA_PRIVACY_RULES = {
    'jwt': re.compile(r'\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b'),
    'credential_url': re.compile(r'(?i)\b((?:https?|postgres(?:ql)?|mysql|mongodb(?:\+srv)?|rediss?)://)[^/\s:@]+:[^@\s/]+@'),
    'credential_query_parameter': re.compile(r'(?i)([?&])(?:token|access_token|api_key|password|signature|secret|sig|code)=[^&\s]+'),
    'cookie_header': re.compile(r'(?im)^([ \t]*)(?:set-cookie|cookie)[ \t]*:[ \t]*\S[^\r\n]*'),
}
_REPLACEMENTS = {
    'jwt': '[REDACTED]',
    'credential_url': r'\1[REDACTED]@',
    'credential_query_parameter': r'\1[REDACTED_QUERY_PARAMETER]',
    'cookie_header': r'\1[REDACTED_COOKIE_HEADER]',
}


def redact_index_text(text):
    # Existing corpus may already have partially redacted credential values.
    for name, pattern in EXTRA_PRIVACY_RULES.items():
        text = pattern.sub(_REPLACEMENTS[name], text)
    return redact(text)


def privacy_hits(chunks):
    """Return counts only; never echo potentially sensitive contents."""
    rules = {f'existing_rule_{i+1}': re.compile(p) for i, p in enumerate(PATTERNS)}
    rules.update(EXTRA_PRIVACY_RULES)
    counts = {name: 0 for name in rules}
    for c in chunks:
        text = c['title'] + '\n' + c['content']
        for name, pattern in rules.items():
            counts[name] += bool(pattern.search(text))
    return counts


def clean_index_text(text, is_comment=False):
    """Remove identifiable notification echoes and mask local home usernames.

    This is a narrow, best-effort transformation, not complete anonymization.
    Keep original corpus unchanged for local auditing.
    """
    if is_comment:
        for match in _MAIL_HEADER.finditer(text):
            window = text[match.start():match.start()+1200]
            if _MAIL_SUBJECT.search(window) and _MAIL_NOTICE.search(window):
                text = text[:match.start()]
                break
    return redact_index_text(_HOME.sub('[LOCAL_HOME]', text)).strip()


def chunk_records(rows, splitter):
    chunks = []
    for row in rows:
        parts = [(row['source_url'], row['content'], 'original', row.get('created_at') or row.get('published_at') or row['retrieved_at'])]
        for comment in row.get('comments', []):
            parts.append((comment['url'], comment['body'], comment['role'], comment.get('updated_at') or comment.get('created_at') or row['retrieved_at']))
        for part, (url, body, role, source_date) in enumerate(parts):
            for index, text in enumerate(splitter.split_text(clean_index_text(body, is_comment=part > 0))):
                # Catch patterns newly anchored at a chunk boundary.
                text = redact_index_text(text).strip()
                if len(text.strip()) < 2 or not any(ch.isalnum() for ch in text):
                    continue
                chunks.append({'chunk_id': f"{row['document_id']}-{part:03d}-{index:03d}",
                    'document_id': row['document_id'], 'title': clean_index_text(row['title']), 'source_url': url,
                    'source_type': row['source_type'], 'role': role, 'version': str(row.get('version') or 'unknown'),
                    'retrieved_at': row['retrieved_at'], 'source_date': source_date, 'issue_state': str(row.get('state') or 'unknown'), 'state_reason': str(row.get('state_reason') or 'unknown'), 'content': text})
    return chunks


def main():
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain_chroma import Chroma
    corpus = DATA / 'corpus.jsonl'
    manifest = json.loads((DATA / 'collection_manifest.json').read_text(encoding='utf-8'))
    if sha256(corpus) != manifest['corpus_sha256']:
        raise RuntimeError('Corpus differs from collection manifest; recollect before indexing')
    if not 0 <= settings.chunk_overlap < settings.chunk_size:
        raise ValueError('Require 0 <= overlap < chunk_size')
    splitter = RecursiveCharacterTextSplitter(chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap,
                                               separators=['\n\n', '\n', ' ', ''])
    chunks = chunk_records(read_jsonl(corpus), splitter)
    if not chunks:
        raise RuntimeError('No chunks to index')
    hits = privacy_hits(chunks)
    if any(hits.values()):
        raise RuntimeError(f'Index privacy audit failed; no embeddings requested: {hits}')
    import uuid
    name = 'techresolve_' + uuid.uuid4().hex[:16]
    store = Chroma(collection_name=name, persist_directory=str(DATA / 'chroma'),
                   embedding_function=embeddings(), collection_metadata={'hnsw:space': 'cosine'})
    # Include the title for retrieval but retain exact body in the citation metadata.
    for start in range(0, len(chunks), 100):
        batch = chunks[start:start+100]
        store.add_texts([c['title'] + '\n' + c['content'] for c in batch],
            metadatas=[{k:v for k,v in c.items() if k != 'content'} for c in batch], ids=[c['chunk_id'] for c in batch])
    write_jsonl(DATA / 'chunks.jsonl', chunks)
    write_json(DATA / 'index_manifest.json', {'collection': name, 'corpus_sha256': sha256(corpus),
        'chunks_sha256': sha256(DATA / 'chunks.jsonl'), 'chunks': len(chunks), 'embedding_model': settings.embedding_model,
        'chunk_size': settings.chunk_size, 'chunk_overlap': settings.chunk_overlap,
        'preprocessing': 'notification_echo_home_mask_credentials_v2',
        'privacy_audit_counts': hits})
    print(f'Indexed {len(chunks)} chunks in {name}')

if __name__ == '__main__':
    main()
