"""Launch the local U.S. Macroeconomic Research Platform HTTP server."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from econ_research.local_app import main

if __name__ == "__main__":
    raise SystemExit(main())
