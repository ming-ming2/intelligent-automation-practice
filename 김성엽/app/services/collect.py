"""Public source collection. Eval issues and their comments are never indexed."""
import argparse
import hashlib
import uuid
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import requests
from bs4 import BeautifulSoup
from app.config import DATA, REPO
from app.io import write_jsonl, write_json, sha256
from app.privacy import redact
from app.services.github import GitHub

DOCS = {
    'sanity-checks': 'https://docs.streamlit.io/knowledge-base/using-streamlit/sanity-checks',
    'session-state': 'https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state',
    'caching': 'https://docs.streamlit.io/develop/concepts/architecture/caching',
    'widget-behavior': 'https://docs.streamlit.io/develop/concepts/architecture/widget-behavior',
    'execution-flow': 'https://docs.streamlit.io/develop/api-reference/execution-flow',
    'tabs': 'https://docs.streamlit.io/develop/api-reference/layout/st.tabs',
    'app-testing': 'https://docs.streamlit.io/develop/concepts/app-testing',
    'multipage': 'https://docs.streamlit.io/develop/concepts/multipage-apps',
}
# #15892 and #15893 are a documented duplicate pair. Keep both out of RAG.
DEFAULT_EVAL = [14917, 15407, 15893, 16358, 17249]
DEFAULT_EXCLUDE = [15892, 15894, 16341, 16342, 15420, 17305]


def ts():
    return datetime.now(timezone.utc).isoformat()


def labels(issue):
    return [x['name'] for x in issue.get('labels', []) if isinstance(x, dict)]


def refs_excluded(text, excluded):
    return any(re.search(rf'(?<!\w)#{n}\b|/(?:issues|pull)/{n}\b', text) for n in excluded)


def is_clean_historical(issue, cutoff):
    # Current API does not reconstruct edit history. Exclude issues edited after cutoff.
    return bool(issue.get('closed_at') and issue['closed_at'] < cutoff and issue.get('updated_at', '') < cutoff)


def issue_doc(issue, comments, retrieved_at):
    # Do not treat closed as resolved. Keep role metadata; automated comments are excluded.
    items = []
    for c in comments:
        if (c.get('user') or {}).get('type') == 'Bot' or c.get('performed_via_github_app'):
            continue
        body = redact(c.get('body') or '')
        if body.strip():
            items.append({'url': c['html_url'], 'role': c.get('author_association', 'NONE'),
                          'created_at': c.get('created_at', ''), 'updated_at': c.get('updated_at', ''), 'body': body})
    return {'document_id': f"issue-{issue['number']}", 'source_type': 'past_issue',
            'source_url': issue['html_url'], 'title': redact(issue['title']),
            'issue_number': issue['number'], 'labels': labels(issue),
            'state': issue.get('state', 'unknown'), 'state_reason': issue.get('state_reason'), 'created_at': issue['created_at'],
            'closed_at': issue.get('closed_at'), 'updated_at': issue.get('updated_at'),
            'retrieved_at': retrieved_at, 'content': redact(issue.get('body') or ''), 'comments': items}


def eval_case(issue, comments, retrieved_at):
    d = issue_doc(issue, comments, retrieved_at)
    return {'case_id': d['document_id'], 'issue_number': d['issue_number'], 'source_url': d['source_url'],
            'input_text': d['title'] + '\n\n' + d['content'], 'created_at': d['created_at'],
            'labels_reference': d['labels'], 'state_reason_reference': d['state_reason'],
            'closed_at': d['closed_at'], 'reference_comments': d['comments'],
            'retrieved_at': retrieved_at, 'reference_is_not_gold': True}


def fetch_docs(retrieved_at, cache_dir=None):
    for key, url in DOCS.items():
        cached = cache_dir / f'{key}.json' if cache_dir else None
        if cached and cached.exists():
            yield json.loads(cached.read_text(encoding='utf-8'))
            continue
        try:
            r = requests.get(url, headers={'User-Agent': 'TechResolve-course-project'}, timeout=40)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, 'html.parser')
            root = soup.select_one('article') or soup.select_one('main')
            if root is None:
                raise ValueError('Main content missing')
            for node in root.select('script, style, nav, footer, header, aside, button, svg'):
                node.decompose()
            content = redact(root.get_text('\n', strip=True))
            if len(content) < 200:
                raise ValueError('Document too short')
            doc = {'document_id': 'doc-' + key, 'source_type': 'official_doc', 'source_url': url,
                   'title': soup.title.get_text(strip=True) if soup.title else key,
                   'content': content, 'retrieved_at': retrieved_at, 'version': 'current snapshot'}
            if cached:
                write_json(cached, doc)
            yield doc
        except (requests.RequestException, ValueError) as exc:
            print(f'DOC SKIPPED {key}: {type(exc).__name__}: {exc}')


