"""Exercise scheduled refreshes with local, synthetic official-format inputs."""
from datetime import date
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from econ_research import schedules as sc
from econ_research.database import Database
from econ_research.fred import ResearchError
from econ_research.local_app import ResearchApp
from econ_research.sync import Sync


def income(day=6):
    blocks = []
    for month in range(1, 13):
        stamp = date(2027, month, day)
        hour = "12" if 4 <= month <= 10 or (month == 11 and day < 7) else "13"
        blocks.append(f"BEGIN:VEVENT\r\nDTSTART:{stamp:%Y%m%d}T{hour}3000Z\r\n"
                      f"SUMMARY:Personal Income and Outlays\\, \r\n  {stamp:%B %Y} \r\nEND:VEVENT")
    return ("BEGIN:VCALENDAR\r\n" + "\r\n".join(blocks) + "\r\nEND:VCALENDAR").encode()


def table(agency):
    rows = []
    for month in range(1, 13):
        stamp = date(2027, month, 9)
        if agency == "BLS":
            for name in ("Employment Situation", "Consumer Price Index", "Real Earnings", "Producer Price Index"):
                rows.append(f"<tr><th>{stamp:%A, %B %d, %Y}</th><td>08:30 AM</td>"
                            f"<td>{name} for {stamp:%B %Y}</td></tr>")
        else:
            for name in ("New Residential Construction", "New Residential Sales", "Business Formation Statistics",
                         "Construction Spending", "Advance Monthly Sales for Retail and Food Services",
                         "Advance Report on Durable Goods"):
                rows.append(f"<tr><td>{name}</td><td>{stamp:%B %d, %Y}</td><td>10:00 AM</td>"
                            f"<td>{stamp:%B %Y}</td></tr>")
    return ("<table>" + "".join(rows) + "</table>").encode()


class Schedules(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / "test.db")
        self.sources = {sc.BEA: income(), sc.CENSUS: table("Census"), sc.BLS.format(year=2027): table("BLS")}
        self.download = Mock(side_effect=self.sources.__getitem__)

    def refresh(self, **options):
        return sc.refresh_calendar(self.db, ROOT, today=date(2027, 1, 1), download=self.download, **options)

    def events(self):
        return sc.stored_calendar(self.db, ROOT)["events"]

    def test_interval_reschedule_dst_and_evidence(self):
        published = [e for e in self.events() if e["publication_status"] == "published"]
        self.assertEqual(set(self.refresh().values()), {"current"})
        self.assertEqual(set(self.refresh().values()), {"recent"})
        self.assertEqual(self.download.call_count, 3)
        def rows():
            return [e for e in self.events() if e["date"].startswith("2027") and
                    e["name"] == "Personal Income and Outlays" and e["reference_period"].endswith("2027")]
        before = rows()
        self.assertEqual(len(before), 12)
        self.assertEqual({e["time"] for e in before}, {"08:30"})
        self.sources[sc.BEA] = income(7)
        self.refresh(force=True)
        after = rows()
        self.assertEqual([r["id"] for r in after], [r["id"] for r in before])
        self.assertTrue(all(r["date"].endswith("-07") and r["published_at"] is None for r in after))
        self.assertEqual(published, [e for e in self.events() if e["publication_status"] == "published"])
        retail = next(e for e in self.events() if e["date"] == "2027-06-09" and "Retail and Food" in e["name"])
        self.assertIn("CENSUS_RETAIL", retail["series_ids"])

    def test_partial_outage_and_offline_view(self):
        self.refresh()
        before = self.events()
        self.sources[sc.BEA] = income()[:-40]
        self.sources[sc.CENSUS] = table("Census")[:-8]
        self.assertEqual(self.refresh(force=True), {"BEA": "unavailable", "Census": "unavailable", "BLS": "current"})
        self.assertEqual(before, self.events())
        app = ResearchApp(ROOT, offline=True, db=self.db)
        self.addCleanup(app.executor.shutdown)
        data = app.release_calendar()
        self.assertTrue(data["offline"])
        self.assertFalse(data["automatic"])
        self.assertEqual(data["events"], before)
        self.assertIn("CENSUS_RETAIL", {s["id"] for s in data["series"]})
        with self.assertRaises(ResearchError):
            Sync(app).run(calendar_only=True)

    def test_federal_dates_have_no_invented_times_and_direct_schedule_wins(self):
        url = sc.BLS.format(year=2027)
        raw = self.sources.pop(url)
        self.sources[sc.FEDERAL.format(year=2027)] = b"annual grid"
        def federal_rows(_, year):
            for name, day, clock, period, stage in sc.bls_rows(raw):
                yield name, day.replace(day=12), None, period, stage
        with patch.object(sc, "federal_rows", federal_rows):
            self.assertEqual(self.refresh()["BLS"], "federal fallback")
            def summer():
                return [e for e in self.events() if e["agency"] == "BLS" and e["date"].startswith("2027-07")]
            self.assertEqual(len(summer()), 4)
            self.assertTrue(all(e["time"] is None and e["timezone"] is None for e in summer()))
            self.sources[url] = raw
            self.assertEqual(self.refresh(force=True)["BLS"], "current")
            self.sources.pop(url)
            self.assertEqual(self.refresh(force=True)["BLS"], "federal fallback")
            self.assertEqual(len(summer()), 4)
            self.assertTrue(all(e["time"] == "08:30" and e["date"].endswith("-09") for e in summer()))

    def test_calendar_only_skips_series_and_respects_interval(self):
        app = ResearchApp(ROOT, db=self.db)
        self.addCleanup(app.executor.shutdown)
        app.sync = Sync(app, 12)
        with patch("econ_research.sync.refresh_calendar", return_value={"BEA": "current"}) as refresh, \
                patch.object(app, "provider_status", side_effect=AssertionError):
            self.assertEqual(app.sync.run(calendar_only=True, force=True), {"calendar": {"BEA": "current"}})
            refresh.assert_called_once_with(self.db, ROOT, interval=43200, force=True)
        self.assertEqual(app.release_calendar()["interval_hours"], 12)
