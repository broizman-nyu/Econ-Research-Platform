"""Regression suite for economic math primitives, atomic I/O, pure-Python Excel exports, and catalog performance."""
from __future__ import annotations

from datetime import date
import io
from pathlib import Path
import sys
import tempfile
import time
import unittest

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from econ_research import econ_math, excel_export, io_safety, outputs, revisions  # noqa: E402
from econ_research.fred import ResearchError  # noqa: E402
from econ_research.local_app import ResearchApp  # noqa: E402
from econ_research.pipeline import fixture_payload  # noqa: E402
from econ_research.saved_pair import scatter_for_pair  # noqa: E402
from econ_research.storage import save_snapshot  # noqa: E402
from econ_research.workbook_verify import verify_series_export  # noqa: E402


class EconomicMathTests(unittest.TestCase):
    def test_growth_and_annualization_manual_benchmarks(self):
        self.assertAlmostEqual(econ_math.pct_change(105.0, 100.0), 5.0, places=10)
        self.assertAlmostEqual(econ_math.pct_change(101.0, 100.0, exponent=4.0), 4.060401, places=6)
        self.assertIsNone(econ_math.pct_change(105.0, 0.0))
        self.assertIsNone(econ_math.pct_change(105.0, -50.0))
        self.assertIsNone(econ_math.pct_change(-5.0, 100.0, exponent=4.0))
        self.assertIsNone(econ_math.pct_change(-5.0, 100.0, allow_negative_current=False))
        self.assertAlmostEqual(econ_math.pct_change(0.0, 100.0, allow_zero_current=True), -100.0, places=10)

    def test_spreads_indexing_cagr_and_compounding(self):
        self.assertAlmostEqual(econ_math.pp_change(4.25, 3.75), 0.50, places=10)
        self.assertAlmostEqual(econ_math.bp_change(4.25, 3.75), 50.0, places=10)
        self.assertAlmostEqual(econ_math.index_value(115.0, 100.0), 115.0, places=10)
        self.assertIsNone(econ_math.index_value(115.0, 0.0))
        self.assertIsNone(econ_math.index_value(-10.0, 100.0, allow_negative_current=False))
        self.assertAlmostEqual(econ_math.cumulative_pct(-20.0, 100.0, allow_negative_current=True), -120.0, places=10)
        self.assertAlmostEqual(econ_math.cagr_pct(121.0, 100.0, 2.0), 10.0, places=10)
        self.assertIsNone(econ_math.cagr_pct(121.0, 100.0, 0.5))
        self.assertAlmostEqual(econ_math.cagr_pct(121.0, 100.0, 0.5, min_years=0.0), 46.41, places=2)
        self.assertIsNone(econ_math.cagr_pct(-10.0, 100.0, 3.0))
        self.assertAlmostEqual(econ_math.compound_rates([10.0, -10.0]), -1.0, places=10)
        self.assertEqual([round(x, 6) for x in econ_math.compound_path([10.0, 10.0])], [10.0, 21.0])
        self.assertIsNone(econ_math.compound_rates([10.0, -100.0]))

    def test_leap_year_date_shift(self):
        self.assertEqual(econ_math.safe_shift_date(date(2024, 2, 29), -1, "A"), date(2023, 2, 28))
        self.assertEqual(econ_math.safe_shift_date(date(2024, 2, 29), -4, "A"), date(2020, 2, 29))

    def test_sample_sd_correlation_and_ols_manual_benchmarks(self):
        self.assertIsNone(econ_math.sample_sd([5.0]))
        self.assertAlmostEqual(econ_math.sample_sd([2.0, 4.0, 6.0]), 2.0, places=10)
        xs = [1.0, 2.0, 3.0, 4.0]
        ys = [3.0, 5.0, 7.0, 9.0]
        self.assertAlmostEqual(econ_math.pearson_correlation(xs, ys), 1.0, places=10)
        fit = econ_math.ols_regression(xs, ys)
        self.assertEqual(fit["n"], 4)
        self.assertAlmostEqual(fit["slope"], 2.0, places=10)
        self.assertAlmostEqual(fit["intercept"], 1.0, places=10)
        self.assertAlmostEqual(fit["r2"], 1.0, places=10)
        self.assertAlmostEqual(fit["residual_sd"], 0.0, places=10)

    def test_scatter_pair_econometric_stats(self):
        rows = [
            {"observation_date": "2024-01-01", "values": {"A": 1.0, "B": 3.0}, "statuses": {"A": "observed", "B": "observed"}},
            {"observation_date": "2024-02-01", "values": {"A": 2.0, "B": 5.0}, "statuses": {"A": "observed", "B": "observed"}},
            {"observation_date": "2024-03-01", "values": {"A": 3.0, "B": 7.0}, "statuses": {"A": "observed", "B": "observed"}},
        ]
        series = [
            {"series_id": "A", "frequency": "Monthly", "units": "Percent"},
            {"series_id": "B", "frequency": "Monthly", "units": "Percent"},
        ]
        scatter = scatter_for_pair(rows, series)
        self.assertIsNotNone(scatter["stats"])
        self.assertAlmostEqual(scatter["stats"]["pearson_r"], 1.0, places=6)
        self.assertAlmostEqual(scatter["stats"]["ols"]["slope"], 2.0, places=6)


