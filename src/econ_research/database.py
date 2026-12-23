"""Immutable native series captures. SQLite is the query store, raw envelopes are replay evidence."""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import zlib

from .fred import ResearchError, canonical, digest, utc_now
from .normalize import normalize
from .storage import replay


def default_path(root: Path) -> Path:
    project = digest(str(root.resolve()).casefold().encode())[:12]
    return Path.home() / ".econ-research" / f"{project}.db"


SCHEMA = """
CREATE TABLE IF NOT EXISTS series(
    series_id TEXT PRIMARY KEY, provider TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS captures(
    id TEXT PRIMARY KEY, run_id TEXT UNIQUE NOT NULL,
    series_id TEXT NOT NULL REFERENCES series, frequency TEXT NOT NULL,
    start TEXT NOT NULL, end TEXT NOT NULL, latest TEXT NOT NULL,
    vintage TEXT NOT NULL, vintage_count INTEGER NOT NULL, retrieved TEXT NOT NULL,
    header BLOB NOT NULL, payload BLOB NOT NULL, manifest BLOB NOT NULL,
    manifest_hash TEXT NOT NULL, legacy INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS by_series ON captures(series_id,frequency,latest,vintage,retrieved);
CREATE TABLE IF NOT EXISTS observations(
    capture_id TEXT NOT NULL REFERENCES captures, series_id TEXT NOT NULL REFERENCES series,
    vintage_date TEXT NOT NULL, observation_date TEXT NOT NULL, value REAL,
    original_value TEXT, response_sha256 TEXT, details BLOB NOT NULL,
    PRIMARY KEY(capture_id,vintage_date,observation_date)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS by_date ON observations(series_id,observation_date,vintage_date);
CREATE VIEW IF NOT EXISTS alfred_vintages AS
    SELECT DISTINCT series_id,vintage_date,capture_id FROM observations WHERE vintage_date <> '';
CREATE VIEW IF NOT EXISTS current_observations AS
    WITH ranked AS (
        SELECT id, frequency, retrieved, vintage, row_number() OVER (
            PARTITION BY series_id,frequency ORDER BY latest DESC,vintage DESC,retrieved DESC,start,end DESC,id
        ) AS priority FROM captures WHERE legacy=0
    )
    SELECT o.series_id,c.frequency,o.observation_date,o.value,o.original_value,
           NULLIF(o.vintage_date,'') AS vintage_date,c.retrieved,o.response_sha256,o.capture_id
    FROM ranked c JOIN observations o ON o.capture_id=c.id AND o.vintage_date=c.vintage
    WHERE c.priority=1;
CREATE TABLE IF NOT EXISTS ingestion_log(
    series_id TEXT NOT NULL, checked_at TEXT NOT NULL, status TEXT NOT NULL,
    capture_id TEXT REFERENCES captures, response_sha256 TEXT, reason TEXT
);
CREATE INDEX IF NOT EXISTS last_check ON ingestion_log(series_id,checked_at);
CREATE TABLE IF NOT EXISTS imports(
    path TEXT PRIMARY KEY, modified INTEGER, size INTEGER, original_hash TEXT,
    capture_id TEXT REFERENCES captures, status TEXT
);
CREATE TABLE IF NOT EXISTS calendar_schedules(
    agency TEXT NOT NULL, year INTEGER NOT NULL, url TEXT NOT NULL, sha256 TEXT NOT NULL,
    checked TEXT NOT NULL, events BLOB NOT NULL, PRIMARY KEY(agency,year)
);
CREATE TABLE IF NOT EXISTS calendar_checks(
    agency TEXT PRIMARY KEY, attempted TEXT NOT NULL, status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_lock(id INTEGER PRIMARY KEY, owner TEXT, expires REAL);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def record(self, sid, status, capture=None, sha=None, reason=None):
        with self.connect() as db:
            db.execute("INSERT INTO ingestion_log VALUES(?,?,?,?,?,?)",
                       (sid, utc_now(), status, capture, sha, reason))

    def ingest(self, payload, *, origin="manual"):
        """Promote only validated native evidence, never a chart's derived values or date crop."""
        if payload.get("evidence_kind") != "live API":
            raise ResearchError("Only live-source evidence can enter the database.")
        source = dict(payload)
        source.pop("normalized_sha256", None)
        source.pop("view", None)
        source.pop("parent_snapshot_id", None)
        if source["schema_version"] in (3, 4):
            source.pop("analysis", None)
            source.update(schema_version=2, query={**source["query"], "selection": ",".join(sorted(source["vintages"]))})
        data = normalize(source)
        source["normalized_sha256"] = digest(canonical(data))
        raw = canonical(source)
        cid = digest(raw)
        sid = source["series_id"]
        provider = source.get("provider", "FRED")
        rows = data.pop("observations")
        vintage = max(data["selected_vintages"], default="")
        last = max(r["observation_date"] for r in rows if (r["vintage_date"] or "") == vintage and r["value"] is not None)
        meta = data["metadata"][vintage or "snapshot"]
        freq = meta.get("frequency_short") or meta["frequency"][0]
        header = canonical(data)
        values = []
        hashes = {}
        for row in rows:
            day = row["observation_date"]
            v = row["vintage_date"] or ""
            hashes.setdefault(v, {})[day] = digest(canonical(row))
            extra = {k: val for k, val in row.items() if k not in
                     ("series_id", "observation_date", "vintage_date", "value", "original_value", "response_sha256")}
            values.append((cid, sid, v, day, row["value"], row["original_value"], row["response_sha256"], canonical(extra)))
        manifest = canonical(hashes)
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO series VALUES(?,?)", (sid, provider))
            added = db.execute("INSERT OR IGNORE INTO captures VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                cid, cid[:24], sid, freq, data["query"]["start"], data["query"]["end"], last, vintage,
                len(data["selected_vintages"]), max(r["retrieved_at"] for r in rows), header, zlib.compress(raw, 2),
                manifest, digest(header + manifest), int(source["schema_version"] == 1)
            )).rowcount
            if added:
                db.executemany("INSERT INTO observations VALUES(?,?,?,?,?,?,?,?)", values)
            if added or origin != "import":
                db.execute("INSERT INTO ingestion_log VALUES(?,?,?,?,?,?)",
                           (sid, utc_now(), origin, cid, rows[-1]["response_sha256"], None))
        return cid

    def migrate(self, root: Path, *, retry_rejected=False):
        """Resume by file identity. Failed validation never replaces usable history."""
        with self.connect() as db:
            seen = {r["path"]: (r["modified"], r["size"]) for r in db.execute("SELECT * FROM imports")
                    if not (retry_rejected and r["status"] == "rejected")}
            known = {r[0]: r[1] for r in db.execute("SELECT original_hash,capture_id FROM imports WHERE capture_id IS NOT NULL")}
        counts = dict(imported=0, skipped=0, rejected=0)
        for pattern in ("data/samples/*.json", "data/revisions/*.json", "data/snapshots/*.json", "exports/*/snapshot.json"):
            for path in root.glob(pattern):
                if path.name.endswith(".reference.json") or (path.name == "snapshot.json" and
                                                             (path.parent / ".sql-managed").exists()):
                    continue
                rel = path.relative_to(root).as_posix()
                try:
                    st = path.stat()
                    identity = (st.st_mtime_ns, st.st_size)
                    if seen.get(rel) == identity:
                        continue
                    if st.st_size > 24_000_000:
                        raise ResearchError("Oversize snapshot")
                    bundle = json.loads(path.read_bytes())
                    payload = bundle["payload"]
                    original = digest(canonical(payload))
                    if original != bundle["snapshot_id"]:
                        raise ResearchError("Hash mismatch")
                    cid = known.get(original)
                    if cid or payload.get("evidence_kind") != "live API":
                        status = "skipped"
                    else:
                        _, verified, _ = replay(path)
                        if (verified["schema_version"] == 8 and
                                verified["profile"]["source_agency"] == "Federal Reserve Bank of New York"):
                            from .nyfed import PROFILES
                            profile = verified["profile"]
                            agency = PROFILES[verified["series_id"]]["source_agency"]
                            verified = {**verified, "profile": {**profile, "source_agency": agency}}
                        cid = self.ingest(verified, origin="import")
                        known[original] = cid
                        status = "imported"
                except (ResearchError, ValueError, KeyError, TypeError, IndexError, AttributeError):
                    status, original, cid = "rejected", None, None
                except OSError:
                    counts["rejected"] += 1
                    continue
                with self.connect() as db:
                    db.execute("INSERT OR REPLACE INTO imports VALUES(?,?,?,?,?,?)", (rel, *identity, original, cid, status))
                counts[status] += 1
        return counts

    def runs(self):
        with self.connect() as db:
            rows = db.execute("""
                SELECT run_id,series_id,frequency,start,end,latest,retrieved,vintage,
                    row_number() OVER (PARTITION BY series_id,frequency
                        ORDER BY latest DESC,vintage DESC,retrieved DESC,start,end DESC,id) AS rank
                FROM captures WHERE legacy=0 ORDER BY rank,latest DESC,vintage DESC,retrieved DESC
            """).fetchall()
        return [dict(id=r["run_id"], series_id=r["series_id"], name=f"SQLite {r['frequency']} through {r['latest']}",
                     database=True, current=r["rank"] == 1, frequency=r["frequency"], latest=r["latest"],
                     created_at=r["retrieved"], retrieved_at=[r["retrieved"]], start=r["start"], end=r["end"],
                     calculation="level", bundled=False) for r in rows]

    def revision_pairs(self):
        """Newest capture per distinct stored pair, retaining its original source history."""
        with self.connect() as db:
            rows = db.execute("""
                SELECT c.run_id, min(o.vintage_date) AS earlier, max(o.vintage_date) AS later
                FROM captures c JOIN observations o ON c.id = o.capture_id
                WHERE c.series_id='GDPC1' AND c.vintage_count=2
                GROUP BY c.id HAVING count(DISTINCT o.vintage_date)=2
                ORDER BY later DESC, c.latest DESC, c.retrieved DESC, c.start, c.end DESC
            """)
            pairs = {}
            for row in rows:
                pairs.setdefault((row["earlier"], row["later"]), dict(row))
            return list(pairs.values())

    def latest(self, sid, frequency=None, as_of=None, *, revisions=False):
        """As-of applies to ALFRED dates. Snapshot providers never acquire synthetic vintages."""
        with self.connect() as db:
            return db.execute("""
                SELECT c.run_id,c.id,c.start,c.end,c.latest,c.retrieved,c.frequency,
                       max(o.vintage_date) AS vintage
                FROM captures c JOIN observations o ON o.capture_id=c.id
                WHERE c.series_id=? AND (? IS NULL OR c.frequency=?)
                  AND (? IS NULL OR (o.vintage_date<>'' AND o.vintage_date<=?))
                  AND ((? AND c.vintage_count=2) OR (NOT ? AND c.legacy=0))
                GROUP BY c.id ORDER BY vintage DESC,c.latest DESC,c.retrieved DESC,c.start,c.end DESC LIMIT 1
            """, (sid, frequency, frequency, as_of, as_of, revisions, revisions)).fetchone()

    def read(self, run_id, start=None, end=None, vintage=None, *, header_only=False):
        with self.connect() as db:
            c = db.execute("SELECT * FROM captures WHERE run_id=?", (run_id,)).fetchone()
            if not c:
                raise ResearchError("Unknown database capture.")
            try:
                raw = zlib.decompress(c["payload"])
            except zlib.error:
                raise ResearchError("Stored evidence is damaged.") from None
            if digest(raw) != c["id"] or digest(c["header"] + c["manifest"]) != c["manifest_hash"]:
                raise ResearchError("Stored evidence hash mismatch.")
            data = json.loads(c["header"])
            if header_only:
                return c["id"], json.loads(raw), data
            hashes = json.loads(c["manifest"])
            left, right = start or c["start"], end or c["end"]
            if not c["start"] <= left <= right <= c["end"]:
                raise ResearchError("Dates exceed the stored range.")
            if vintage is not None and vintage not in hashes:
                raise ResearchError("Selected vintage has no saved observations.")
            rows = []
            for r in db.execute("""SELECT * FROM observations WHERE capture_id=?
                    AND observation_date BETWEEN ? AND ? AND (? IS NULL OR vintage_date=?)
                    ORDER BY vintage_date,observation_date""", (c["id"], left, right, vintage, vintage)):
                v, day = r["vintage_date"], r["observation_date"]
                row = dict(json.loads(r["details"]), series_id=r["series_id"], observation_date=day,
                           vintage_date=v or None, value=r["value"], original_value=r["original_value"],
                           response_sha256=r["response_sha256"])
                if digest(canonical(row)) != hashes.get(v, {}).get(day):
                    raise ResearchError("Stored observation hash mismatch.")
                rows.append(row)
            expected = sum(left <= day <= right for v, dates in hashes.items()
                           if vintage is None or v == vintage for day in dates)
            if len(rows) != expected or not any(r["value"] is not None for r in rows):
                raise ResearchError("Incomplete or unusable observation range.")
            data["observations"] = rows
            payload = json.loads(raw)
            if not (start or end or vintage) and digest(canonical(data)) != payload["normalized_sha256"]:
                raise ResearchError("Stored normalization does not match its evidence.")
            if vintage:
                data["metadata"] = {vintage: data["metadata"][vintage]}
                data["selected_vintages"] = [vintage]
                data["query"]["selection"] = vintage
            data["query"].update(start=left, end=right)
            return c["id"], payload, data
