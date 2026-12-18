"""CLI entry point for FRED and ALFRED real-time vintage series retrieval and replay."""
from __future__ import annotations

import sys

_SCRIPT_DIR = __file__.replace("\\", "/").rsplit("/", 1)[0].lower()
sys.path[:] = [
    entry for entry in sys.path
    if entry and entry.replace("\\", "/").rstrip("/").lower() != _SCRIPT_DIR
]

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from econ_research.pipeline import main

if __name__ == "__main__":
    raise SystemExit(main())
