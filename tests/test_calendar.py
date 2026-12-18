"""Focused offline checks for imported candidates and read-only schedule serving."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import threading
import unittest
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from econ_research.calendar import calendar_payload, candidate_conflicts, eastern_utc_offset, parse_candidate, validate_events
from econ_research.catalog import indicators
from econ_research.local_app import ResearchApp, server_for


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.ids = [item["id"] for item in indicators()]

    def test_candidate_parse_preserves_uncertainty_and_detects_case_shiller_conflict(self):
        raw = (ROOT / "tests/fixtures/calendar_candidate_original.csv").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "0541c348a2bd8c900fa25f0f3f19db6cb67cc3b868254f20b57efc141a8a3451")
        rows = parse_candidate(raw)
        self.assertGreater(len(rows), 300)
        self.assertTrue(all(r["timezone"] is None and r["verification_status"] == "unverified candidate" for r in rows))
        conflicts = candidate_conflicts(rows)
        case = [c for c in conflicts if "Case-Shiller" in c["name"] and c["kind"] == "conflict"]
        self.assertEqual(len(case), 2)
        self.assertTrue(all(len(c["lines"]) == 2 for c in case))

    def test_candidate_invalid_date_and_duplicate(self):
        raw = b"Start Date,End Date,Start Time,Event\n9/27/2026,9/27/2026,9:00,Example\n9/27/2026,9/27/2026,9:00,Example\n"
        self.assertEqual(candidate_conflicts(parse_candidate(raw))[0]["kind"], "duplicate")
        with self.assertRaises(ValueError):
            parse_candidate(raw.replace(b"9/27/2026", b"2/30/2026"))
        with self.assertRaises(ValueError):
            parse_candidate(raw.replace(b"9:00", b"25:00"))

    def test_date_timezone_and_stage(self):
        events = calendar_payload(ROOT, self.ids)["events"]
        registry = json.loads((ROOT / "metadata/RELEASE_REGISTRY.json").read_text(encoding="utf-8"))
        self.assertEqual({e["id"] for e in events}, {r["release_id"] for r in registry["records"]})
        self.assertEqual([e["date"] for e in events[:2]], ["2026-07-30", "2026-08-26"])
        self.assertTrue(all(e["publication_status"] == "published" for e in events[:2]))
        self.assertTrue(all(e["provider_data_status"] == "unknown" for e in events[:2]))
        self.assertEqual({e["stage"] for e in events if e["reference_period"] == "2026 Q3"
                          and e["name"].startswith("Gross Domestic Product")},
                         {"advance estimate", "second estimate", "third estimate"})
        from datetime import date
        self.assertNotEqual(eastern_utc_offset(date(2026, 10, 2)), eastern_utc_offset(date(2026, 11, 6)))
        self.assertTrue(all(e["timezone"] is None for e in events if e["agency"] == "BEA" and e["date"] >= "2026-09-01"))

    def test_november_december_official_schedule_extension(self):
        events = calendar_payload(ROOT, self.ids)["events"]
        additions = [e for e in events if e["source_checked_at"] == "2026-11-18"
                     and "2026-11-18" < e["date"] < "2027-01-01"]
        self.assertEqual(len(additions), 45)
        self.assertEqual({e["agency"] for e in additions}, {"BLS", "BEA", "Census"})
        self.assertTrue(all(e["date"] > "2026-11-18" for e in additions))
        self.assertTrue(all(e["publication_status"] == "scheduled" and e["published_at"] is None
                            and e["provider_data_status"] == "unknown" and e["data_retrieved_at"] is None
                            for e in additions))
        retail = next(e for e in additions if e["id"] == "census-retail-2026-12-16")
        self.assertEqual((retail["reference_period"], retail["time"], retail["timezone"]),
                         ("November 2026", "08:30", "America/New_York"))
        self.assertIn("CENSUS_RETAIL", retail["series_ids"])
        gdp = next(e for e in additions if e["id"] == "bea-gdp-2026-12-23")
        self.assertEqual((gdp["reference_period"], gdp["stage"]), ("2026 Q3", "third estimate"))

    def test_january_2027_preserves_prior_year_reference_periods(self):
        events = calendar_payload(ROOT, self.ids)["events"]
        january = [e for e in events if e["date"].startswith("2027-01")]
        self.assertEqual(len(january), 25)
        self.assertEqual({e["agency"] for e in january}, {"BLS", "BEA", "Census"})
        self.assertTrue(all("2026" in e["reference_period"] for e in january))
        self.assertTrue(all(e["publication_status"] == "scheduled" and e["published_at"] is None
                            and e["provider_data_status"] == "unknown" for e in january))
        by_id = {e["id"]: e for e in january}
        self.assertEqual(by_id["bls-cpi-2027-01-13"]["reference_period"], "December 2026")
        self.assertEqual(by_id["census-construction-2027-01-04"]["reference_period"], "November 2026")
        self.assertEqual(by_id["bea-gdp-2027-01-28"]["reference_period"], "2026 Q4 and year 2026")
        self.assertEqual(by_id["bls-eci-2027-01-29"]["time"], "08:30")
        self.assertEqual(sum(e["name"] == "U.S. International Trade in Goods and Services" for e in january), 1)

    def test_past_week_publication_and_year_end_schedule_evidence(self):
        events = calendar_payload(ROOT, self.ids)["events"]
        past = [e for e in events if "2026-11-11" <= e["date"] <= "2026-11-18"]
        self.assertEqual(len(past), 7)
        self.assertTrue(all(e["publication_status"] == "published" and e["published_at"] == e["date"]
                            and e["provider_data_status"] == "unknown" and e["data_retrieved_at"] is None
                            for e in past))
        registry = json.loads((ROOT / "metadata/RELEASE_REGISTRY.json").read_text(encoding="utf-8"))
        records = {r["release_id"]: r for r in registry["records"]}
        for event in past:
            record = records[event["id"]]
            self.assertEqual(record["publication_status"], "published")
            self.assertIsNone(record["actual_publication_time"])
            self.assertIn(event["source_url"], [v["artifact"] for v in record["validation_evidence"]])
            self.assertNotEqual(record["calendar_url"], event["source_url"])
        future = [e for e in events if "2026-11-18" < e["date"] <= "2026-12-31"]
        self.assertEqual(len(future), 46)  # includes the previously checked GDP second estimate
        self.assertEqual(max(e["date"] for e in future), "2026-12-30")
        self.assertFalse(any("Holiday" in e["name"] for e in future))
        revised = next(e for e in future if e["id"] == "census-revised-permits-2026-12-23")
        self.assertEqual((revised["time"], revised["stage"]), ("08:00", "revised"))

    def test_duplicate_identity_and_statuses(self):
        event = next(e for e in calendar_payload(ROOT, self.ids)["events"] if e["publication_status"] == "scheduled")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_events([event, deepcopy(event)], self.ids)
        invalid = deepcopy(event)
        invalid["published_at"] = "2026-09-29T10:00:00-04:00"
        with self.assertRaisesRegex(ValueError, "Scheduled"):
            validate_events([invalid], self.ids)
        invalid["publication_status"] = "published"
        self.assertEqual(validate_events([invalid], self.ids)[0]["provider_data_status"], "unknown")
        invalid["data_retrieved_at"] = "2026-09-29T10:01:00-04:00"
        with self.assertRaisesRegex(ValueError, "Retrieval"):
            validate_events([invalid], self.ids)

    def test_offline_http_rendering(self):
        app = ResearchApp(ROOT, offline=True)
        server = server_for(app, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            for path, expected in [('/calendar.html', b'Release calendar'),
                                   ('/calendar.js', b'provider_data_status'),
                                   ('/release-data.html', b'Release data comparison'),
                                   ('/release-data.js', b'/api/analyze'),
                                   ('/api/calendar', b'official schedule checked')]:
                headers = {"Host": f"127.0.0.1:{server.server_port}"}
                if path.startswith("/api/"):
                    headers["X-Research-Token"] = app.token
                request = urllib.request.Request(base + path, headers=headers)
                with urllib.request.urlopen(request) as response:
                    self.assertIn(expected, response.read())
        finally:
            server.shutdown(); server.server_close(); app.executor.shutdown()


if __name__ == "__main__":
    unittest.main()
