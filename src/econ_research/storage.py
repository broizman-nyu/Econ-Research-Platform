"""Portable, content-addressed snapshot bundles. Replay has no client or network dependency."""
from __future__ import annotations

import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from .fred import ResearchError, canonical, digest, immutable_write
from .io_safety import DefusedXmlException
from .normalize import normalize


def save_snapshot(payload: dict, folder: Path) -> tuple[Path, dict]:
    normalized = normalize(payload)
    snapshot_id, bundle = portable_bundle(payload, normalized)
    path = folder / f'{snapshot_id}.json'
    immutable_write(path, canonical(bundle))
    return path, normalized


def portable_bundle(payload: dict, normalized: dict) -> tuple[str, dict]:
    """Create portable evidence from validated native or selected observations."""
    frozen = {**payload, 'normalized_sha256': digest(canonical(normalized))}
    snapshot_id = digest(canonical(frozen))
    return snapshot_id, {'snapshot_id': snapshot_id, 'payload': frozen}


def _replay_normalized(payload: dict) -> dict:
    """Reproduce two legacy display labels. Both bundle and normalized hashes remain mandatory."""
    if (payload.get("schema_version") == 8 and
            payload["profile"].get("source_agency") == "Federal Reserve Bank of New York"):
        from .nyfed import PROFILES
        profile = payload["profile"]
        agency = PROFILES[payload["series_id"]]["source_agency"]
        normalized = normalize({**payload, "profile": {**profile, "source_agency": agency}})
        normalized["metadata"]["snapshot"]["source_agency"] = profile["source_agency"]
        return normalized
    normalized = normalize(payload)
    if (payload.get("series_id") == "A008RL1Q225SBEA"
            and digest(canonical(normalized)) != payload["normalized_sha256"]):
        for meta in normalized["metadata"].values():
            meta["display_name"] = "Real nonresidential investment growth: all nonresidential fixed investment"
            meta["definition"] = meta["definition"].replace("in real nonresidential", "in real all nonresidential")
    return normalized


def replay(path: Path) -> tuple[str, dict, dict]:
    try:
        if path.stat().st_size > 24_000_000:
            raise ResearchError('Snapshot file exceeds maximum supported size')
        bundle = json.loads(path.read_bytes())
        payload = bundle['payload']
        snapshot_id = bundle['snapshot_id']
        if digest(canonical(payload)) != snapshot_id:
            raise ResearchError('Snapshot content hash mismatch')
        normalized = _replay_normalized(payload)
        if digest(canonical(normalized)) != payload['normalized_sha256']:
            raise ResearchError('Replay differs from saved normalization; code/method change requires explicit migration')
        return snapshot_id, payload, normalized
    except (
        OSError,
        KeyError,
        TypeError,
        AttributeError,
        ValueError,
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        ET.ParseError,
        DefusedXmlException,
    ) as exc:
        if isinstance(exc, ResearchError):
            raise
        raise ResearchError('Cannot load or validate snapshot') from None
