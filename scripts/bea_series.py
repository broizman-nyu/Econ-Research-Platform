"""CLI entry point for direct U.S. Bureau of Economic Analysis (BEA NIPA) series retrieval."""
from __future__ import annotations

import sys

_SCRIPT_DIR = __file__.replace("\\", "/").rsplit("/", 1)[0].lower()
sys.path[:] = [
    entry for entry in sys.path
    if entry and entry.replace("\\", "/").rstrip("/").lower() != _SCRIPT_DIR
]

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from econ_research.bea import PROFILES
from econ_research.fred import ResearchError
from econ_research.local_app import ResearchApp


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series-id", required=True, choices=sorted(PROFILES), help="Supported BEA series ID")
    parser.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", required=True, help="End date (YYYY-MM-DD)")
    parser.add_argument("--frequency", choices=["M", "Q", "A"], help="Optional native BEA NIPA frequency")
    args = parser.parse_args()

    app = ResearchApp()
    try:
        req = dict(
            series_id=args.series_id,
            start=args.start,
            end=args.end,
            mode="fresh",
            vintage="snapshot",
            calculation="level",
        )
        if args.frequency:
            req["source_frequency"] = args.frequency
        result = app.analyze(req)
        print(
            json.dumps(
                dict(
                    status="PASS",
                    series_id=result["series_id"],
                    output=result["details"]["output_folder"],
                    observations=len(result["rows"]),
                    retrieved_at=result["retrieved_at"],
                ),
                indent=2,
            )
        )
        return 0
    except ResearchError as exc:
        print(json.dumps(dict(status="FAIL", message=str(exc)), indent=2), file=sys.stderr)
        return 1
    finally:
        app.executor.shutdown(wait=True)


if __name__ == "__main__":
    raise SystemExit(main())
