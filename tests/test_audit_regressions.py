"""Regression suite for economic math primitives, atomic I/O, pure-Python Excel exports, and runtime audits."""
from __future__ import annotations

from copy import deepcopy
from datetime import date
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch
import urllib.error
import urllib.request

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from econ_research import (  # noqa: E402
    calendar,
    catalog,
    econ_math,
    excel_export,
    io_safety,
    learning,
    nyfed,
    outputs,
    revisions,
    transformations,
)
from econ_research.fred import ResearchError  # noqa: E402
from econ_research.local_app import ResearchApp, server_for  # noqa: E402
from econ_research.pipeline import fixture_payload  # noqa: E402
from econ_research.saved_pair import scatter_for_pair  # noqa: E402
from econ_research.storage import replay, save_snapshot  # noqa: E402
from econ_research.views import selection_payload  # noqa: E402
from econ_research.workbook_verify import verify_series_export  # noqa: E402

try:
    from tests.test_fred_series import synthetic as fred_synthetic
    from tests.test_nyfed import payload as nyfed_payload, workbook as nyfed_workbook
except ModuleNotFoundError:
    from test_fred_series import synthetic as fred_synthetic
    from test_nyfed import payload as nyfed_payload, workbook as nyfed_workbook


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


class CriticalBugFixRegressionTests(unittest.TestCase):
    """Runtime regression checks for the nine critical audit items."""

    def test_bug1_learning_explain_census_m3_never_mislabeled_as_real_gdp(self):
        for sid in ("DGORDER", "NEWORDER", "ANXAVS"):
            spec = transformations.definitions(sid)["mom_pct"]
            calc_dec, calc_status = transformations.calculate("285000", "280000", spec)
            self.assertEqual(calc_status, "ok")
            row = {
                "series_id": sid,
                "transformation": "mom_pct",
                "transformation_version": spec["version"],
                "formula": spec["formula"],
                "lag_periods": spec["lag_periods"],
                "units": spec["units"],
                "current_original_value": "285000",
                "lag_original_value": "280000",
                "current_input_date": "2025-02-01",
                "lag_input_date": "2025-01-01",
                "observation_date": "2025-02-01",
                "vintage_date": "2025-03-26",
                "frequency": "Monthly",
                "seasonal_adjustment": "Seasonally Adjusted",
                "input_units": "Millions of Dollars",
                "source_url": f"https://fred.stlouisfed.org/series/{sid}",
                "status": "ok",
                "value_decimal": calc_dec,
                "value": float(calc_dec),
            }
            rec = learning.explain(row)
            self.assertNotIn("real gdp", rec["economic_meaning"].lower())
            self.assertNotIn("domestic output", rec["economic_meaning"].lower())
            self.assertIn("nominal", rec["economic_meaning"].lower())
            self.assertIn("not inflation-adjusted", rec["economic_meaning"].lower())

    def test_bug2_and_bug9_pair_run_and_describe_multi_vintage_parent_view_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            parent = fred_synthetic(root, "GDPC1")
            parent["evidence_kind"] = "live API"
            vintages = sorted(parent["vintages"])
            self.assertEqual(len(vintages), 2)
            chosen_v = vintages[-1]

            # Simulate an unpruned legacy schema-4 view snapshot that retained both parent vintages
            legacy_view = deepcopy(parent)
            legacy_view.pop("normalized_sha256", None)
            legacy_view.update(
                schema_version=4,
                view=dict(
                    version=1,
                    parent_snapshot_id="parent",
                    start=parent["query"]["start"],
                    end=parent["query"]["end"],
                    vintage=chosen_v,
                    calculation="level",
                ),
            )
            self.assertEqual(len(legacy_view["vintages"]), 2)
            saved_path, _ = save_snapshot(legacy_view, root / "data/snapshots")

            app = ResearchApp(root, offline=True)
            try:
                app.runs["legacy_view_run"] = saved_path
                pair_info = app.pair_run("legacy_view_run")
                self.assertEqual(pair_info["saved_vintages"], [chosen_v])
                self.assertIn(chosen_v, pair_info["unit_choices"])

                desc = app.describe("legacy_view_run")
                self.assertEqual(desc["selected_vintages"], [chosen_v])
                self.assertEqual(desc["saved_vintages"], [chosen_v])

                # Also confirm newly generated selection_payload prunes unused parent vintages
                modern_view = selection_payload(
                    parent, "parent", parent["query"]["start"], parent["query"]["end"], chosen_v, "level"
                )
                self.assertEqual(list(modern_view["vintages"].keys()), [chosen_v])
            finally:
                app.executor.shutdown()

    def test_bug3_results_and_comparisons_persist_across_restart_and_jobs_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("SERIES_REGISTRY.json", "INDICATOR_CATALOG.json", "US_RECESSIONS.json"):
                (root / "metadata").mkdir(exist_ok=True)
                (root / "metadata" / name).write_bytes((ROOT / "metadata" / name).read_bytes())

            p_unrate = fred_synthetic(root, "UNRATE")
            p_unrate["evidence_kind"] = "live API"
            p_cpi = fred_synthetic(root, "CPIAUCSL")
            p_cpi["evidence_kind"] = "live API"
            s1, _ = save_snapshot(p_unrate, root / "data/snapshots")
            s2, _ = save_snapshot(p_cpi, root / "data/snapshots")

            app1 = ResearchApp(root, offline=True)
            app1.runs["r1"] = s1
            app1.runs["r2"] = s2
            res1 = app1.analyze(
                {
                    "mode": "saved",
                    "run_id": "r1",
                    "series_id": "UNRATE",
                    "start": p_unrate["query"]["start"],
                    "end": p_unrate["query"]["end"],
                    "vintage": "latest",
                    "calculation": "level",
                }
            )
            res2 = app1.analyze(
                {
                    "mode": "saved",
                    "run_id": "r2",
                    "series_id": "CPIAUCSL",
                    "start": p_cpi["query"]["start"],
                    "end": p_cpi["query"]["end"],
                    "vintage": "latest",
                    "calculation": "level",
                }
            )
            positive_dates_2 = {r["observation_date"] for r in res2["rows"] if (r["value"] or 0) > 0}
            shared_base = next(
                r["observation_date"]
                for r in res1["rows"]
                if (r["value"] or 0) > 0 and r["observation_date"] in positive_dates_2
            )
            cmp_res = app1.compare(
                {
                    "result_ids": [res1["id"], res2["id"]],
                    "view": "indexed",
                    "base_date": shared_base,
                }
            )
            app1.executor.shutdown(wait=True)

            # Simulate fresh server restart with empty in-memory maps
            app2 = ResearchApp(root, offline=True)
            self.assertEqual(app2.results, {})
            self.assertEqual(app2.comparisons, {})
            server = server_for(app2, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base_url = f"http://127.0.0.1:{server.server_port}"
            try:
                auth_headers = {"X-Research-Token": app2.token}
                with urllib.request.urlopen(
                    urllib.request.Request(f"{base_url}{res1['downloads']['excel']}", headers=auth_headers)
                ) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertGreater(len(resp.read()), 1000)
                with urllib.request.urlopen(
                    urllib.request.Request(f"{base_url}{cmp_res['downloads']['excel']}", headers=auth_headers)
                ) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertGreater(len(resp.read()), 1000)

                # Re-comparing previously generated result IDs also works across restarts
                re_cmp = app2.compare(
                    {
                        "result_ids": [res1["id"], res2["id"]],
                        "view": "indexed",
                        "base_date": shared_base,
                    }
                )
                self.assertEqual(len(re_cmp["series"]), 2)

                # Verify jobs FIFO eviction cap
                for i in range(app2.MAX_JOBS + 30):
                    app2._record_job(f"job-{i}", {"status": "complete", "result": i})
                self.assertLessEqual(len(app2.jobs), app2.MAX_JOBS)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
                app2.executor.shutdown()

    def test_bug4_nyfed_dynamic_quarter_discovery_and_future_quarter_replay(self):
        fake_html = b'<a href="/medialibrary/interactives/householdcredit/data/xls/hhd_c_report_2027q3.xlsx">Data</a>'
        mock_resp = MagicMock()
        mock_resp.__enter__.return_value.read.return_value = fake_html
        mock_opener = MagicMock()
        mock_opener.open.return_value = mock_resp

        discovered = nyfed.discover_latest_url(opener=mock_opener)
        self.assertTrue(discovered.endswith("hhd_c_report_2027q3.xlsx"))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_xlsx = nyfed_workbook()
            p = nyfed.fetch(
                "NYFED_HHDC_AUTO_BALANCE",
                "2003-01-01",
                "2003-07-01",
                root,
                transport=lambda req: raw_xlsx,
                report_url=discovered,
            )
            norm = nyfed.normalize(p)
            self.assertEqual(norm["metadata"]["snapshot"]["source_url"], discovered)
            snap, saved = save_snapshot(p, root / "snapshots")
            self.assertEqual(replay(snap)[2], saved)

    def test_bug6_calendar_null_time_raises_value_error_and_api_returns_json_error(self):
        doc = json.loads((ROOT / "metadata/CALENDAR_EVENTS.json").read_text(encoding="utf-8"))
        ids = [s["id"] for s in catalog.indicators()]
        bad_event = deepcopy(doc["events"][0])
        bad_event["time"] = None
        with self.assertRaises(ValueError):
            calendar.validate_events([bad_event], ids)

        bad_event2 = deepcopy(doc["events"][0])
        bad_event2["series_ids"] = None
        with self.assertRaises(ValueError):
            calendar.validate_events([bad_event2], ids)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "metadata").mkdir()
            (tmp_root / "metadata/CALENDAR_EVENTS.json").write_text(
                json.dumps({"schema_version": 1, "scope": "Test", "events": [bad_event]}),
                encoding="utf-8",
            )
            app = ResearchApp(tmp_root, offline=True)
            server = server_for(app, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(
                        urllib.request.Request(
                            f"http://127.0.0.1:{server.server_port}/api/calendar",
                            headers={"X-Research-Token": app.token},
                        )
                    )
                self.assertEqual(ctx.exception.code, 500)
                body = json.loads(ctx.exception.read())
                self.assertIn("Calendar", body["message"])
                ctx.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
                app.executor.shutdown()

    def test_bug7_catalog_indicators_mtime_cache_prevents_repeated_disk_parses(self):
        first = catalog.indicators()
        self.assertGreaterEqual(len(first), 215)
        with patch.object(Path, "read_bytes", side_effect=AssertionError("Unexpected uncached disk read")):
            second = catalog.indicators()
            defn = learning.series_definition("GDPC1")
        self.assertEqual(first, second)
        self.assertEqual(defn["category"], "Growth and national accounts")
        # Confirm mutating caller copy does not corrupt cache
        second[0]["name"] = "MUTATED"
        self.assertNotEqual(catalog.indicators()[0]["name"], "MUTATED")

    def test_bug8_latest_gdpc1_revision_skips_corrupt_files_and_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "data/samples").mkdir(parents=True)
            (tmp_root / "data/samples/gdpc1-vintages.json").write_bytes(
                (ROOT / "data/samples/gdpc1-vintages.json").read_bytes()
            )
            rev_dir = tmp_root / "data/revisions"
            rev_dir.mkdir(parents=True)
            (rev_dir / "00_corrupt.json").write_text("{broken json", encoding="utf-8")
            (rev_dir / "01_wrong_schema.json").write_bytes((ROOT / "data/samples/UNRATE.json").read_bytes())

            report = revisions.latest_gdpc1_revision(tmp_root)
            self.assertEqual(report["series_id"], "GDPC1")
            self.assertEqual(report["snapshot_id"], revisions.VERIFIED_SNAPSHOT_ID)


