"""Network-free integration tests for the SQLite-backed workbench."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from econ_research.database import Database
from econ_research.fred import ResearchError, canonical, digest
from econ_research.local_app import ResearchApp, download_bytes
from econ_research.native import normalize_native
from econ_research.storage import replay, save_snapshot
from econ_research.sync import Sync
from econ_research import nyfed, bea, census
from test_bea import fixture as bea_fixture
from test_census import fixture as census_fixture
from test_fred_series import synthetic, rewrite
from test_fred_coverage import fixture
from test_bls import payload as bls_payload, row
from test_nyfed import workbook


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Database(self.root / "check.db")
        self.app = ResearchApp(self.root, db=self.db, offline=True)
        self.addCleanup(self.app.executor.shutdown)

    def test_migrate_idempotent_and_query_without_files(self):
        p = synthetic(self.root)
        p["evidence_kind"] = "live API"
        folder = self.root / "data/samples"
        path, data = save_snapshot(p, folder)
        (folder / "invalid.json").write_text("{}")
        save_snapshot(synthetic(self.root / "other"), folder)
        counts = self.db.migrate(self.root)
        self.assertEqual((counts["imported"], counts["rejected"]), (1, 1))
        self.assertEqual(self.db.migrate(self.root)["imported"], 0)
        path.unlink()
        self.assertEqual(len(self.db.runs()), 1)
        run = self.app.catalog()["runs"][0]
        earlier, later = sorted(data["metadata"])
        with patch("socket.socket", side_effect=AssertionError("offline")):
            opened = self.app.open_request(dict(series_id="UNRATE", as_of=earlier))
            self.assertEqual(opened["selected_vintages"], [earlier])
            with self.assertRaises(ResearchError):
                self.app.open_request(dict(series_id="UNRATE", as_of="1900-01-01"))
            self.assertEqual(self.app.pair_run(run["id"])["saved_vintages"], [earlier, later])
            for calc in ("level", "yoy_pp"):
                out = self.app.analyze(dict(mode="saved", series_id="UNRATE", run_id=run["id"],
                    start="2022-02-01", end="2022-04-01", vintage=earlier, calculation=calc))
                result = self.app.results[out["id"]]
                self.assertFalse((result / "UNRATE.xlsx").exists())
                self.assertTrue(download_bytes(result, "UNRATE.xlsx").startswith(b"PK"))
                self.assertEqual(replay(result / "snapshot.json")[0], out["details"]["snapshot_id"])
                self.assertEqual(len(out["rows"]), 3)
                self.assertTrue(all(r["vintage_date"] == earlier for r in out["rows"]))

    def test_revision_capture_and_corrupt_observations(self):
        p = synthetic(self.root, "GDPC1")
        p["evidence_kind"] = "live API"
        cid = self.db.ingest(p)
        self.assertEqual(self.app.revisions()["snapshot_id"], cid)
        with self.db.connect() as db:
            db.execute("UPDATE observations SET value=0")
        with self.assertRaises(ResearchError):
            self.db.read(cid[:24])

    def test_distinct_index_bases_are_retained(self):
        p = fixture(self.root, "INDPRO")
        first, last = sorted(p["vintages"])
        def units(value):
            rewrite(p["vintages"][first]["metadata"], lambda o: o["seriess"][0].update(units=value))
        units("Index 2017=100")
        meta = normalize_native(p)["metadata"]
        self.assertEqual(meta[first]["units"], "Index 2017=100")
        self.assertEqual(meta[last]["units"], "Index 2022=100")
        units("Index 1999=100")
        with self.assertRaises(ResearchError):
            normalize_native(p)

    def test_sync_offline_cooldown_revision_failure_and_lock(self):
        sync = Sync(self.app)
        sid = "LNS14000000"
        with self.assertRaises(ResearchError):
            sync.run([sid])
        self.app.offline = False
        first = bls_payload()
        second = bls_payload([row(1,"4.3"), row(4,"4.4")])
        for p in (first, second):
            p["evidence_kind"] = "live API"
        with patch.object(sync.stop, "wait"), patch("econ_research.bls.fetch",
                side_effect=[first, second, ResearchError("private query")]) as fetch:
            self.assertEqual(sync.run([sid]), {"updated": 1})
            self.assertEqual(sync.run([sid]), {"recent": 1})
            self.assertEqual(sync.run([sid], force=True), {"updated": 1})
            self.assertEqual(sync.run([sid], force=True), {"failed": 1})
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(len(self.db.runs()), 2)
            self.assertIsNone(self.db.latest(sid, as_of="2025-12-01"))
            current = self.db.latest(sid)
            with patch("econ_research.bls.normalize", side_effect=AssertionError("raw replay")):
                result = self.app.analyze(dict(series_id=sid, run_id=current["run_id"], mode="saved",
                    start="2025-01-01", end="2025-04-01"))
                self.assertEqual(result["rows"][0]["original_value"], "4.3")
            with self.db.connect() as db:
                self.assertEqual(db.execute("SELECT reason FROM ingestion_log WHERE status='failed'").fetchone()[0],
                                 "ResearchError")
                db.execute("INSERT INTO sync_lock VALUES(1,'other',9999999999)")
            self.assertEqual(sync.run([sid]), {"busy": 1})

    def test_one_nyfed_workbook_for_all_series(self):
        self.app.offline = False
        raw = workbook()
        url = nyfed.BASE_XLS_DIR + "/hhd_c_report_2003q3.xlsx"
        response = nyfed.download(url, transport=lambda req: raw)
        with patch.object(nyfed, "discover_latest_url", return_value=url), \
                patch.object(nyfed, "download", return_value=response) as download, \
                patch.object(nyfed, "load_workbook", wraps=nyfed.load_workbook) as parse:
            nyfed._sheets.cache_clear()
            self.assertEqual(Sync(self.app).run(list(nyfed.PROFILES)), {"updated": 14})
            self.assertEqual(download.call_count, 1)
            self.assertEqual(parse.call_count, 1)
            self.assertEqual(len(self.db.runs()), 14)

    def test_existing_archives_are_never_pruned_by_sql(self):
        old = self.root / "exports" / ("app-UNRATE-" + "a"*32)
        old.mkdir(parents=True)
        new = self.root / "exports" / ("app-UNRATE-" + "b"*32)
        new.mkdir()
        (new / ".sql-managed").touch()
        self.app.MAX_APP_EXPORTS = 0
        self.app._prune_exports()
        self.assertTrue(old.is_dir())
        self.assertFalse(new.is_dir())

    def test_identical_batch_requests_use_one_response_and_native_replay(self):
        for provider, p in ((bea, bea_fixture()), (census, census_fixture())):
            with self.subTest(provider=p["provider"]):
                sid = p["series_id"]
                batch = {}
                responses = [*p["metadata_responses"].values(), p["response"], p["response"]]
                with patch.object(provider, "request", side_effect=responses) as request:
                    for _ in range(2):
                        payload = provider.fetch(sid, p["query"]["start"], p["query"]["end"],
                                                 self.root, key="synthetic", batch=batch)
                        cid = self.db.ingest(payload)
                    self.assertEqual(request.call_count, 3 if provider is bea else 4)
                out = self.app.analyze(dict(mode="saved", run_id=cid[:24], series_id=sid,
                    start=p["query"]["start"], end=p["query"]["end"]))
                self.assertEqual(replay(self.app.results[out["id"]] / "snapshot.json")[2]["observations"],
                                 out["rows"])

    def test_prior_display_metadata_requires_the_exact_old_hash(self):
        p = fixture(self.root, "A008RL1Q225SBEA")
        p["evidence_kind"] = "live API"
        old = normalize_native(p)
        for meta in old["metadata"].values():
            meta["display_name"] = "Real nonresidential investment growth: all nonresidential fixed investment"
            meta["definition"] = meta["definition"].replace("in real nonresidential", "in real all nonresidential")
        path = self.root / "data/samples/legacy.json"
        path.parent.mkdir(parents=True)
        p["normalized_sha256"] = digest(canonical(old))
        path.write_bytes(canonical(dict(payload=p, snapshot_id=digest(canonical(p)))))
        self.assertEqual(self.db.migrate(self.root)["imported"], 1)
        p["normalized_sha256"] = "0"*64
        path.write_bytes(canonical(dict(payload=p, snapshot_id=digest(canonical(p)))))
        with self.assertRaises(ResearchError):
            replay(path)

    def test_discovery_failure_never_returns_an_old_default(self):
        from unittest.mock import Mock
        opener = Mock()
        opener.open.side_effect = ResearchError("Redirect refused")
        with self.assertRaises(ResearchError):
            nyfed.discover_latest_url(opener=opener)

    def test_refresh_without_vintage_change_does_not_fetch_observations(self):
        from datetime import date
        p = synthetic(self.root)
        p["evidence_kind"] = "live API"
        p["query"]["end"] = "2023-12-01"
        for group in p["vintages"].values():
            group["observations"][0]["request"]["parameters"]["observation_end"] = p["query"]["end"]
        self.db.ingest(p)
        self.app.offline = False
        with patch("econ_research.sync.date") as clock, patch("econ_research.sync.load_key"), \
                patch("econ_research.sync.FredClient") as client, patch("econ_research.sync.retrieve") as retrieve:
            clock.today.return_value = date(2031, 1, 1)
            client.return_value.pages.return_value = p["vintage_pages"]
            sync = Sync(self.app)
            result = sync.refresh(dict(id="UNRATE", provider="FRED"), self.root, False)
            self.assertEqual(result, "unchanged")
            retrieve.assert_not_called()
