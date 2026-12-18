"""Offline checks for same-period GDPC1 vintage revisions; raw arithmetic is independent."""
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from econ_research.fred import ResearchError, decode_response
from econ_research.local_app import ResearchApp, server_for
from econ_research.revisions import BUNDLED_SAMPLE_PATH, compare_vintages, verified_gdpc1_revision, latest_gdpc1_revision
from econ_research.storage import replay
from econ_research.normalize import normalize
try:
    from tests.test_fred_series import synthetic, rewrite
except ModuleNotFoundError:
    from test_fred_series import synthetic, rewrite


class RevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot_id, cls.payload, cls.normalized = replay(ROOT / BUNDLED_SAMPLE_PATH)

    def test_independent_raw_decimal_arithmetic(self):
        report = verified_gdpc1_revision(ROOT)
        self.assertEqual((report["earlier_vintage"], report["later_vintage"]),
                         ("2026-07-30", "2026-08-26"))
        target = next(row for row in report["rows"] if row["observation_date"] == "2026-04-01")
        raw_values = {}
        for vintage in (report["earlier_vintage"], report["later_vintage"]):
            entries = self.payload["vintages"][vintage]["observations"]
            raw_values[vintage] = next(row["value"] for entry in entries
                                       for row in decode_response(entry)["observations"]
                                       if row["date"] == "2026-04-01")
        self.assertEqual(target["earlier_value"], raw_values[report["earlier_vintage"]])
        self.assertEqual(target["later_value"], raw_values[report["later_vintage"]])
        expected = Decimal(raw_values[report["later_vintage"]]) - Decimal(raw_values[report["earlier_vintage"]])
        self.assertEqual(expected, Decimal("-0.986"))
        self.assertEqual(Decimal(target["signed_revision"]), expected)
        self.assertEqual(report["units"], "Billions of Chained 2017 Dollars")
        self.assertIsNone(report["publication_time"])
        self.assertNotEqual(target["earlier_retrieved_at"], target["later_retrieved_at"])

    def test_same_period_not_adjacent_quarter_change(self):
        report = compare_vintages(self.normalized, self.snapshot_id)
        q2 = next(row for row in report["rows"] if row["observation_date"] == "2026-04-01")
        q1 = next(row for row in report["rows"] if row["observation_date"] == "2026-01-01")
        period_change = Decimal(q2["later_value"]) - Decimal(q1["later_value"])
        self.assertNotEqual(Decimal(q2["signed_revision"]), period_change)
        self.assertIn("same observation quarter", report["method"])

    def test_missing_vintage_values_and_incompatible_metadata(self):
        data = deepcopy(self.normalized)
        data["observations"] = [row for row in data["observations"] if not
                                (row["vintage_date"] == "2026-07-30" and row["observation_date"] == "2026-04-01")]
        q2 = next(row for row in compare_vintages(data, self.snapshot_id)["rows"] if row["observation_date"] == "2026-04-01")
        self.assertIsNone(q2["signed_revision"])
        self.assertIn("unavailable", q2["status"])
        data = deepcopy(self.normalized)
        data["metadata"]["2026-07-30"]["units"] = "Different dollar base"
        with self.assertRaisesRegex(ResearchError, "metadata differ"):
            compare_vintages(data, self.snapshot_id)

    def test_vintage_date_list_alone_and_duplicate_period_rejected(self):
        data = deepcopy(self.normalized)
        data["selected_vintages"] = ["2026-08-26"]
        with self.assertRaisesRegex(ResearchError, "Two retrieved"):
            compare_vintages(data, self.snapshot_id)
        data = deepcopy(self.normalized)
        data["observations"].append(deepcopy(data["observations"][0]))
        with self.assertRaisesRegex(ResearchError, "Duplicate observation"):
            compare_vintages(data, self.snapshot_id)

    def test_missing_verified_snapshot_is_explicit(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ResearchError, "unavailable"):
                verified_gdpc1_revision(Path(folder))

    def test_native_saved_vintages_and_missing_value(self):
        with tempfile.TemporaryDirectory() as folder:
            data = normalize(synthetic(Path(folder), 'GDPC1'))
        report = compare_vintages(data, 'synthetic-snapshot')
        self.assertEqual(report['frequency'], 'Quarterly')
        self.assertEqual(report['rows'][0]['period'], '2022 Q1')
        first = report['rows'][0]
        self.assertEqual(Decimal(first['signed_revision']),
                         Decimal(first['later_value'])-Decimal(first['earlier_value']))
        data['observations'][0]['original_value'] = None
        unavailable = compare_vintages(data, 'synthetic-snapshot')['rows'][0]
        self.assertIsNone(unavailable['signed_revision'])

    def test_offline_refresh_rejected_and_fallback(self):
        self.assertEqual(latest_gdpc1_revision(ROOT)['series_id'], 'GDPC1')
        app = ResearchApp(ROOT, offline=True)
        try:
            with self.assertRaisesRegex(ResearchError, 'Offline mode'):
                app.refresh_gdp_revision({})
            with self.assertRaisesRegex(ResearchError, 'no series or date overrides'):
                app.refresh_gdp_revision({'series_id':'UNRATE'})
        finally:
            app.executor.shutdown()

    def test_incompatible_live_response_is_not_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            payload = synthetic(root, 'GDPC1')
            payload['evidence_kind'] = 'live API'
            later = payload['vintages'][sorted(payload['vintages'])[-1]]
            rewrite(later['metadata'], lambda obj: obj['seriess'][0].update(units='Billions of Chained 2012 Dollars'))
            app = ResearchApp(root)
            try:
                with patch.object(app, 'client'), patch('econ_research.local_app.retrieve', return_value=payload):
                    with self.assertRaisesRegex(ResearchError, 'metadata differ'):
                        app.refresh_gdp_revision({})
                self.assertFalse((root/'data/revisions').exists())
            finally:
                app.executor.shutdown()

    def test_offline_http_page_and_payload(self):
        app = ResearchApp(ROOT, offline=True)
        server = server_for(app, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            for path, expected in (("/revisions.html", b"Real GDP revisions"),
                                   ("/revisions.js", b"signed_revision")):
                with urllib.request.urlopen(base + path) as response:
                    self.assertIn(expected, response.read())
            auth_req = urllib.request.Request(base + "/api/revisions", headers={"X-Research-Token": app.token})
            with urllib.request.urlopen(auth_req) as response:
                report = json.load(response)
            self.assertEqual(report["series_id"], "GDPC1")
            self.assertEqual(report["snapshot_id"], latest_gdpc1_revision(ROOT)["snapshot_id"])
            self.assertEqual(report["rows"][-1]["signed_revision"],
                             latest_gdpc1_revision(ROOT)["rows"][-1]["signed_revision"])
        finally:
            server.shutdown(); server.server_close(); app.executor.shutdown()


if __name__ == "__main__":
    unittest.main()
