"""Series-bound FRED v1 client. Credentials exist only in the HTTPS transport request."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

API = 'https://api.stlouisfed.org/fred/'
SOURCE = 'https://fred.stlouisfed.org/series/GDPC1'
ENDPOINTS = {'series', 'series/vintagedates', 'series/observations'}


class ResearchError(ValueError):
    """Safe, actionable failure; never include credential-bearing requests or response bodies."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False).encode('utf-8')


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def iso_date(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ResearchError('Expected ISO date YYYY-MM-DD')
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ResearchError('Invalid calendar date') from None
    return value


def load_key(env_file: Path | None = None) -> str:
    """Environment wins; optional explicit .env reads only FRED_API_KEY, without shell evaluation."""
    key = os.environ.get('FRED_API_KEY', '').strip()
    if not key and env_file is not None:
        from .io_safety import check_env_permissions
        check_env_permissions(env_file)
        try:
            lines = env_file.read_text(encoding='utf-8-sig').splitlines()
        except OSError:
            raise ResearchError('Cannot read --env-file') from None
        matches = [line.split('=', 1)[1].strip().strip('\"\'') for line in lines
                   if line.strip().startswith('FRED_API_KEY=')]
        if len(matches) > 1:
            raise ResearchError('Duplicate FRED_API_KEY entries in --env-file')
        key = matches[0] if matches else ''
    if not key:
        raise ResearchError('FRED_API_KEY is missing. Set it in your environment or use --env-file .env.')
    if not re.fullmatch('[a-z0-9]{32}', key):
        raise ResearchError('FRED_API_KEY must be 32 lowercase alphanumeric characters')
    return key


def decode_response(entry: dict) -> dict:
    try:
        raw = base64.b64decode(entry['body_base64'], validate=True)
        if digest(raw) != entry['sha256']:
            raise ResearchError('Raw response content hash mismatch')
        value = json.loads(raw)
        stamp = datetime.fromisoformat(entry['retrieved_at'])
        if stamp.tzinfo is None:
            raise ResearchError('Retrieval timestamp must include timezone')
        request = entry['request']
        if request['endpoint'] not in ENDPOINTS or not re.fullmatch(r'[A-Z0-9_]{1,80}', request['parameters']['series_id']):
            raise ResearchError('Unsupported endpoint or invalid series identifier')
        if request.get('base_url') != API:
            raise ResearchError('Saved request is not from the official FRED API')
        if 'api_key' in canonical(request).decode().lower():
            raise ResearchError('Saved request contains a credential field')
        if not isinstance(value, dict) or 'error_code' in value:
            raise ResearchError('Provider returned an error or malformed JSON object')
        return value
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, ResearchError):
            raise
        raise ResearchError('Invalid saved response envelope or JSON') from None


