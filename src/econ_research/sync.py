"""Bounded provider refreshes shared by the local server and one-shot CLI."""
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
from uuid import uuid4

from . import bea, bls, census, nyfed
from .catalog import indicators
from .fred import FredClient, ResearchError, choose_vintages, load_key
from .normalize import normalize, page_rows
from .pipeline import retrieve
from .revisions import compare_vintages
from .schedules import refresh_calendar


def _age(stamp):
    return (datetime.now(timezone.utc) - datetime.fromisoformat(stamp)).total_seconds()


def _signature(rows):
    return [(r["observation_date"], r["original_value"], r.get("status"), r.get("footnotes"),
             r["units"], r["seasonal_adjustment"]) for r in rows]


class Sync:
    def __init__(self, app, interval=6):
        self.app = app
        self.db = app.db
        self.interval = interval * 3600
        self.stop = threading.Event()
        self.running = False
        self.batch = {"BEA": {}, "Census": {}}
        self.report = None
        self.owner = None

    def shutdown(self):
        self.stop.set()
        if self.owner:
            with self.db.connect() as conn:
                conn.execute("DELETE FROM sync_lock WHERE owner=?", (self.owner,))

    def background(self):
        while not self.stop.is_set():
            try:
                self.run()
            except Exception:
                print("Database refresh interrupted. Existing captures are preserved.", flush=True)
            self.stop.wait(self.interval)

    def run(self, selected=None, *, force=False, calendar_only=False):
        if self.app.offline:
            raise ResearchError("Offline mode disables provider refresh.")
        owner = uuid4().hex
        with self.db.connect() as conn:
            if not conn.execute("""INSERT INTO sync_lock VALUES(1,?,?)
                    ON CONFLICT(id) DO UPDATE SET owner=excluded.owner,expires=excluded.expires
                    WHERE expires<?""", (owner, time.time()+1800, time.time())).rowcount:
                return {"busy": 1}
        self.owner = owner
        self.running = True
        self.report = None
        counts = Counter()
        summary = {}
        try:
            if not selected:
                try:
                    summary["calendar"] = refresh_calendar(self.db, self.app.root, interval=self.interval, force=force)
                except Exception as exc:
                    print(f"Calendar refresh failed ({type(exc).__name__}).", flush=True)
                    summary["calendar"] = {"schedule": "unavailable"}
                if calendar_only:
                    return summary
            ready = self.app.provider_status()
            items = [s for s in indicators() if s["analysis_supported"] and (not selected or s["id"] in selected)]
            # Fetch the shared quarterly report first. Prioritize GDP vintage comparisons.
            order = {"NY Fed": 0, "FRED": 1, "BLS": 2, "BEA": 3, "Census": 4}
            items.sort(key=lambda s: (order[s["provider"]], s["id"] != "GDPC1"))
            failures = Counter()
            for item in items:
                if self.stop.is_set():
                    break
                sid, provider = item["id"], item["provider"]
                with self.db.connect() as conn:
                    if not conn.execute("UPDATE sync_lock SET expires=? WHERE owner=?", (time.time()+1800, owner)).rowcount:
                        break
                    check = conn.execute("""SELECT checked_at FROM ingestion_log WHERE series_id=?
                        AND status IN ('updated','unchanged','failed') ORDER BY checked_at DESC LIMIT 1""", (sid,)).fetchone()
                if not ready[provider]["ready"]:
                    counts["unconfigured"] += 1
                    continue
                if not force and check and _age(check[0]) < max(self.interval, 86400 if provider == "BLS" else 0):
                    counts["recent"] += 1
                    continue
                if failures[provider] >= 3:
                    counts["deferred"] += 1
                    continue
                try:
                    # Existing connectors write raw cache files. Auto-sync keeps only verified SQL evidence.
                    with TemporaryDirectory() as scratch:
                        status = self.refresh(item, Path(scratch), force)
                    failures[provider] = 0
                except Exception as exc:
                    # Never log upstream URLs, query parameters or credential-bearing exceptions.
                    status = "failed"
                    failures[provider] += 1
                    self.db.record(sid, status, reason=type(exc).__name__)
                    print(f"{provider} {sid} refresh failed ({type(exc).__name__}).", flush=True)
                counts[status] += 1
                # BEA and Census already pace requests inside their respective connectors.
                if provider in ("FRED", "BLS"):
                    self.stop.wait(2 if provider == "FRED" else 0.5)
            return {**summary, **counts}
        finally:
            self.running = False
            self.owner = None
            for cache in self.batch.values():
                cache.clear()
            self.report = None
            with self.db.connect() as conn:
                conn.execute("DELETE FROM sync_lock WHERE owner=?", (owner,))

    def refresh(self, item, folder, force):
        sid, provider = item["id"], item["provider"]
        today = date.today()
        end = today.isoformat()
        start = max(f"{today.year-9}-01-01", item.get("minimum_reviewed_date") or "")
        env = self.app.root / ".env"
        freq = bea.PROFILES[sid].get("frequency_short", "Q") if provider == "BEA" else None
        prior = self.db.latest(sid, freq)

        def unchanged(sha, *, full=False):
            self.db.record(sid, "unchanged", prior["id"], sha, "full" if full else None)
            return "unchanged"

        def recently_verified():
            with self.db.connect() as conn:
                stamp = conn.execute("""SELECT max(checked_at) FROM ingestion_log
                    WHERE series_id=? AND capture_id=? AND status='unchanged' AND reason='full'""",
                    (sid, prior["id"])).fetchone()[0]
            return _age(stamp or prior["retrieved"]) < 7 * 86400

        if provider == "NY Fed":
            if self.report is None:
                self.report = nyfed.discover_latest_url()
            if prior:
                _, old, _ = self.db.read(prior["run_id"], header_only=True)
                url = old["response"]["request"]["base_url"]
                current = self.report if isinstance(self.report, str) else self.report["request"]["base_url"]
                if current < url:
                    raise ResearchError("Discovered an older report.")
                if not force and current == url and prior["start"] <= "2003-01-01" and recently_verified():
                    return unchanged(old["response"]["sha256"])
            if isinstance(self.report, str):
                self.report = nyfed.download(self.report)
            if (prior and current == url and prior["start"] <= "2003-01-01"
                    and old["response"]["sha256"] == self.report["sha256"]):
                return unchanged(self.report["sha256"], full=True)
            payload = nyfed.from_report(sid, "2003-01-01", end, self.report)
        elif provider == "FRED":
            client = FredClient(load_key(env), folder, force_refresh=True, series_id=sid)
            pages = client.pages("series/vintagedates", {"realtime_start":"1776-07-04","realtime_end":end}, "vintage_dates")
            dates = [d for d, _ in page_rows(pages, "vintage_dates")]
            selection = "previous,latest" if sid == "GDPC1" else "latest"
            chosen = choose_vintages(dates, selection, end)
            if prior and chosen[-1] < prior["vintage"]:
                raise ResearchError("Vintage list moved backwards.")
            if (not force and prior and prior["vintage"] == chosen[-1] and prior["start"] <= start
                    and prior["end"] >= chosen[-1] and (sid != "GDPC1" or
                    dict(self.db.latest(sid, revisions=True) or {}).get("vintage") == chosen[-1])):
                return unchanged(pages[-1]["sha256"])
            query = dict(start=start, end=end, as_of=end, selection=selection)
            payload = retrieve(client, query, "live API", native=True, vintage_pages=pages)
            if sid == "GDPC1":
                compare_vintages(normalize(payload), "validation")
        else:
            connector = {"BLS": bls, "BEA": bea, "Census": census}[provider]
            kwargs = {} if provider == "BLS" else {"env_file":env, "batch":self.batch[provider]}
            # Preserve one auditable response per current series. A changed tail triggers
            # a full bounded refresh, so benchmark revisions cannot splice incompatible bases.
            if (provider != "BLS" and prior and not force and prior["start"] <= start
                    and recently_verified()):
                overlap = max(start, f"{int(prior['latest'][:4])-1}-01-01")
                probe = connector.fetch(sid, overlap, end, folder, **kwargs)
                if overlap <= prior["latest"]:
                    old = self.db.read(prior["run_id"], start=overlap)[2]
                    if _signature(normalize(probe)["observations"]) == _signature(old["observations"]):
                        return unchanged(probe["response"]["sha256"])
            payload = connector.fetch(sid, start, end, folder, **kwargs)

        if prior and provider != "FRED":
            data = normalize(payload)
            latest = max(r["observation_date"] for r in data["observations"] if r["value"] is not None)
            if latest < prior["latest"]:
                raise ResearchError("Provider returned a shorter history.")
            old = self.db.read(prior["run_id"])[2]
            if _signature(data["observations"]) == _signature(old["observations"]) and provider != "NY Fed":
                return unchanged(payload["response"]["sha256"], full=True)
        self.db.ingest(payload, origin="updated")
        return "updated"
