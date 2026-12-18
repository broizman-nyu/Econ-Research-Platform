"""Offline snapshot replay under process-level Python network and credential audit guards."""
from __future__ import annotations

import sys

_SCRIPT_DIR = __file__.replace("\\", "/").rsplit("/", 1)[0].lower()
sys.path[:] = [
    entry for entry in sys.path
    if entry and entry.replace("\\", "/").rstrip("/").lower() != _SCRIPT_DIR
]

import argparse
import json
import os
from pathlib import Path
import socket

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def is_forbidden_credential_path(target) -> bool:
    """Return True if `target` (str, bytes, or os.PathLike) refers to any `.env*` secret file."""
    try:
        filename = os.fsdecode(os.fspath(target))
    except TypeError:
        return False
    for candidate in (Path(filename),):
        name = candidate.name.lower()
        if name != ".env.example" and (name == ".env" or name.startswith(".env")):
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Path to portable snapshot.json")
    parser.add_argument("--output", type=Path, required=True, help="New destination directory")
    parser.add_argument("--evidence", type=Path, required=True, help="Output JSON verification report")
    parser.add_argument("--csv-only", action="store_true", help="Skip .xlsx workbook generation")
    args = parser.parse_args()

    network_attempts: list[str] = []
    credential_attempts: list[str] = []

    def audit(event: str, arguments):
        if event.startswith("socket."):
            network_attempts.append(event)
            raise PermissionError("Network access forbidden during offline replay")
        if event == "open" and arguments and is_forbidden_credential_path(arguments[0]):
            credential_attempts.append(os.fsdecode(os.fspath(arguments[0])))
            raise PermissionError("Credential-file access forbidden during offline replay")

    sys.addaudithook(audit)

    # Canary 1: Verify socket connections are blocked
    try:
        socket.create_connection(("127.0.0.1", 9), timeout=1)
    except PermissionError:
        python_canary = bool(network_attempts)
    else:
        raise RuntimeError("Python network guard canary did not block")

    # Canary 2: Verify Path('.env') opens are blocked (preventing os.PathLike bypass)
    try:
        Path(".env").open("rb")
    except PermissionError:
        path_env_canary = bool(credential_attempts)
    else:
        raise RuntimeError("Python Path('.env') credential guard canary did not block")

    network_attempts.clear()
    credential_attempts.clear()
    for key in ("FRED_API_KEY", "BLS_API_KEY", "BEA_API_KEY", "CENSUS_API_KEY"):
        os.environ.pop(key, None)

    from econ_research.pipeline import main as pipeline_main

    command = ["replay", str(args.snapshot), "--output", str(args.output)]
    if args.csv_only:
        command.append("--csv-only")
    result = pipeline_main(command)

    passed = result == 0 and not network_attempts and not credential_attempts
    evidence = {
        "status": "PASS" if passed else "FAIL",
        "scope": "Python sys.addaudithook socket/DNS and str/bytes/PathLike .env read guard over pure-Python replay and openpyxl export",
        "python_canary_blocked": python_canary,
        "path_env_canary_blocked": path_env_canary,
        "python_replay_network_attempts": network_attempts,
        "python_replay_credential_attempts": credential_attempts,
        "credential_environment_removed": True,
        "project_env_file_read_forbidden": True,
        "pipeline_exit_code": result,
        "snapshot": str(args.snapshot),
        "output": str(args.output),
    }
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    args.evidence.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    return 0 if evidence["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
