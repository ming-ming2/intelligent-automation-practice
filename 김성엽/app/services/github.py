"""Read-only GitHub API with optional durable, sanitized request cache."""
import hashlib
import json
import time
from pathlib import Path
from itertools import count
from urllib.parse import urlsplit, parse_qsl
import re
import requests
from app.config import REPO, settings
from app.io import write_json
from app.privacy import redact


def minimal_row(row):
    """Preserve only fields consumed by the collector; no author account identifiers."""
    keys = ('id','number','html_url','title','body','state','state_reason','created_at',
            'updated_at','closed_at','comments','author_association','tag_name','name',
            'published_at','prerelease','draft')
    result = {k: redact(row[k]) if isinstance(row[k], str) else row[k] for k in keys if k in row}
    if 'labels' in row:
        result['labels'] = [{'name': redact(x['name'])} for x in row['labels'] if isinstance(x,dict) and 'name' in x]
    if 'user' in row:
        result['user'] = {'type': (row['user'] or {}).get('type')}
    if 'pull_request' in row:
        result['pull_request'] = True
    if 'performed_via_github_app' in row:
        result['performed_via_github_app'] = bool(row['performed_via_github_app'])
    return result


class GitHub:
    def __init__(self, token: str = settings.github_token, cache_dir=None):
        self.session = requests.Session()
        self.session.headers.update({'Accept': 'application/vnd.github+json', 'User-Agent': 'TechResolve-course-project'})
        if token:
            self.session.headers['Authorization'] = f'Bearer {token}'
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.cache_hits = self.network_requests = 0

    def get(self, path, params=None, *, with_link=False):
        # New issue-list entries include pagination metadata. Keep legacy keys
        # unchanged for issue details, comments, and releases.
        identity = [REPO, path, params or {}]
        if with_link:
            identity.append('link-v1')
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        cache = self.cache_dir / (key + '.json') if self.cache_dir else None
        if cache and cache.exists():
            data = json.loads(cache.read_text(encoding='utf-8'))
            self.cache_hits += 1
            return data
        for attempt in range(4):
            self.network_requests += 1
            try:
                r = self.session.get(f'https://api.github.com/repos/{REPO}/{path.lstrip("/")}', params=params, timeout=40)
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
                continue
            if r.status_code in (403, 429):
                remaining = r.headers.get('X-RateLimit-Remaining')
                retry = r.headers.get('Retry-After')
                reset = r.headers.get('X-RateLimit-Reset')
                secondary = 'secondary rate limit' in r.text.lower() or 'abuse' in r.text.lower()
                if r.status_code == 403 and remaining != '0' and retry is None and not secondary:
                    r.raise_for_status()
                delays = [60 * (2 ** attempt)] if retry is None and remaining != '0' else []
                if retry is not None:
                    delays.append(float(retry) if retry.isdigit() else 60)
                if remaining == '0':
                    delays.append(max(1, float(reset) - time.time() + 2) if reset and reset.isdigit() else 60)
                delay = max(delays or [60])
                if attempt == 3 or delay > 90:
                    raise RuntimeError(f'GitHub rate limited. Retry after {delay:.0f} seconds; rerun the same command to reuse saved responses. Reset={reset}')
                time.sleep(delay)
                continue
            if r.status_code in (500, 502, 503, 504) and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            data = r.json()
            if cache is not None:
                data = [minimal_row(x) for x in data] if isinstance(data,list) else minimal_row(data)
            if with_link:
                links = requests.utils.parse_header_links(r.headers.get('Link', ''))
                next_urls = [x.get('url') for x in links if 'next' in x.get('rel', '').split()]
                if len(next_urls) > 1:
                    raise RuntimeError('Multiple next links in GitHub response')
                data = {'rows': data, 'next': next_urls[0] if next_urls else None}
            if cache is not None:
                write_json(cache, data)
            return data
        raise RuntimeError('Retry limit reached')

    def _issue_pages(self, path, max_pages, params):
        # Omit page=1: GitHub can then return cursor-based next links.
        # Follow the server's opaque cursor instead of manufacturing one.
        base = {**params, 'per_page': 100}
        if any(k in base for k in ('page', 'after', 'before')):
            raise ValueError('Issue pagination manages page/after/before itself')
        current = base.copy()
        visited = set()
        for page in count(1):
            if max_pages is not None and page > max_pages:
                raise RuntimeError(f'Pagination limit reached: {path}')
            marker = json.dumps(current, sort_keys=True)
            if marker in visited:
                raise RuntimeError('Repeated GitHub pagination cursor')
            visited.add(marker)
            result = self.get(path, current, with_link=True)
            if not isinstance(result, dict) or not isinstance(result.get('rows'), list) or 'next' not in result:
                raise RuntimeError('Invalid cached GitHub pagination response')
            yield from result['rows']
            url = result['next']
            if url is None:
                return
            parsed = urlsplit(url)
            # GitHub often uses /repositories/<id>/issues in its Link header.
            # Only use its query parameters; keep the configured repo endpoint.
            if (parsed.scheme != 'https' or parsed.netloc != 'api.github.com'
                    or not (parsed.path == f'/repos/{REPO}/issues'
                            or re.fullmatch(r'/repositories/\d+/issues', parsed.path))):
                raise RuntimeError('Unexpected GitHub issue pagination link')
            pairs = parse_qsl(parsed.query, keep_blank_values=True)
            next_params = dict(pairs)
            if len(pairs) != len(next_params) or not any(k in next_params for k in ('after', 'before', 'page')):
                raise RuntimeError('Invalid GitHub pagination parameters')
            if any(k in next_params and str(next_params[k]) != str(v) for k, v in base.items()):
                raise RuntimeError('GitHub pagination link changed collection filters')
            current = {**base, **next_params}
            # Keep original parameter types stable for deterministic cache keys.
            current.update(base)

    def pages(self, path, *, max_pages=None, **params):
        if path.strip('/') == 'issues':
            yield from self._issue_pages(path, max_pages, params)
            return
        for page in count(1):
            if max_pages is not None and page > max_pages:
                raise RuntimeError(f'Pagination limit reached: {path}')
            rows = self.get(path, {**params, 'per_page': 100, 'page': page})
            if not isinstance(rows, list):
                raise RuntimeError('Expected GitHub list response')
            yield from rows
            if len(rows) < 100:
                return

    def issue(self, number):
        issue = self.get(f'issues/{int(number)}')
        if 'pull_request' in issue:
            raise ValueError('PR is not an issue')
        return issue

    def comments(self, number):
        rows = self.pages(f'issues/{int(number)}/comments')
        seen = set()
        result = []
        for row in rows:
            if row['id'] not in seen:
                seen.add(row['id'])
                result.append(row)
        return result
