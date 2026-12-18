"""Atomic file I/O, non-destructive export path allocation, and retry helpers."""
from __future__ import annotations

import os
from pathlib import Path
import threading
import time
import urllib.error
import urllib.request
import uuid


def atomic_write_bytes(path: Path, payload: bytes) -> Path:
    """Write bytes atomically via a unique sibling temporary file and os.replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    token = f'.{target.name}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp'
    temp = target.with_name(token)
    try:
        with temp.open('wb') as handle:
            handle.write(payload)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(temp, target)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    return target


def atomic_write_text(path: Path, text: str, encoding: str = 'utf-8') -> Path:
    """Write text atomically without partial-write corruption."""
    return atomic_write_bytes(path, text.encode(encoding))


def unique_path(path: Path) -> Path:
    """Return a non-existing path by suffixing -v2, -v3, ... if target already exists."""
    target = Path(path)
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    index = 2
    while True:
        candidate = target.with_name(f'{stem}-v{index}{suffix}')
        if not candidate.exists():
            return candidate
        index += 1


def fetch_with_retry(request_or_url, *, timeout: float = 30.0, retries: int = 2,
                     backoff: float = 0.75, headers: dict | None = None,
                     opener=None) -> bytes:
    """Execute HTTP GET with explicit timeout and bounded transient error retries."""
    if isinstance(request_or_url, urllib.request.Request):
        req = request_or_url
    else:
        req = urllib.request.Request(request_or_url, headers=headers or {})
    open_fn = opener.open if opener is not None else urllib.request.urlopen
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with open_fn(req, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code not in (429, 500, 502, 503, 504) or attempt >= retries:
                raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt >= retries:
                raise
        time.sleep(backoff * (attempt + 1))
    assert last_error is not None
    raise last_error