def immutable_write(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open('xb') as file:
            file.write(body)
    except FileExistsError:
        if path.read_bytes() != body:
            raise ResearchError('Refusing to overwrite different immutable content') from None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ResearchError('Unexpected API redirect refused')


class FredClient:
    def __init__(self, key: str, data_dir: Path, *, max_age: int = 0, force_refresh: bool = False,
                 transport=None, sleeper=time.sleep, series_id: str = 'GDPC1'):
        if not re.fullmatch('[a-z0-9]{32}', key):
            raise ResearchError('Invalid FRED_API_KEY format')
        if max_age < 0:
            raise ResearchError('Cache age must be nonnegative')
        if not re.fullmatch(r'[A-Z0-9_]{1,80}', series_id):
            raise ResearchError('Invalid series identifier')
        self.series_id = series_id
        self._key = key
        self.data_dir = data_dir
        self.max_age = max_age
        self.force_refresh = force_refresh
        self.transport = transport or self._http
        self.sleeper = sleeper

    def _http(self, endpoint: str, parameters: dict) -> bytes:
        # FRED v1 requires api_key in its query. Never persist/log this URL or exception text.
        url = API + endpoint + '?' + urllib.parse.urlencode({**parameters, 'api_key': self._key})
        opener = urllib.request.build_opener(NoRedirect())
        for attempt in range(3):
            try:
                request = urllib.request.Request(url, headers={'Accept': 'application/json',
                                                             'User-Agent': 'econ-research-platform/0.1'})
                with opener.open(request, timeout=30) as response:
                    return response.read()
            except urllib.error.HTTPError as exc:
                retry = exc.code == 429 or 500 <= exc.code < 600
                wait = exc.headers.get('Retry-After', '') if exc.headers else ''
                code = exc.code
                exc.close()
                if not retry or attempt == 2:
                    raise ResearchError(f'FRED HTTP {code}; request/body omitted to protect credentials') from None
                self.sleeper(min(30, int(wait)) if wait.isdigit() else 2 ** attempt)
            except (urllib.error.URLError, TimeoutError, OSError):
                if attempt == 2:
                    raise ResearchError('FRED network request failed after three bounded attempts') from None
                self.sleeper(2 ** attempt)
        raise ResearchError('FRED request failed')

    def request(self, endpoint: str, parameters: dict) -> dict:
        if endpoint not in ENDPOINTS or 'api_key' in parameters:
            raise ResearchError('Unsupported request')
        params = {'series_id': self.series_id, 'file_type': 'json', **parameters}
        if params['series_id'] != self.series_id:
            raise ResearchError('Request series differs from configured client')
        request = {'endpoint': endpoint, 'base_url': API, 'parameters': params}
        cache = self.data_dir / 'cache' / (digest(canonical(request)) + '.json')
        cache_status = 'miss'
        if cache.exists():
            try:
                entry = json.loads(cache.read_bytes())
                decode_response(entry)
                if entry['request'] != request:
                    raise ResearchError('Cache request mismatch')
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(entry['retrieved_at'])).total_seconds()
                if not self.force_refresh and self.max_age > 0 and 0 <= age <= self.max_age:
                    return {**entry, 'cache_status': 'fresh cache', 'cache_age_seconds': age}
                cache_status = 'force refresh' if self.force_refresh else 'stale or reuse disabled'
            except (ValueError, KeyError, TypeError):
                raise ResearchError('Cache integrity failed; remove the corrupt cache entry explicitly') from None
        try:
            body = self.transport(endpoint, params)
        except ResearchError:
            raise
        except Exception:
            raise ResearchError('Transport failed; details omitted to protect credentials') from None
        if self._key.encode() in body or b'api_key' in body.lower():
            raise ResearchError('Response echoed credential information; not saved')
        entry = {'request': request, 'retrieved_at': utc_now(), 'sha256': digest(body),
                 'body_base64': base64.b64encode(body).decode('ascii')}
        decode_response(entry)
        immutable_write(self.data_dir / 'raw' / (entry['sha256'] + '.json'), body)
        immutable_write(self.data_dir / 'raw' / (digest(canonical(entry)) + '.request.json'), canonical(entry))
        cache.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache.with_suffix('.tmp')
        temporary.write_bytes(canonical(entry))
        temporary.replace(cache)
        return {**entry, 'cache_status': cache_status, 'cache_age_seconds': 0}

    def pages(self, endpoint: str, parameters: dict, field: str) -> list[dict]:
        entries, offset, total = [], 0, None
        while True:
            entry = self.request(endpoint, {**parameters, 'limit': 10000, 'offset': offset, 'sort_order': 'asc'})
            obj = decode_response(entry)
            count = obj.get('count')
            rows = obj.get(field)
            if type(count) is not int or count < 0 or not isinstance(rows, list) or obj.get('offset') != offset:
                raise ResearchError('Malformed paginated response')
            if total is not None and total != count:
                raise ResearchError('Provider count changed during pagination; rerun with force refresh')
            total = count
            entries.append(entry)
            offset += len(rows)
            if offset == total:
                return entries
            if not rows or offset > total or len(entries) >= 1000:
                raise ResearchError('Incomplete or inconsistent pagination')


def choose_vintages(available: list[str], selection: str, as_of: str) -> list[str]:
    iso_date(as_of)
    if not available or available != sorted(set(available)):
        raise ResearchError('Vintage dates must be nonempty, unique and ascending')
    for vintage in available:
        iso_date(vintage)
        if vintage > as_of:
            raise ResearchError('Vintage list exceeds requested as-of date')
    chosen = []
    for token in selection.split(','):
        token = token.strip()
        if token == 'latest':
            chosen.append(available[-1])
        elif token == 'previous':
            if len(available) < 2:
                raise ResearchError('No previous vintage available')
            chosen.append(available[-2])
        elif iso_date(token) in available:
            chosen.append(token)
        else:
            raise ResearchError('Requested vintage is not available within as-of bound')
    if len(set(chosen)) != len(chosen):
        raise ResearchError('Duplicate vintage selection')
    return sorted(chosen)
