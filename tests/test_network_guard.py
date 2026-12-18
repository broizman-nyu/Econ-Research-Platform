"""Subprocess tests for zero-network, zero-credential offline snapshot replay."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from econ_research.pipeline import fixture_payload
from econ_research.storage import save_snapshot


class OfflineGuardTests(unittest.TestCase):
    def test_guarded_replay_including_xlsx_export(self):
        with tempfile.TemporaryDirectory(prefix="econ-guard-test-") as tmp:
            root = Path(tmp)
            payload = fixture_payload(ROOT / "tests/fixtures/gdpc1_synthetic.json", root / "data")
            snapshot, _ = save_snapshot(payload, root / "snapshots")
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/replay_offline.py"),
                    str(snapshot),
                    "--output",
                    str(root / "output"),
                    "--evidence",
                    str(root / "evidence.json"),
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            evidence = json.loads((root / "evidence.json").read_bytes())
            self.assertEqual(evidence["status"], "PASS")
            self.assertTrue(evidence["python_canary_blocked"])
            self.assertEqual(evidence["python_replay_network_attempts"], [])
            self.assertTrue((root / "output/GDPC1.xlsx").is_file())


if __name__ == "__main__":
    unittest.main()