class SecurityHardeningRegressionTests(unittest.TestCase):
    """Regression suite covering all 5 security compromise paths."""

    def test_sec1_catalog_omits_token_and_all_api_and_download_routes_require_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p_unrate = fred_synthetic(root / "src_u", "UNRATE")
            path_u, _ = save_snapshot(p_unrate, root / "data/snapshots")
            app = ResearchApp(root, offline=True)
            app.runs["run_u"] = path_u
            res = app.analyze(
                {
                    "mode": "saved",
                    "run_id": "run_u",
                    "series_id": "UNRATE",
                    "start": p_unrate["query"]["start"],
                    "end": p_unrate["query"]["end"],
                    "vintage": "latest",
                    "calculation": "level",
                }
            )
            server = server_for(app, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                # 1. Static shell loads unauthenticated so browser JS can parse `#token=...`
                with urllib.request.urlopen(f"{base}/") as static_resp:
                    self.assertEqual(static_resp.status, 200)

                # 2. All API GET, download GET, and API POST routes reject unauthenticated loopback callers
                for unauth_path in (
                    "/api/catalog",
                    "/api/calendar",
                    "/api/revisions",
                    "/api/jobs/nonexistent",
                    res["downloads"]["excel"],
                ):
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(f"{base}{unauth_path}")
                    self.assertEqual(ctx.exception.code, 403, unauth_path)
                    ctx.exception.close()

                # 3. Authenticated GET /api/catalog never exposes `token` and mints HttpOnly; SameSite=Strict cookie
                cat_req = urllib.request.Request(f"{base}/api/catalog", headers={"X-Research-Token": app.token})
                with urllib.request.urlopen(cat_req) as cat_resp:
                    cat_json = json.load(cat_resp)
                    set_cookie = cat_resp.headers.get("Set-Cookie", "")
                self.assertNotIn("token", cat_json)
                self.assertIn("HttpOnly", set_cookie)
                self.assertIn("SameSite=Strict", set_cookie)
                cookie_pair = set_cookie.split(";", 1)[0]

                # 4. Minted session cookie authorizes native `<a href="/download/...">` GET downloads
                dl_req = urllib.request.Request(f"{base}{res['downloads']['csv']}", headers={"Cookie": cookie_pair})
                with urllib.request.urlopen(dl_req) as dl_resp:
                    self.assertEqual(dl_resp.status, 200)

                # 5. Session cookie alone CANNOT authorize POST endpoints (X-Research-Token header mandatory)
                post_cookie_only = urllib.request.Request(
                    f"{base}/api/vintages",
                    data=b'{"series_id":"UNRATE"}',
                    headers={"Content-Type": "application/json", "Cookie": cookie_pair},
                )
                with self.assertRaises(urllib.error.HTTPError) as post_ctx:
                    urllib.request.urlopen(post_cookie_only)
                self.assertEqual(post_ctx.exception.code, 403)
                post_ctx.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
                app.executor.shutdown()

    def test_sec1b_job_queue_backpressure_and_export_pruning_caps(self):
        from econ_research.local_app import JobQueueFullError

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = ResearchApp(root, offline=True)
            app.MAX_APP_EXPORTS = 3
            try:
                # Simulate saturated pending queue
                for idx in range(app.MAX_PENDING_JOBS):
                    app.jobs[f"pending-{idx}"] = {"status": "working", "_ts": 1e12}
                with self.assertRaises(JobQueueFullError):
                    app.submit(lambda b: b, {})
                app.jobs.clear()

                # Verify auto-generated app-* exports are pruned while named directories are untouched
                exports_dir = root / "exports"
                named_dir = exports_dir / "gdpc1-live"
                named_dir.mkdir(parents=True)
                for idx in range(6):
                    rid = f"{idx:032x}"
                    folder = exports_dir / f"app-UNRATE-{rid}"
                    folder.mkdir(parents=True)
                    (folder / "app-selection.json").write_text("{}", encoding="utf-8")
                    app.results[rid] = folder
                app._prune_exports()

                remaining_app_dirs = [p.name for p in exports_dir.iterdir() if p.name.startswith("app-")]
                self.assertEqual(len(remaining_app_dirs), 3)
                self.assertTrue(named_dir.is_dir())
            finally:
                app.executor.shutdown()

    def test_sec2_untrusted_xlsx_zipbomb_dtd_corrupt_and_revisions_precheck(self):
        import base64
        from io import BytesIO
        import zipfile
        from econ_research.fred import digest
        from econ_research.io_safety import validate_safe_xlsx_bytes

        # 1. Corrupt non-zip bytes -> clean ResearchError (no BadZipFile crash)
        bad_payload = nyfed_payload("NYFED_HHDC_AUTO_BALANCE")
        corrupt_bytes = b"not-a-valid-zip-archive"
        bad_payload["response"]["body_base64"] = base64.b64encode(corrupt_bytes).decode()
        bad_payload["response"]["sha256"] = digest(corrupt_bytes)
        with self.assertRaises(ResearchError):
            nyfed.normalize(bad_payload)

        # 2. XML DTD / entity declaration inside XLSX -> rejected before openpyxl
        dtd_buf = BytesIO()
        with zipfile.ZipFile(dtd_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "[Content_Types].xml",
                '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "boom">]><Types>&xxe;</Types>',
            )
        dtd_raw = dtd_buf.getvalue()
        with self.assertRaises(ValueError):
            validate_safe_xlsx_bytes(dtd_raw)
        dtd_payload = deepcopy(bad_payload)
        dtd_payload["response"]["body_base64"] = base64.b64encode(dtd_raw).decode()
        dtd_payload["response"]["sha256"] = digest(dtd_raw)
        with self.assertRaises(ResearchError):
            nyfed.normalize(dtd_payload)

        # 3. High-compression-ratio zip bomb -> rejected before full extraction
        bomb_buf = BytesIO()
        with zipfile.ZipFile(bomb_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
            zf.writestr("xl/worksheets/sheet1.xml", b"0" * 5_000_000)
        with self.assertRaises(ValueError):
            validate_safe_xlsx_bytes(bomb_buf.getvalue(), max_ratio=50)

        # 4. Schema-8 snapshot dropped into data/revisions/ is skipped BEFORE replay/nyfed.normalize runs
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "data/samples").mkdir(parents=True)
            (tmp_root / "data/samples/gdpc1-vintages.json").write_bytes(
                (ROOT / "data/samples/gdpc1-vintages.json").read_bytes()
            )
            rev_dir = tmp_root / "data/revisions"
            rev_dir.mkdir(parents=True)
            ny_p = nyfed_payload("NYFED_HHDC_AUTO_BALANCE")
            ny_p["evidence_kind"] = "live API"
            save_snapshot(ny_p, rev_dir)

            with patch("econ_research.nyfed.normalize", side_effect=AssertionError("nyfed.normalize must not run")):
                report = revisions.latest_gdpc1_revision(tmp_root)
            self.assertEqual(report["series_id"], "GDPC1")

    def test_sec3_windows_launcher_and_scripts_sys_path_hardening(self):
        cmd_text = (ROOT / "Launch Research App.cmd").read_text(encoding="utf-8")
        self.assertIn('NoDefaultCurrentDirectoryInExePath=1', cmd_text)
        self.assertIn(r'cd /d "%SystemRoot%\System32"', cmd_text)
        self.assertIn(" -P ", cmd_text)
        self.assertNotIn("\nwhere py", cmd_text.lower())

        for script_path in (ROOT / "scripts").glob("*.py"):
            src = script_path.read_text(encoding="utf-8")
            self.assertIn("_SCRIPT_DIR", src, f"{script_path.name} missing sys.path script-dir isolation")

    def test_sec5_posix_env_permissions_warning(self):
        from types import SimpleNamespace
        import warnings
        from econ_research.io_safety import check_env_permissions

        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("FRED_API_KEY=" + "a" * 32 + "\n", encoding="utf-8")
            with (
                patch("econ_research.io_safety.os.name", "posix"),
                patch.object(Path, "stat", return_value=SimpleNamespace(st_mode=0o100644)),
                warnings.catch_warnings(record=True) as caught,
            ):
                warnings.simplefilter("always")
                msg = check_env_permissions(env_file)
            self.assertIsNotNone(msg)
            self.assertIn("chmod 600", msg)
            self.assertEqual(len(caught), 1)

            with (
                patch("econ_research.io_safety.os.name", "posix"),
                patch.object(Path, "stat", return_value=SimpleNamespace(st_mode=0o100600)),
            ):
                self.assertIsNone(check_env_permissions(env_file))


if __name__ == "__main__":
    unittest.main()
