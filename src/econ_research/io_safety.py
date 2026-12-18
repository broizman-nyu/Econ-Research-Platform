"""Atomic file I/O, non-destructive export path allocation, and retry helpers."""
from __future__ import annotations

import io
import os
from pathlib import Path
import re
import stat
import threading
import time
import urllib.error
import urllib.request
import uuid
import warnings
import xml.etree.ElementTree as ET
import zipfile

try:
    from defusedxml import ElementTree as DefusedET
    from defusedxml.common import DefusedXmlException
except ImportError:  # pragma: no cover - fallback when defusedxml is absent
    DefusedET = None
    DefusedXmlException = ValueError  # type: ignore[misc,assignment]

_FORBIDDEN_XML_DECL_RE = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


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


def check_env_permissions(env_file: Path | str | None) -> str | None:
    """Warn on POSIX when a credential `.env` file is readable or writable by group or others."""
    if env_file is None or os.name == "nt":
        return None
    target = Path(env_file)
    try:
        if not target.is_file():
            return None
        mode = stat.S_IMODE(target.stat().st_mode)
    except OSError:
        return None
    if mode & 0o077:
        msg = (
            f"Credential file {target.name} has permissive POSIX mode {oct(mode)}; "
            "run 'chmod 600 .env' to restrict access to the current user."
        )
        warnings.warn(msg, UserWarning, stacklevel=2)
        return msg
    return None


def validate_safe_xlsx_bytes(
    raw: bytes,
    *,
    max_compressed: int = 8_000_000,
    max_members: int = 128,
    max_member_uncompressed: int = 24_000_000,
    max_total_uncompressed: int = 48_000_000,
    max_ratio: int = 100,
) -> None:
    """Pre-flight inspect untrusted `.xlsx` bytes for zip bombs, spoofed headers, encrypted entries, and XML DTD/XXE."""
    if not isinstance(raw, (bytes, bytearray)) or not (0 < len(raw) <= max_compressed):
        raise ValueError("Workbook archive exceeds compressed size bounds.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            infos = zf.infolist()
            if not infos or len(infos) > max_members:
                raise ValueError("Workbook archive member count out of bounds.")
            names = {info.filename for info in infos}
            if "[Content_Types].xml" not in names:
                raise ValueError("Workbook archive is missing [Content_Types].xml.")

            declared_total = 0
            actual_total = 0
            for info in infos:
                if info.flag_bits & 0x1:
                    raise ValueError("Encrypted workbook members are unsupported.")
                fname = info.filename
                if fname.startswith(("/", "\\")) or ".." in Path(fname).parts:
                    raise ValueError("Unsafe workbook member path.")
                if info.file_size < 0 or info.file_size > max_member_uncompressed:
                    raise ValueError("Workbook member exceeds uncompressed size limit.")
                declared_total += info.file_size
                if declared_total > max_total_uncompressed:
                    raise ValueError("Workbook exceeds total uncompressed size limit.")
                if info.file_size > 65_536:
                    if info.compress_size <= 0 and info.compress_type != zipfile.ZIP_STORED:
                        raise ValueError("Workbook member has invalid compressed size header.")
                    if info.compress_size > 0 and (info.file_size / info.compress_size) > max_ratio:
                        raise ValueError("Workbook member exceeds safe decompression ratio.")

                # Stream-read actual decompressed bytes to defeat spoofed central-directory file_size headers
                chunks: list[bytes] = []
                member_read = 0
                with zf.open(info, "r") as member_stream:
                    while True:
                        chunk = member_stream.read(65_536)
                        if not chunk:
                            break
                        member_read += len(chunk)
                        actual_total += len(chunk)
                        if member_read > max_member_uncompressed or actual_total > max_total_uncompressed:
                            raise ValueError("Workbook decompressed stream exceeds size limit.")
                        if member_read > 65_536 and info.compress_size > 0 and (member_read / info.compress_size) > max_ratio:
                            raise ValueError("Workbook decompressed stream exceeds safe compression ratio.")
                        chunks.append(chunk)

                data = b"".join(chunks)
                lower = fname.lower()
                is_xml = (
                    lower.endswith((".xml", ".rels"))
                    or data.lstrip().startswith((b"<?xml", b"\xff\xfe<\x00?\x00x\x00m\x00l\x00", b"\xfe\xff\x00<\x00?\x00x\x00m\x00l"))
                )
                if is_xml and data:
                    if _FORBIDDEN_XML_DECL_RE.search(data) or _FORBIDDEN_XML_DECL_RE.search(data.replace(b"\x00", b"")):
                        raise ValueError("XML DTD and entity declarations are forbidden in workbook archives.")
                    if DefusedET is not None:
                        DefusedET.fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
                    else:
                        ET.fromstring(data)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ET.ParseError, DefusedXmlException, OSError, EOFError) as exc:
        raise ValueError("Invalid or unsafe XLSX workbook archive.") from exc
