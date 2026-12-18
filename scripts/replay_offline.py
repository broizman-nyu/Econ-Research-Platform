"""Offline snapshot replay under process-level Python network and credential audit guards."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Path to portable snapshot.json")
    parser.add_argument("--output", type=Path, required=True, help="New destination directory")
    parser.add_argument("--evidence", type=Path, required=True, help="Output JSON verification report")
    parser.add_argument("--csv-only", action="store_true", help="Skip .xlsx workbook generation")
    args = parser.parse_args()

    attempts: list[str] = []

    def audit(event: str, arguments):
        if event.startswith("socket."):
            attempts.append(event)
            raise PermissionError("Network access forbidden during offline replay")
        if event == "open" and isinstance(arguments[0], (str, bytes)):
            filename = os.fsdecode(arguments[0])
            if Path(filename).name.lower() == ".env":
                raise PermissionError("Credential-file access forbidden during offline replay")

    sys.addaudithook(audit)
    try:
        socket.create_connection(("127.0.0.1", 9), timeout=1)
    except PermissionError:
        python_canary = bool(attempts)
    else:
        raise RuntimeError("Python network guard canary did not block")

    attempts.clear()
    for key in ("FRED_API_KEY", "BLS_API_KEY", "BEA_API_KEY", "CENSUS_API_KEY"):
        os.environ.pop(key, None)

    from econ_research.pipeline import main as pipeline_main

    command = ["replay", str(args.snapshot), "--output", str(args.output)]
    if args.csv_only:
        command.append("--csv-only")
    result = pipeline_main(command)

    evidence = {
        "status": "PASS" if result == 0 and not attempts else "FAIL",
        "scope": "Python sys.addaudithook socket/DNS and .env read guard over pure-Python replay and openpyxl export",
        "python_canary_blocked": python_canary,
        "python_replay_network_attempts": attempts,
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
