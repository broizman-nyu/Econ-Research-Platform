"""CLI entry point for FRED and ALFRED real-time vintage series retrieval and replay."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from econ_research.pipeline import main

if __name__ == "__main__":
    raise SystemExit(main())