class SafetyExportAndRuntimeTests(unittest.TestCase):
    def test_io_safety_atomicity_and_unique_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "Report.xlsx"
            p0 = io_safety.unique_path(base)
            self.assertEqual(p0, base)
            io_safety.atomic_write_bytes(p0, b"v0")
            p1 = io_safety.unique_path(base)
            self.assertEqual(p1.name, "Report-v2.xlsx")
            io_safety.atomic_write_text(p1, "hello", encoding="utf-8")
            p2 = io_safety.unique_path(base)
            self.assertEqual(p2.name, "Report-v3.xlsx")
            self.assertEqual(p0.read_bytes(), b"v0")
            self.assertEqual(p1.read_text(encoding="utf-8"), "hello")
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_pure_python_excel_export_and_formula_injection_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = fixture_payload(ROOT / "tests/fixtures/gdpc1_synthetic.json", root / "data")
            snap, norm = save_snapshot(payload, root / "snapshots")
            run = {
                "schema_version": 1,
                "series_id": "GDPC1",
                "command": "fixture",
                "evidence_kind": "synthetic fixture",
                "question": "=CMD|' /C calc'!A0",
                "snapshot_id": snap.stem,
                "snapshot_file": str(snap),
            }
            out_dir = root / "export"
            outputs.export_outputs(norm, run, out_dir, xlsx=True)
            res = verify_series_export(out_dir)
            self.assertEqual(res["status"], "PASS")
            wb = openpyxl.load_workbook(out_dir / "GDPC1.xlsx", data_only=False)
            methods_ws = wb["Methods and run"]
            q_cells = [row[1] for row in methods_ws.iter_rows(min_row=5) if row[0].value == "question"]
            self.assertEqual(len(q_cells), 1)
            self.assertEqual(q_cells[0].data_type, "s")

        cmp_bytes = excel_export.build_comparison_workbook_bytes(
            {
                "title": "Macro Comparison",
                "units": "Percent",
                "note": "Aligned native dates.",
                "series": [
                    {"series_id": "UNRATE", "units": "Percent", "title": "Unemployment Rate"},
                    {"series_id": "FEDFUNDS", "units": "Percent", "title": "Federal Funds Rate"},
                ],
                "rows": [
                    {"observation_date": "2024-01-01", "values": {"UNRATE": 3.7, "FEDFUNDS": 5.33}},
                    {"observation_date": "2024-02-01", "values": {"UNRATE": 3.9, "FEDFUNDS": 5.33}},
                ],
            }
        )
        cwb = openpyxl.load_workbook(io.BytesIO(cmp_bytes), data_only=True)
        self.assertEqual(cwb.sheetnames, ["Chart data", "Series metadata"])
        self.assertEqual(len(cwb["Chart data"]._charts), 1)

    def test_bundled_samples_and_gdpc1_revision_fallback(self):
        self.assertTrue(hasattr(revisions, "compare_vintages"))
        report = revisions.verified_gdpc1_revision(ROOT)
        self.assertEqual(report["series_id"], "GDPC1")
        self.assertTrue(any(r.get("percent_revision") is not None for r in report["rows"]))

    def test_outputs_utf8_punctuation_and_offline_performance_budget(self):
        src_text = (ROOT / "src/econ_research/outputs.py").read_text(encoding="utf-8")
        for bad in ("\u00e2\u20ac\u201d", "\u00c2\u00b7", "\u00e2\u20ac\u201c"):
            self.assertNotIn(bad, src_text)

        app = ResearchApp(ROOT, offline=True)
        try:
            app.catalog()
            t0 = time.perf_counter()
            cat = app.catalog()
            elapsed = time.perf_counter() - t0
            self.assertLess(elapsed, 0.35, f"Warm catalog() took {elapsed:.4f}s, exceeding 0.35s budget")
            self.assertTrue(cat["offline"])
            self.assertIn("providers", cat)
            with self.assertRaises(ResearchError):
                app.client("GDPC1")
        finally:
            app.executor.shutdown()


if __name__ == "__main__":
    unittest.main()
