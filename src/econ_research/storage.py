"""Portable, content-addressed snapshot bundles. Replay has no client or network dependency."""
from __future__ import annotations

import json
from pathlib import Path

from .fred import ResearchError, canonical, digest, immutable_write
from .normalize import normalize


def save_snapshot(payload: dict, folder: Path) -> tuple[Path, dict]:
    normalized = normalize(payload)
    bundle = {**payload, 'normalized_sha256': digest(canonical(normalized))}
    snapshot_id = digest(canonical(bundle))
    path = folder / f'{snapshot_id}.json'
    immutable_write(path, canonical({'snapshot_id': snapshot_id, 'payload': bundle}))
    return path, normalized


def replay(path: Path) -> tuple[str, dict, dict]:
    try:
        bundle = json.loads(path.read_bytes())
        payload = bundle['payload']
        snapshot_id = bundle['snapshot_id']
        if digest(canonical(payload)) != snapshot_id:
            raise ResearchError('Snapshot content hash mismatch')
        normalized = normalize(payload)
        if digest(canonical(normalized)) != payload['normalized_sha256']:
            raise ResearchError('Replay differs from saved normalization; code/method change requires explicit migration')
        return snapshot_id, payload, normalized
    except (OSError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, ResearchError):
            raise
        raise ResearchError('Cannot load or validate snapshot') from None
