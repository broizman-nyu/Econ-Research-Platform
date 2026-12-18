"""Scan tracked files and workspace artifacts to ensure zero API credentials are leaked.

Never prints secret values or matching file contents to stdout/stderr.
"""
from __future__ import annotations

import sys

_SCRIPT_DIR = __file__.replace("\\", "/").rsplit("/", 1)[0].lower()
sys.path[:] = [
    entry for entry in sys.path
    if entry and entry.replace("\\", "/").rstrip("/").lower() != _SCRIPT_DIR
]

import argparse
import base64
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from econ_research.fred import load_key, utc_now


def _resolve_git() -> str:
    found = shutil.which("git")
    if found:
        return found
    fallback = Path.home() / ".cache/econ-project-tools/mingit/cmd/git.exe"
    if fallback.is_file():
        return str(fallback)
    raise RuntimeError("Git executable not found on PATH.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env", help="Path to local .env file")
    parser.add_argument("--evidence", type=Path, help="Optional JSON report output path")
    parser.add_argument("--provider", choices=["FRED", "BEA", "CENSUS"], default="FRED")
    args = parser.parse_args()

    if args.provider == "CENSUS":
        from econ_research.census import load_key as key_loader
    elif args.provider == "BEA":
        from econ_research.bea import load_key as key_loader
    else:
        key_loader = load_key

    key = key_loader(args.env_file).encode()

    def matches(raw: bytes) -> bool:
        if key.lower() in raw.lower():
            return True
        if raw.lstrip().startswith(b"{"):
            try:
                def walk(node) -> bool:
                    if isinstance(node, dict):
                        return any(
                            (k == "body_base64" and isinstance(v, str) and key.lower() in base64.b64decode(v).lower())
                            or walk(v)
                            for k, v in node.items()
                        )
                    if isinstance(node, list):
                        return any(walk(v) for v in node)
                    return False

                return walk(json.loads(raw))
            except (ValueError, TypeError):
                pass
        return False

    git = _resolve_git()
    base = [git, "-c", f"safe.directory={ROOT.as_posix()}", "-C", str(ROOT)]
    names = [n for n in subprocess.check_output([*base, "ls-files", "-z"]).decode("utf-8").split("\0") if n]

    failures = 0
    members = 0
    checked_working = 0

    # Check every Git-tracked file both in index and on disk
    for rel_name in names:
        failures += int(matches(subprocess.check_output([*base, "show", ":" + rel_name])))
        disk_path = ROOT / rel_name
        if disk_path.is_file():
            raw = disk_path.read_bytes()
            checked_working += 1
            failures += int(matches(raw))
            if disk_path.suffix == ".xlsx":
                with zipfile.ZipFile(disk_path) as archive:
                    for member in archive.namelist():
                        failures += int(matches(archive.read(member)))
                        members += 1

    ignored = subprocess.run([*base, "check-ignore", "-q", "--", ".env"]).returncode == 0
    untracked = ".env" not in names

    result = {
        "status": "PASS" if failures == 0 and ignored and untracked else "FAIL",
        "checked_at": utc_now(),
        "tracked_files_checked": checked_working,
        "indexed_blobs_checked": len(names),
        "workbook_xml_members_checked": members,
        "credential_matches": failures,
        "env_gitignored": ignored,
        "env_untracked": untracked,
        "provider": args.provider,
    }
    if args.evidence:
        args.evidence.parent.mkdir(parents=True, exist_ok=True)
        args.evidence.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