def collect(limit, eval_ids, exclude_ids, historical=False, releases=20,
            state='all', label=None, refresh=False, order='oldest'):
    if (limit is not None and limit < 1) or (releases is not None and releases < 0) or not eval_ids:
        raise ValueError('limit >=1, releases >=0 and at least one eval issue required')
    if order not in ('oldest', 'newest'):
        raise ValueError('order must be oldest or newest')
    if historical:
        if state == 'open':
            raise ValueError('historical mode requires closed issues')
        state = 'closed'
    excluded = set(eval_ids) | set(exclude_ids)
    # Separate caches for different selections, but allow increasing limit without redownloading.
    scope = {'schema': 1, 'repo': REPO, 'state': state, 'label': label,
             'historical': historical, 'eval_ids': sorted(set(eval_ids)),
             'excluded': sorted(excluded), 'docs': DOCS}
    # Keep legacy oldest cache keys intact; newest uses a separate scope.
    if order == 'newest':
        scope['issue_order'] = order
    key = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()[:16]
    cache = DATA / 'collection_cache' / key
    if refresh and cache.exists():
        cache.rename(cache.with_name(key + '-archived-' + uuid.uuid4().hex[:8]))
    cache.mkdir(parents=True, exist_ok=True)
    info = cache / 'run.json'
    if not info.exists():
        write_json(info, {'started_at': ts(), 'scope': scope})
    now = json.loads(info.read_text(encoding='utf-8'))['started_at']
    api = GitHub(cache_dir=cache / 'github')
    print(f'Collection cache: {cache} | state={state} | label={label or "ALL"} | order={order}', flush=True)
    held = [eval_case(api.issue(n), api.comments(n), now) for n in sorted(set(eval_ids))]
    if any(not row['closed_at'] for row in held):
        raise ValueError('Select closed evaluation issues with reference history')
    cutoff = min(row['created_at'] for row in held) if historical else None
    corpus, seen = [], set()
    skipped = Counter()
    reference_pruning = []
    params = {'state': state, 'sort': 'created', 'direction': 'desc' if order == 'newest' else 'asc'}
    if label:
        params['labels'] = label
    exhausted = True
    for issue in api.pages('issues', **params):
        if 'pull_request' in issue:
            skipped['pull_request'] += 1
            continue
        n = issue['number']
        if n in seen:
            skipped['duplicate'] += 1
            continue
        seen.add(n)
        if n in excluded or (cutoff and not is_clean_historical(issue, cutoff)):
            skipped['excluded_or_historical'] += 1
            continue
        if not (issue.get('body') or '').strip():
            skipped['empty_body'] += 1
            continue
        d = issue_doc(issue, api.comments(n), now)
        if refs_excluded(d['title'] + '\n' + d['content'], excluded):
            skipped['references_eval'] += 1
            continue
        # Preserve historical mode's original conservative whole-issue rule.
        # For current snapshots, drop the first referencing comment and all
        # subsequent comments (possible replies), preserving the earlier thread.
        first_ref = next((i for i, c in enumerate(d['comments'])
                          if refs_excluded(c['body'], excluded)), None)
        if first_ref is not None:
            if historical:
                skipped['references_eval'] += 1
                continue
            removed = d['comments'][first_ref:]
            reference_pruning.append({'issue_number': n,
                                      'removed_comment_urls': [c['url'] for c in removed],
                                      'removed_count': len(removed)})
            d['comments'] = d['comments'][:first_ref]
        if cutoff and any(not c.get('updated_at') or max(c['created_at'], c['updated_at']) >= cutoff for c in d['comments']):
            skipped['historical_comments'] += 1
            continue
        corpus.append(d)
        if len(corpus) % 25 == 0:
            print(f'Issues accepted: {len(corpus)} | cached requests={api.cache_hits} | HTTP requests={api.network_requests}', flush=True)
        if limit is not None and len(corpus) >= limit:
            exhausted = False
            break
    if not corpus:
        raise RuntimeError('No eligible issues; previous dataset left unchanged')
    if not historical:
        docs = list(fetch_docs(now, cache / 'docs'))
        corpus.extend(d for d in docs if not refs_excluded(d['content'], excluded))
        if releases is None or releases:
            seen_rel = set()
            for i, rel in enumerate(api.pages('releases')):
                if releases is not None and i >= releases:
                    break
                if rel['id'] in seen_rel:
                    continue
                seen_rel.add(rel['id'])
                body = redact(rel.get('body') or '')
                if rel.get('draft') or not body.strip() or refs_excluded(body, excluded):
                    continue
                corpus.append({'document_id': f"release-{rel['id']}", 'source_type': 'release_note',
                    'title': redact(rel.get('name') or rel['tag_name']), 'source_url': rel['html_url'], 'content': body,
                    'version': rel['tag_name'], 'published_at': rel.get('published_at'), 'retrieved_at': now})
    else:
        docs = []
    write_jsonl(DATA / 'corpus.jsonl', corpus)
    write_jsonl(DATA / 'eval_cases.jsonl', held)
    counts = dict(Counter(d['source_type'] for d in corpus))
    states = dict(Counter(d['state'] for d in corpus if d['source_type'] == 'past_issue'))
    manifest = {'repo': REPO, 'retrieved_at': now, 'completed_at': ts(),
                'mode': 'historical_issues_only' if historical else 'current_snapshot',
                'historical_cutoff': cutoff, 'excluded_issue_numbers': sorted(excluded), 'counts': counts,
                'issue_states': states, 'issue_state_filter': state, 'issue_label_filter': label, 'issue_order': order,
                'issue_pagination_exhausted': exhausted, 'skipped_issues': dict(skipped),
                'reference_filter_policy': ('whole_issue_v1' if historical else 'prune_comment_suffix_v1'),
                'reference_comment_pruning': reference_pruning,
                'reference_comments_removed': sum(x['removed_count'] for x in reference_pruning),
                'eval_cases': len(held), 'corpus_sha256': sha256(DATA / 'corpus.jsonl'),
                'eval_sha256': sha256(DATA / 'eval_cases.jsonl'), 'requested_issues': limit,
                'requested_releases': releases, 'official_docs_fetched': len(docs),
                'official_docs_expected': 0 if historical else len(DOCS),
                'cache_hits_this_run': api.cache_hits, 'network_requests_this_run': api.network_requests,
                'cache_key': key, 'limitations': ['Open/closed does not mean resolved',
                    'Manual review of reference comments required', 'Duplicate/reference filters are not exhaustive',
                    'Cache may span multiple collection times; not a point-in-time snapshot',
                    'No guarantee of complete anonymization; review before indexing',
                    'Historical mode excludes current docs/releases' if historical else 'Current snapshots may include future knowledge']}
    write_json(DATA / 'collection_manifest.json', manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--limit', type=int, default=100)
    p.add_argument('--eval-ids', type=int, nargs='+', default=DEFAULT_EVAL)
    p.add_argument('--exclude-ids', type=int, nargs='*', default=DEFAULT_EXCLUDE)
    p.add_argument('--historical', action='store_true')
    p.add_argument('--releases', type=int, default=20)
    p.add_argument('--state', choices=['all','open','closed'], default='all')
    p.add_argument('--label', help='Optional GitHub label, e.g. type:bug')
    p.add_argument('--all', action='store_true', help='Remove issue and release count limits')
    p.add_argument('--order', choices=['oldest', 'newest'], default='oldest',
                   help='Sort by issue creation date; newest recommended for initial current-version pilot')
    p.add_argument('--refresh', action='store_true', help='Archive this scope cache and fetch a new snapshot')
    a = p.parse_args()
    collect(None if a.all else a.limit, a.eval_ids, a.exclude_ids, a.historical,
            None if a.all else a.releases, a.state, a.label, a.refresh, a.order)

if __name__ == '__main__':
    main()
