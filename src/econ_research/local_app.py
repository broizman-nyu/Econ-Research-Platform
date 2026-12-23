"""Single-user localhost HTTP server and orchestration adapter for the U.S. Macroeconomic Research Platform."""
from __future__ import annotations

import argparse
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date
import errno
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import socket
import threading
import time
from urllib.parse import urlsplit
from uuid import uuid4

import openpyxl

from . import bea, bls, census, nyfed
from .calendar import calendar_payload
from .database import Database, default_path
from .sync import Sync
from .schedules import stored_calendar
from .catalog import indicators
from .comparison import (
    M3_BUSINESS_INVESTMENT,
    M3_MOM_KEY,
    comparison_data,
    comparison_svg,
    export_comparison,
    measure_key,
)
from .fred import FredClient, ResearchError, canonical, choose_vintages, digest, iso_date, load_key, utc_now
from .io_safety import atomic_write_bytes, check_env_permissions
from .learning import learning_records, series_definition
from .native import PROFILES, period_index
from .normalize import normalize, page_rows
from .outputs import chart_svg, export_outputs
from .statistics_profiles import summaries
from .pipeline import ROOT, code_identity, retrieve, retrieve_transformed
from .recession_context import recession_bands
from .revisions import compare_vintages, latest_gdpc1_revision
from .saved_pair import saved_pair_data
from .storage import replay, save_snapshot, portable_bundle
from .transformations import definitions, make_analysis_payload, transform_native
from .unit_rules import display_choices
from .views import normalize_view, selected_rows, selection_payload


def read_export(path: Path) -> bytes:
    """Read a completed local export with bounded retries for sync/AV file locks."""
    for attempt in range(3):
        try:
            return path.read_bytes()
        except PermissionError:
            if attempt < 2:
                time.sleep(0.1 * (attempt + 1))
        except OSError:
            break
    raise ResearchError(
        "Saved download is temporarily unavailable. Try downloading again; existing files are preserved."
    )


def download_bytes(folder: Path, name: str) -> bytes:
    """Build optional workbooks only on demand, from the exact selected result."""
    if not name.endswith(".xlsx") or (folder / name).is_file():
        return read_export(folder / name)
    from .excel_export import build_comparison_workbook_bytes, build_series_workbook_bytes
    from .transformations import chart_rows
    if name == "comparison.xlsx":
        return build_comparison_workbook_bytes(json.loads(read_export(folder / "comparison.json")))
    data = json.loads(read_export(folder / "normalized.json"))
    run = json.loads(read_export(folder / "run.json"))
    rows = chart_rows(data) if data["schema_version"] == 3 else None
    return build_series_workbook_bytes(data, run, chart_rows=rows)


def _runtime_versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "openpyxl": openpyxl.__version__,
    }


class JobQueueFullError(ResearchError):
    """Raised when the bounded background worker queue reaches capacity."""


class ResearchApp:
    """Stateful single-user research workspace coordinator."""

    MAX_JOBS = 32
    MAX_PENDING_JOBS = 8
    JOB_TTL_SECONDS = 300.0
    MAX_APP_EXPORTS = 128
    MAX_COMPARISON_EXPORTS = 64
    MAX_SNAPSHOTS = 256

    def __init__(self, root: Path = ROOT, *, offline: bool = False, render: bool = False, db: Database | None = None):
        self.root = root
        self.db = db
        self.sync = None
        self.offline = offline
        self.render = render
        self.runs: dict[str, Path] = {}
        self.results: dict[str, Path] = {}
        self.comparisons: dict[str, Path] = {}
        self.jobs: OrderedDict[str, dict] = OrderedDict()
        self._jobs_lock = threading.Lock()
        self._exports_lock = threading.Lock()
        self._run_cache: dict[tuple, tuple] = {}
        self._cmp_cache: dict[tuple, tuple] = {}
        self._result_dir_index: dict[str, Path] = {}
        self._disk_index_loaded = False
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="research")
        self.token = secrets.token_urlsafe(32)
        self.cookie_token = secrets.token_urlsafe(32)

    def _prune_exports(self) -> None:
        """Bound auto-generated workbench exports and view snapshots so repeated API calls cannot fill disk."""
        with self._exports_lock:
            exports_dir = self.root / "exports"
            if exports_dir.is_dir():
                app_dirs: list[tuple[int, str, Path]] = []
                cmp_dirs: list[tuple[int, str, Path]] = []
                try:
                    with os.scandir(exports_dir) as entries:
                        for entry in entries:
                            if not entry.is_dir():
                                continue
                            name = entry.name
                            if self.db and not (exports_dir / name / ".sql-managed").is_file():
                                continue
                            try:
                                mtime_ns = entry.stat().st_mtime_ns
                            except OSError:
                                continue
                            if re.fullmatch(r"app-[A-Z0-9_]+-[a-f0-9]{32}", name):
                                app_dirs.append((mtime_ns, name, exports_dir / name))
                            elif re.fullmatch(r"comparison-[a-f0-9]{32}", name):
                                cmp_dirs.append((mtime_ns, name, exports_dir / name))
                except OSError:
                    app_dirs, cmp_dirs = [], []

                if len(app_dirs) > self.MAX_APP_EXPORTS:
                    app_dirs.sort(key=lambda item: (item[0], item[1]))
                    for _, name, folder in app_dirs[: len(app_dirs) - self.MAX_APP_EXPORTS]:
                        rid = name.rsplit("-", 1)[-1]
                        self.results.pop(rid, None)
                        self._result_dir_index.pop(rid, None)
                        run_id = digest(f"exports/{name}/snapshot.json".encode())[:24]
                        self.runs.pop(run_id, None)
                        shutil.rmtree(folder, ignore_errors=True)

                if len(cmp_dirs) > self.MAX_COMPARISON_EXPORTS:
                    cmp_dirs.sort(key=lambda item: (item[0], item[1]))
                    for _, name, folder in cmp_dirs[: len(cmp_dirs) - self.MAX_COMPARISON_EXPORTS]:
                        cid = name.split("-", 1)[1]
                        self.comparisons.pop(cid, None)
                        shutil.rmtree(folder, ignore_errors=True)

            if self.db:
                return  # The original snapshot directory contains pre-migration evidence.
            snaps_dir = self.root / "data" / "snapshots"
            if snaps_dir.is_dir():
                snap_files: list[tuple[int, str, Path]] = []
                try:
                    with os.scandir(snaps_dir) as entries:
                        for entry in entries:
                            if entry.is_file() and entry.name.endswith(".json"):
                                try:
                                    snap_files.append((entry.stat().st_mtime_ns, entry.name, snaps_dir / entry.name))
                                except OSError:
                                    continue
                except OSError:
                    snap_files = []
                if len(snap_files) > self.MAX_SNAPSHOTS:
                    snap_files.sort(key=lambda item: (item[0], item[1]))
                    active_snaps = set(self.runs.values())
                    for _, _, spath in snap_files[: len(snap_files) - self.MAX_SNAPSHOTS]:
                        if spath not in active_snaps:
                            spath.unlink(missing_ok=True)

    def resolve_result(self, result_id: str) -> Path | None:
        """Locate a single-series export folder in memory or on disk across restarts."""
        if not isinstance(result_id, str) or not re.fullmatch(r"[a-f0-9]{32}", result_id):
            return None
        cached = self.results.get(result_id)
        if cached is not None and cached.is_dir():
            return cached
        indexed = self._result_dir_index.get(result_id)
        if indexed is not None and indexed.is_dir():
            self.results[result_id] = indexed
            return indexed
        exports_dir = self.root / "exports"
        if not exports_dir.is_dir():
            return None
        suffix = f"-{result_id}"
        with os.scandir(exports_dir) as entries:
            for entry in entries:
                if entry.is_dir() and entry.name.startswith("app-") and entry.name.endswith(suffix):
                    candidate = exports_dir / entry.name
                    if (candidate / "app-selection.json").is_file() and (candidate / "normalized.json").is_file():
                        self.results[result_id] = candidate
                        self._result_dir_index[result_id] = candidate
                        return candidate
        return None

    def resolve_comparison(self, comparison_id: str) -> Path | None:
        """Locate a multi-series comparison export folder in memory or on disk across restarts."""
        if not isinstance(comparison_id, str) or not re.fullmatch(r"[a-f0-9]{32}", comparison_id):
            return None
        cached = self.comparisons.get(comparison_id)
        if cached is not None and cached.is_dir():
            return cached
        candidate = self.root / "exports" / f"comparison-{comparison_id}"
        if (candidate / "comparison.json").is_file() and (candidate / "preview.svg").is_file():
            self.comparisons[comparison_id] = candidate
            return candidate
        return None

    def _index_cache_path(self) -> Path:
        return self.root / "data" / "cache" / "catalog_index.json"

    def _load_disk_index(self) -> None:
        if self._disk_index_loaded:
            return
        self._disk_index_loaded = True
        idx_path = self._index_cache_path()
        if not idx_path.is_file():
            return
        try:
            raw = json.loads(idx_path.read_bytes())
            for key_str, val in raw.get("runs", {}).items():
                rel_path, mtime_ns, size = json.loads(key_str)
                self._run_cache[(self.root / rel_path, mtime_ns, size)] = tuple(val)
            for key_str, val in raw.get("cmps", {}).items():
                rel_path, mtime_ns, size = json.loads(key_str)
                self._cmp_cache[(self.root / rel_path, mtime_ns, size)] = tuple(val)
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def _save_disk_index(self, dir_count: int) -> None:
        if dir_count < 20:
            return
        idx_path = self._index_cache_path()
        try:
            runs_out = {}
            for (path, mtime_ns, size), val in self._run_cache.items():
                try:
                    rel = path.relative_to(self.root).as_posix()
                    runs_out[json.dumps([rel, mtime_ns, size])] = list(val)
                except ValueError:
                    continue
            cmps_out = {}
            for (path, mtime_ns, size), val in self._cmp_cache.items():
                try:
                    rel = path.relative_to(self.root).as_posix()
                    cmps_out[json.dumps([rel, mtime_ns, size])] = list(val)
                except ValueError:
                    continue
            atomic_write_bytes(idx_path, canonical({"runs": runs_out, "cmps": cmps_out}))
        except OSError:
            pass

    def _parse_snapshot_entry(self, path: Path, display_name: str, rel_for_id: str, valid_ids: set[str]):
        obj = json.loads(path.read_bytes())
        payload = obj["payload"]
        if payload.get("series_id") not in valid_ids or payload.get("evidence_kind") != "live API":
            return (None, None)
        if payload.get("schema_version", 1) == 1:
            return (None, None)
        run_id = digest(rel_for_id.encode())[:24]
        if payload.get("schema_version") in (5, 6, 7, 8):
            envelopes = [payload["response"]]
        else:
            envelopes = [e for group in payload["vintages"].values() for e in group["observations"]]
        retrieved_at = sorted({e["retrieved_at"] for e in envelopes})
        start = payload.get("view", {}).get(
            "start",
            payload.get("analysis", {}).get("output_start", payload["query"]["start"]),
        )
        end = payload.get("view", {}).get(
            "end",
            payload.get("analysis", {}).get("output_end", payload["query"]["end"]),
        )
        calculation = payload.get("view", {}).get(
            "calculation",
            payload.get("analysis", {}).get("preview", "level"),
        )
        entry = dict(
            id=run_id,
            name=display_name,
            series_id=payload["series_id"],
            created_at=payload["created_at"],
            retrieved_at=retrieved_at,
            start=start,
            end=end,
            calculation=calculation,
            bundled=rel_for_id.startswith("data/samples/"),
        )
        return (run_id, entry)

    def provider_status(self) -> dict[str, dict]:
        """Return safe boolean credential/readiness status for each supported U.S. agency."""
        env_path = self.root / ".env"

        def has_key(loader) -> bool:
            try:
                loader(env_path)
                return True
            except ResearchError:
                return False

        fred_ok = False if self.offline else has_key(load_key)
        bea_ok = False if self.offline else has_key(bea.load_key)
        census_ok = False if self.offline else has_key(census.load_key)
        return {
            "FRED": {"key_required": True, "configured": fred_ok, "ready": not self.offline and fred_ok},
            "BLS": {"key_required": False, "configured": True, "ready": not self.offline},
            "BEA": {"key_required": True, "configured": bea_ok, "ready": not self.offline and bea_ok},
            "Census": {"key_required": True, "configured": census_ok, "ready": not self.offline and census_ok},
            "NY Fed": {"key_required": False, "configured": True, "ready": not self.offline},
        }

    def catalog(self) -> dict:
        self._load_disk_index()
        runs = []
        valid_ids = {*PROFILES, *bls.PROFILES, *bea.PROFILES, *census.PROFILES, *nyfed.PROFILES}
        cache_dirty = False

        # 1. Bundled baseline snapshots (tracked in data/samples/ so fresh clones work immediately)
        samples_dir = self.root / "data" / "samples"
        if samples_dir.is_dir():
            for path in sorted(samples_dir.glob("*.json")):
                try:
                    st = path.stat()
                    ckey = (path, st.st_mtime_ns, st.st_size)
                    cached = self._run_cache.get(ckey)
                    if cached is None:
                        rel_id = f"data/samples/{path.name}"
                        cached = self._parse_snapshot_entry(path, f"baseline-{path.stem}", rel_id, valid_ids)
                        self._run_cache[ckey] = cached
                    run_id, entry = cached
                    if run_id is not None:
                        self.runs[run_id] = path
                        runs.append(dict(entry))
                except (OSError, ValueError, KeyError, TypeError):
                    continue

        # 2. User-generated local saved runs in exports/
        exports_dir = self.root / "exports"
        if exports_dir.is_dir():
            with os.scandir(exports_dir) as entries:
                dir_names = sorted(e.name for e in entries if e.is_dir())
        else:
            dir_names = []
        for dname in dir_names:
            if dname.startswith("comparison-"):
                continue
            parent = exports_dir / dname
            path = parent / "snapshot.json"
            try:
                st = path.stat()
                if dname.startswith("app-"):
                    if not (parent / "app-selection.json").is_file():
                        continue
                    rid_match = re.search(r"-([a-f0-9]{32})$", dname)
                    if rid_match:
                        self._result_dir_index[rid_match[1]] = parent
                ckey = (path, st.st_mtime_ns, st.st_size)
                cached = self._run_cache.get(ckey)
                if cached is None:
                    cached = self._parse_snapshot_entry(path, dname, f"exports/{dname}/snapshot.json", valid_ids)
                    self._run_cache[ckey] = cached
                    cache_dirty = True
                run_id, entry = cached
                if run_id is None:
                    continue
                self.runs[run_id] = path
                runs.append(dict(entry))
            except (OSError, ValueError, KeyError, TypeError):
                continue

        runs.sort(
            key=lambda r: (
                not r.get("bundled", False),
                not (r["name"].startswith("t1-") and r["name"].endswith("-live")),
                r["name"],
            )
        )

        sql_runs = self.db.runs() if self.db else []
        series = self._series_coverage(sql_runs)
        if self.db:
            # Prefer the default native BEA frequency. Keep other frequencies selectable.
            sql_runs.sort(key=lambda r: (
                not r["current"], r["series_id"] in bea.PROFILES and
                r["frequency"] != bea.PROFILES[r["series_id"]].get("frequency_short", "Q")
            ))
            runs = sql_runs + runs
        saved_comparisons = []
        for dname in dir_names:
            match = re.fullmatch(r"comparison-([a-f0-9]{32})", dname)
            if not match:
                continue
            path = exports_dir / dname
            cmp_json = path / "comparison.json"
            if not cmp_json.is_file() or not (path / "preview.svg").is_file():
                continue
            try:
                st = cmp_json.stat()
                ckey = (path, st.st_mtime_ns, st.st_size)
                cached = self._cmp_cache.get(ckey)
                if cached is None:
                    item = json.loads(read_export(cmp_json))
                    release_graph = (
                        item.get("comparison_kind") == "release_data"
                        and item.get("title") == "Release indicator comparison"
                        and item.get("view") in ("indexed", "base_change")
                        and 2 <= len(item.get("series", [])) <= 6
                    )
                    m3_graph = (
                        item.get("title") == "US Durable Goods and Business Capital Investment"
                        and {series["series_id"] for series in item.get("series", [])} == M3_BUSINESS_INVESTMENT
                        and item.get("measure_type") == list(M3_MOM_KEY)
                    )
                    if not release_graph and item.get("comparison_kind") != "frequency" and not m3_graph:
                        self._cmp_cache[ckey] = (None, None)
                        cache_dirty = True
                        continue
                    cached = (match[1], dict(id=match[1], title=item["title"], saved_at=item.get("saved_at")))
                    self._cmp_cache[ckey] = cached
                    cache_dirty = True
                cid, entry = cached
                if cid is None:
                    continue
                self.comparisons[cid] = path
                saved_comparisons.append(dict(entry))
            except (ResearchError, OSError, ValueError, KeyError, TypeError):
                continue

        if cache_dirty:
            self._save_disk_index(len(dir_names))

        saved_comparisons.sort(key=lambda item: item["saved_at"] or "", reverse=True)
        return dict(
            offline=self.offline,
            today=date.today().isoformat(),
            env_warning=None if self.offline else check_env_permissions(self.root / ".env"),
            providers=self.provider_status(),
            runs=runs,
            saved_comparisons=saved_comparisons,
            series=series,
            database=self.database_status(),
        )

    @staticmethod
    def _series_coverage(sql_runs):
        series = indicators()
        if sql_runs:
            by_id = {s["id"]: s for s in series}
            for entry in sql_runs:
                sid = entry["series_id"]
                if sid in by_id and entry["current"]:
                    by_id[sid].setdefault("latest_observation", entry["latest"])
        return series

    def release_calendar(self):
        if self.db:
            data = stored_calendar(self.db, self.root)
        else:
            data = calendar_payload(self.root, [s["id"] for s in indicators()])
        series = self._series_coverage(self.db.runs() if self.db else [])
        linked = {sid for event in data["events"] for sid in event["series_ids"]}
        data["series"] = [{k: item.get(k) for k in ("id", "name", "analysis_supported", "latest_observation")}
                          for item in series if item["id"] in linked]
        data.update(automatic=bool(self.sync), offline=self.offline,
                    interval_hours=self.sync.interval // 3600 if self.sync else None)
        return data

    def database_status(self):
        if not self.db:
            return None
        with self.db.connect() as conn:
            row = conn.execute("""SELECT count(DISTINCT series_id), max(retrieved),
                (SELECT max(checked_at) FROM ingestion_log WHERE status IN ('updated','unchanged','failed'))
                FROM captures WHERE legacy=0""").fetchone()
            errors = conn.execute("""SELECT count(*) FROM (
                SELECT status,row_number() OVER (PARTITION BY series_id ORDER BY checked_at DESC) AS rank
                FROM ingestion_log WHERE status IN ('updated','unchanged','failed')
            ) WHERE rank=1 AND status='failed'""").fetchone()[0]
        return dict(series=row[0], retrieved=row[1], checked=row[2], failures=errors,
                    automatic=bool(self.sync), running=bool(self.sync and self.sync.running))

    def revisions(self, pair=None):
        if self.db:
            pairs = self.db.revision_pairs()
            if pairs:
                saved = next((r for r in pairs if r["run_id"] == pair), None) if pair else pairs[0]
                if saved is None:
                    raise ResearchError("Unknown GDP vintage pair.")
                cid, _, data = self.db.read(saved["run_id"])
                return dict(compare_vintages(data, cid), pairs=pairs, selected_pair=saved["run_id"])
        return latest_gdpc1_revision(self.root)

    def source(self, run_id: str, *, header_only=False):
        if self.db and run_id not in self.runs:
            return self.db.read(run_id, header_only=header_only)
        path = self.runs.get(run_id)
        if path is None:
            raise ResearchError("Saved run is unavailable. Refresh the saved-run list.")
        return replay(path)

    def open_request(self, request: dict) -> dict:
        if "as_of" not in request:
            return self.describe(request.get("run_id"))
        sid = request.get("series_id")
        if not self.db or sid not in PROFILES:
            raise ResearchError("Choose a stored FRED series for an as-of search.")
        bound = iso_date(request["as_of"])
        capture = self.db.latest(sid, as_of=bound)
        if not capture:
            raise ResearchError("No stored ALFRED vintage on or before that date.")
        result = self.describe(capture["run_id"])
        result["selected_vintages"] = [capture["vintage"]]
        return result

    def describe(self, run_id: str) -> dict:
        _, payload, data = self.source(run_id, header_only=True)
        if payload.get("schema_version") in (5, 6, 7, 8):
            return dict(
                run_id=run_id,
                series_id=data["series_id"],
                provider=payload["provider"],
                source_frequency=data["metadata"]["snapshot"].get("frequency_short"),
                start=data["query"]["start"],
                end=data["query"]["end"],
                input_start=payload["query"]["start"],
                input_end=payload["query"]["end"],
                selected_vintages=[],
                saved_vintages=[],
                available_vintages=[],
                as_of=None,
                calculation="level",
            )
        return dict(
            run_id=run_id,
            series_id=data["series_id"],
            start=data["query"]["start"],
            end=data["query"]["end"],
            input_start=payload["query"]["start"],
            input_end=payload["query"]["end"],
            selected_vintages=data["selected_vintages"],
            saved_vintages=sorted(data["metadata"]),
            available_vintages=data["available_vintages"],
            as_of=payload["query"]["as_of"],
            calculation=payload.get("view", {}).get("calculation", data.get("analysis", {}).get("preview", "level")),
        )

    def client(self, sid: str) -> FredClient:
        if self.offline:
            raise ResearchError("Offline mode: fresh retrieval is disabled. Open a saved run.")
        return FredClient(load_key(self.root / ".env"), self.root / "data", force_refresh=True, series_id=sid)

    def fresh_dates(self, sid: str) -> dict:
        if sid not in PROFILES:
            raise ResearchError("Select a reviewed series.")
        as_of = date.today().isoformat()
        pages = self.client(sid).pages(
            "series/vintagedates",
            {"realtime_start": "1776-07-04", "realtime_end": as_of},
            "vintage_dates",
        )
        dates = [v for v, _ in page_rows(pages, "vintage_dates")]
        choose_vintages(dates, "latest", as_of)
        return dict(series_id=sid, available_vintages=dates, saved_vintages=[], as_of=as_of)

    def refresh_gdp_revision(self, request: dict) -> dict:
        """Execute an explicit live ALFRED GDPC1 request and validate before saving."""
        if request:
            raise ResearchError("GDP revision refresh takes no series or date overrides.")
        as_of = date.today().isoformat()
        query = dict(start="2019-01-01", end=as_of, as_of=as_of, selection="previous,latest")
        payload = retrieve(self.client("GDPC1"), query, "live API", native=True)
        if payload.get("evidence_kind") != "live API" or payload.get("schema_version") != 2:
            raise ResearchError("GDP revision refresh did not return native live evidence.")
        compare_vintages(normalize(payload), "pre-save validation")
        saved, normalized = save_snapshot(payload, self.root / "data/revisions")
        snapshot_id, _, checked = replay(saved)
        if checked != normalized:
            raise ResearchError("Saved GDP revision refresh did not reproduce.")
        report = compare_vintages(checked, snapshot_id)
        if self.db:
            self.db.ingest(payload)
        report["refresh_checked_at"] = utc_now()
        report["refresh_note"] = (
            f"Latest returned GDPC1 change date: {report['later_vintage']}. "
            "A BEA publication does not establish FRED/ALFRED availability."
        )
        return report

    def analyze(self, request: dict) -> dict:
        sid = request.get("series_id")
        if sid in bls.PROFILES or sid in bea.PROFILES or sid in census.PROFILES or sid in nyfed.PROFILES:
            return self.analyze_provider(request)
        if sid not in PROFILES:
            raise ResearchError("Catalog-only indicator: retrieval and analysis are not implemented.")

        start, end = iso_date(request.get("start")), iso_date(request.get("end"))
        if start > end:
            raise ResearchError("Start date must be on or before end date.")
        try:
            period_index(start, PROFILES[sid]["frequency_short"])
        except ResearchError:
            raise ResearchError(
                "Start must be the first day of a month; GDP requires January, April, July or October 1."
            ) from None

        calc = request.get("calculation", "level")
        if calc != "level" and calc not in definitions(sid):
            raise ResearchError("Calculation is not supported for this series.")

        mode = request.get("mode")
        sql = self.db and mode == "saved" and request.get("run_id") not in self.runs
        vintage = request.get("vintage", "latest")
        if mode == "fresh":
            query = dict(start=start, end=end, as_of=date.today().isoformat(), selection=vintage)
            client = self.client(sid)
            payload = (
                retrieve(client, query, "live API", native=True)
                if calc == "level"
                else retrieve_transformed(client, query, calc, calc)
            )
            parent_path, _ = save_snapshot(payload, self.root / "data/snapshots")
            parent_id, payload, _ = replay(parent_path)
            if self.db:
                self.db.ingest(payload)
        elif mode == "saved":
            parent_id, payload, header = self.source(request.get("run_id"), header_only=True)
            if payload["series_id"] != sid:
                raise ResearchError("Saved run belongs to a different series. Open a matching saved run.")
        else:
            raise ResearchError("Choose saved data or an explicit fresh retrieval.")

        available = (header["available_vintages"] if sql else
                     [v for v, _ in page_rows(payload["vintage_pages"], "vintage_dates")])
        chosen = choose_vintages(available, vintage, payload["query"]["as_of"])
        if len(chosen) != 1:
            raise ResearchError("Select one vintage per chart and download.")

        view = selection_payload(payload, parent_id, start, end, chosen[0], calc)
        bundle = None
        if sql:
            selected = chosen[0]
            if calc == "level":
                _, _, data = self.db.read(request["run_id"], start, end, selected)
            else:
                # Include the native lag history so a cropped chart replays identically.
                _, _, native = self.db.read(request["run_id"], vintage=selected)
                analysis = make_analysis_payload(view, start, end, [calc], calc, parent_snapshot_id=parent_id)
                if not native["query"]["start"] <= start <= end <= native["query"]["end"]:
                    raise ResearchError("Dates exceed the stored range.")
                data = transform_native(native, analysis["analysis"])
            snapshot_id, bundle = portable_bundle(view, data)
            frozen = bundle["payload"]
        else:
            snapshot, data = save_snapshot(view, self.root / "data/snapshots")
            snapshot_id, frozen, checked = replay(snapshot)
            if checked != data:
                raise ResearchError("Saved selection did not reproduce.")

        result_id = uuid4().hex
        output = self.root / "exports" / f"app-{sid}-{result_id}"
        run = dict(
            schema_version=4,
            series_id=sid,
            command=f"app-{mode}",
            evidence_kind=payload["evidence_kind"],
            question="Inspect selected series, dates, vintage and calculation.",
            snapshot_id=snapshot_id,
            **({} if bundle else {"snapshot_file": str(snapshot.resolve())}),
            normalized_sha256=frozen["normalized_sha256"],
            started_at=utc_now(),
            runtime_versions=_runtime_versions(),
            source_sha256=code_identity()["source_sha256"],
            query=data["query"],
            selected_vintages=data["selected_vintages"],
            observations=len(data["observations"]),
            replay_network_access=False,
            selection=view["view"],
            data_origin=mode,
        )
        if data.get("schema_version") == 3:
            run.update(
                analysis=data["analysis"],
                source_query=data["source_query"],
                source_observations=len(data["source_observations"]),
                derived_observations=len(data["derived_observations"]),
                derived_sha256=data["derived_sha256"],
            )

        export_outputs(data, run, output, xlsx=self.db is None, render=self.render, bundle=bundle)
        if self.db:
            atomic_write_bytes(output / ".sql-managed", b"")
        rows = selected_rows(data)
        meta = data["metadata"][chosen[0]]
        spec = definitions(sid).get(calc)
        missing = sum(r["value"] is None for r in rows)
        insufficient = sum(r.get("status") == "insufficient_history" for r in rows)
        notes = []
        if missing:
            notes.append(f"{missing} missing values remain blank; chart lines break at gaps.")
        if insufficient:
            notes.append(
                f"{insufficient} calculations lack preceding observations in this snapshot. "
                "Fetch fresh data explicitly to retrieve the required history."
            )

        saved_run_id = digest((output / "snapshot.json").relative_to(self.root).as_posix().encode())[:24]
        concept_group = next((item.get("concept_group") for item in indicators() if item["id"] == sid), None)
        result = dict(
            id=result_id,
            saved_run_id=saved_run_id,
            concept_group=concept_group,
            measure_kind=meta.get("measure_kind", "native level"),
            series_id=sid,
            title=meta["title"],
            calculation=calc,
            label=spec["label"] if spec else meta.get("display_label", "Original level"),
            units=spec["units"] if spec else meta["units"],
            frequency=meta["frequency"],
            seasonal_adjustment=meta["seasonal_adjustment"],
            annual_rate_convention=(
                spec["annual_rate_convention"] if calc == "qoq_annualized_pct" else meta.get("annual_rate_convention")
            ),
            vintage=chosen[0],
            start=start,
            end=end,
            origin=mode,
            retrieved_at=sorted({r["retrieved_at"] for r in data["observations"]}),
            rows=rows,
            learning=learning_records(data),
            definition=series_definition(sid),
            svg=chart_svg(data),
            explanation=(
                f"{spec['formula']}; lag {spec['lag_periods']} native periods. "
                "Each vintage is calculated independently. Missing required inputs stay missing."
                if spec
                else "Original published source observations. No calculation or frequency conversion."
            ),
            methodology_url=spec["methodology_url"] if spec else meta["source_url"],
            source_url=meta["source_url"],
            source_agency=meta["source_agency"],
            notes=notes,
            details=dict(
                snapshot_id=snapshot_id,
                parent_snapshot_id=parent_id,
                output_folder=output.relative_to(self.root).as_posix(),
                selection=view["view"],
                methods=data["methods"],
                metadata=meta,
                publication_timestamp=None,
            ),
            downloads=dict(excel=f"/download/{result_id}/excel", csv=f"/download/{result_id}/csv"),
        )
        for field in ("population", "group_scheme", "group_label", "group_reference"):
            if meta.get(field):
                result[field] = meta[field]
        result["statistics"] = summaries(result)
        result["comparison_measure_key"] = list(measure_key(result))
        atomic_write_bytes(output / "app-selection.json", canonical(result))
        self.results[result_id] = output
        self.runs[saved_run_id] = output / "snapshot.json"
        self._prune_exports()
        return result

    def analyze_provider(self, request: dict) -> dict:
        """Analyze direct BLS, BEA, Census, or NY Fed series from live API or saved snapshot."""
        sid = request["series_id"]
        start = request.get("start")
        end = request.get("end")

        if sid in nyfed.PROFILES:
            connector, provider = nyfed, "NY Fed"
        elif sid in census.PROFILES:
            connector, provider = census, "Census"
        elif sid in bea.PROFILES:
            connector, provider = bea, "BEA"
        else:
            connector, provider = bls, "BLS"

        freq_kw = {"frequency": request.get("source_frequency")} if provider == "BEA" else {}
        connector.validate_query(sid, start, end, **freq_kw)

        if request.get("calculation", "level") != "level" or request.get("vintage", "snapshot") != "snapshot":
            raise ResearchError(
                f"{provider} supports native levels and retrieval snapshots only; historical vintages are unavailable."
            )

        mode = request.get("mode")
        if mode == "fresh":
            if self.offline:
                raise ResearchError("Offline mode: fresh retrieval is disabled.")
            env_kw = {"env_file": self.root / ".env"} if provider in ("BEA", "Census") else {}
            payload = connector.fetch(sid, start, end, self.root / "data", **env_kw, **freq_kw)
            parent_id = None
        elif mode == "saved":
            if self.db and request.get("run_id") not in self.runs:
                parent_id, payload, data = self.db.read(request["run_id"], start, end)
            else:
                parent_id, payload, _ = self.source(request.get("run_id"))
            if payload.get("provider") != provider or payload["series_id"] != sid:
                raise ResearchError("Saved run belongs to a different provider or series.")
            expected_freq = payload.get("native_frequency", payload["profile"].get("frequency_short", "Q"))
            if provider == "BEA" and request.get("source_frequency") and request["source_frequency"] != expected_freq:
                raise ResearchError(
                    "Saved BEA run has a different native frequency. Choose a matching saved run or retrieve fresh data."
                )
            payload = deepcopy(payload)
            payload.pop("normalized_sha256", None)
            payload["view"] = dict(start=start, end=end)
            payload["parent_snapshot_id"] = parent_id
        else:
            raise ResearchError("Choose saved data or an explicit fresh retrieval.")

        bundle = None
        if self.db and mode == "saved" and request.get("run_id") not in self.runs:
            snapshot_id, bundle = portable_bundle(payload, data)
            frozen = bundle["payload"]
        else:
            snapshot, data = save_snapshot(payload, self.root / "data/snapshots")
            snapshot_id, frozen, checked = replay(snapshot)
            if checked != data:
                raise ResearchError("Saved selection did not reproduce.")
            if self.db and mode == "fresh":
                self.db.ingest(payload)

        result_id = uuid4().hex
        output = self.root / "exports" / f"app-{sid}-{result_id}"
        run = dict(
            schema_version=payload["schema_version"],
            series_id=sid,
            provider=provider,
            command=f"app-{mode}",
            evidence_kind=payload["evidence_kind"],
            snapshot_id=snapshot_id,
            **({} if bundle else {"snapshot_file": str(snapshot.resolve())}),
            normalized_sha256=frozen["normalized_sha256"],
            started_at=utc_now(),
            source_sha256=code_identity()["source_sha256"],
            query=data["query"],
            selected_vintages=[],
            runtime_versions=_runtime_versions(),
            observations=len(data["observations"]),
            data_origin=mode,
            replay_network_access=False,
        )
        export_outputs(data, run, output, xlsx=self.db is None, render=self.render, bundle=bundle)
        if self.db:
            atomic_write_bytes(output / ".sql-managed", b"")

        meta = data["metadata"]["snapshot"]
        rows = data["observations"]
        saved_run_id = digest((output / "snapshot.json").relative_to(self.root).as_posix().encode())[:24]
        concept_group = next((item.get("concept_group") for item in indicators() if item["id"] == sid), None)
        display_label = (
            "Source-published calculation"
            if meta.get("measure_kind") == "source-published calculation"
            else "Original level"
        )
        result = dict(
            id=result_id,
            saved_run_id=saved_run_id,
            concept_group=concept_group,
            measure_kind=meta.get("measure_kind", "native level"),
            series_id=sid,
            provider=provider,
            title=meta["title"],
            calculation="level",
            label=display_label,
            units=meta["units"],
            frequency=meta["frequency"],
            seasonal_adjustment=meta["seasonal_adjustment"],
            annual_rate_convention=meta.get("annual_rate_convention"),
            vintage=None,
            start=start,
            end=end,
            origin=mode,
            retrieved_at=[payload["response"]["retrieved_at"]],
            rows=rows,
            learning=learning_records(data),
            definition=dict(category=meta.get("category", "Labor"), definition=meta["definition"]),
            svg=chart_svg(data),
            explanation=meta["definition"],
            methodology_url=meta["methodology_url"],
            source_url=meta["source_url"],
            source_agency=meta["source_agency"],
            notes=[data["methods"]["vintages"]],
            details=dict(
                snapshot_id=snapshot_id,
                parent_snapshot_id=parent_id,
                output_folder=output.relative_to(self.root).as_posix(),
                methods=data["methods"],
                metadata=meta,
                publication_timestamp=None,
            ),
            downloads=dict(excel=f"/download/{result_id}/excel", csv=f"/download/{result_id}/csv"),
        )
        for field in ("population", "group_scheme", "group_label", "group_reference"):
            if meta.get(field):
                result[field] = meta[field]
        result["statistics"] = summaries(result)
        result["comparison_measure_key"] = list(measure_key(result))
        atomic_write_bytes(output / "app-selection.json", canonical(result))
        self.results[result_id] = output
        self.runs[saved_run_id] = output / "snapshot.json"
        self._prune_exports()
        return result

    analyze_bls = analyze_provider

    def compare(self, request: dict) -> dict:
        ids = request.get("result_ids")
        min_count = 1 if "frequency_options" in request else 2
        if (
            not isinstance(ids, list)
            or not (min_count <= len(ids) <= 6)
            or any(not isinstance(x, str) for x in ids)
        ):
            raise ResearchError("Choose 2 to 6 displayed indicators for one graph.")
        if len(ids) != len(set(ids)):
            raise ResearchError("A selected result is unavailable. Display the indicators again.")
        resolved_dirs = [self.resolve_result(x) for x in ids]
        if any(d is None for d in resolved_dirs):
            raise ResearchError("A selected result is unavailable. Display the indicators again.")

        results = [json.loads(read_export(d / "app-selection.json")) for d in resolved_dirs]
        if "frequency_options" in request:
            from .frequency_comparison import configured_comparison
            data = configured_comparison(
                results,
                request["frequency_options"],
                request.get("common_frequency", "native"),
                request.get("partial_periods", False),
            )
            data["saved_at"] = utc_now()
        else:
            data = comparison_data(
                results,
                selected_date=request.get("selected_date"),
                view=request.get("view", "level"),
                base_date=request.get("base_date"),
            )

        if data["view"] in ("indexed", "base_change"):
            data.update(title="Release indicator comparison", comparison_kind="release_data", saved_at=utc_now())

        bands = (
            recession_bands(
                data["rows"][0]["observation_date"],
                data["rows"][-1]["observation_date"],
                "Quarterly",
            )
            if data.get("measure_type")
            == ("source-published calculation", "BEA real nonresidential investment annualized quarter-over-quarter growth")
            else []
        )
        if (
            {item["series_id"] for item in data["series"]} == M3_BUSINESS_INVESTMENT
            and data.get("measure_type") == M3_MOM_KEY
        ):
            bands = recession_bands(
                data["rows"][0]["observation_date"],
                data["rows"][-1]["observation_date"],
                "Monthly",
            )
            data["saved_at"] = utc_now()

        comparison_id = uuid4().hex
        output = self.root / "exports" / f"comparison-{comparison_id}"
        export_comparison(data, output, recession_bands=bands, xlsx=self.db is None)
        if self.db:
            atomic_write_bytes(output / ".sql-managed", b"")
        self.comparisons[comparison_id] = output
        self._prune_exports()
        return dict(
            id=comparison_id,
            **data,
            svg=comparison_svg(data, recession_bands=bands),
            downloads=dict(
                excel=f"/download/{comparison_id}/excel",
                csv=f"/download/{comparison_id}/csv",
                native_csv=f"/download/{comparison_id}/native-csv" if data.get("native_rows") else None,
            ),
        )

    def open_comparison(self, request: dict) -> dict:
        comparison_id = request.get("comparison_id")
        if not isinstance(comparison_id, str) or not re.fullmatch(r"[a-f0-9]{32}", comparison_id):
            raise ResearchError("Choose a saved comparison.")
        path = self.resolve_comparison(comparison_id)
        if path is None:
            raise ResearchError("Saved comparison is unavailable.")
        data = json.loads(read_export(path / "comparison.json"))
        valid_titles = (
            "US Durable Goods and Business Capital Investment",
            "Release indicator comparison",
            "Frequency and transformation comparison",
        )
        if data.get("title") not in valid_titles:
            raise ResearchError("Saved comparison identity mismatch.")
        return dict(
            id=comparison_id,
            **data,
            svg=read_export(path / "preview.svg").decode("utf-8"),
            downloads=dict(
                excel=f"/download/{comparison_id}/excel",
                csv=f"/download/{comparison_id}/csv",
                native_csv=f"/download/{comparison_id}/native-csv" if data.get("native_rows") else None,
            ),
        )

    def pair_run(self, run_id: str) -> dict:
        if not self.db and run_id not in self.runs:
            self.catalog()
        snapshot_id, payload, data = self.source(run_id, header_only=True)
        if payload.get("evidence_kind") != "live API":
            raise ResearchError("Only saved live-source runs can be compared.")
        metadata = data["metadata"]
        vintages = ["snapshot"] if payload.get("schema_version") in (5, 6, 7, 8) else sorted(metadata)
        return dict(
            run_id=run_id,
            series_id=payload["series_id"],
            saved_vintages=vintages,
            unit_choices={v: display_choices(payload["series_id"], metadata[v]["units"]) for v in vintages},
            start=data["query"]["start"],
            end=data["query"]["end"],
            snapshot_id=snapshot_id,
        )

    def compare_saved_pair(self, request: dict) -> dict:
        choices = request.get("selections")
        if not isinstance(choices, list) or len(choices) != 2 or any(not isinstance(c, dict) for c in choices):
            raise ResearchError("Choose exactly two saved series.")
        catalog_by_id = {item["id"]: item for item in indicators()}
        selections = []
        for choice in choices:
            run_id, vintage = choice.get("run_id"), choice.get("vintage")
            if not isinstance(run_id, str) or not isinstance(vintage, str):
                raise ResearchError("Choose a saved run and its saved vintage for each series.")
            if not self.db and run_id not in self.runs:
                self.catalog()
            from_sql = self.db and run_id not in self.runs
            if from_sql:
                snapshot_id, payload, data = self.db.read(run_id, vintage=None if vintage == "snapshot" else vintage)
            else:
                snapshot_id, payload, data = self.source(run_id)
            sid = payload["series_id"]
            if payload.get("evidence_kind") != "live API" or not catalog_by_id.get(sid, {}).get("analysis_supported"):
                raise ResearchError("Choose a supported saved live-source series.")
            if payload.get("schema_version") in (5, 6, 7, 8):
                if vintage != "snapshot":
                    raise ResearchError("This provider has retrieval snapshots, not historical vintages.")
                meta = data["metadata"]["snapshot"]
                chosen = data
                vintage_date = None
                vintage_kind = "retrieval snapshot (no historical vintage)"
            else:
                if vintage not in data["metadata"]:
                    raise ResearchError("This vintage has no saved observations; choose a retrieved vintage.")
                if from_sql:
                    chosen = data
                else:
                    view = selection_payload(payload, snapshot_id, payload["query"]["start"],
                                             payload["query"]["end"], vintage, "level")
                    chosen = normalize_view(view)
                meta = chosen["metadata"][vintage]
                vintage_date = vintage
                vintage_kind = "ALFRED series change date"
            selections.append(
                dict(
                    series_id=sid,
                    title=meta["title"],
                    units=meta["units"],
                    frequency=meta["frequency"],
                    concept_group=catalog_by_id[sid].get("concept_group"),
                    measure_kind=meta.get("measure_kind", "native level"),
                    seasonal_adjustment=meta.get("seasonal_adjustment"),
                    annual_rate_convention=meta.get("annual_rate_convention"),
                    vintage=vintage_date,
                    vintage_kind=vintage_kind,
                    snapshot_id=snapshot_id,
                    retrieved_at=sorted({row["retrieved_at"] for row in chosen["observations"]}),
                    source_agency=meta["source_agency"],
                    source_url=meta["source_url"],
                    saved_start=chosen["query"]["start"],
                    saved_end=chosen["query"]["end"],
                    rows=chosen["observations"],
                )
            )
        if not isinstance(request.get("show_recessions", False), bool):
            raise ResearchError("Recession overlay selection must be true or false.")
        return saved_pair_data(
            selections,
            request.get("start"),
            request.get("end"),
            request.get("base_date"),
            request.get("show_recessions", False),
            request.get("conversion_methods"),
            request.get("display_units"),
        )

    def _prune_jobs_unlocked(self, *, keep_id: str | None = None) -> None:
        now = time.monotonic()
        for old_id in list(self.jobs.keys()):
            if old_id == keep_id:
                continue
            entry = self.jobs[old_id]
            if entry.get("status") != "working" and (now - entry.get("_ts", now)) > self.JOB_TTL_SECONDS:
                del self.jobs[old_id]
        if len(self.jobs) > self.MAX_JOBS:
            for old_id in list(self.jobs.keys()):
                if len(self.jobs) <= self.MAX_JOBS:
                    break
                if old_id != keep_id and self.jobs[old_id].get("status") != "working":
                    del self.jobs[old_id]

    def _record_job(self, job_id: str, state: dict) -> None:
        with self._jobs_lock:
            self.jobs[job_id] = {**state, "_ts": time.monotonic()}
            self._prune_jobs_unlocked(keep_id=job_id)

    def submit(self, function, request: dict) -> dict:
        job_id = uuid4().hex
        with self._jobs_lock:
            self._prune_jobs_unlocked()
            pending = sum(1 for item in self.jobs.values() if item.get("status") == "working")
            if pending >= self.MAX_PENDING_JOBS:
                raise JobQueueFullError(
                    "Too many concurrent analysis jobs are queued. Wait for active operations to complete."
                )
            self.jobs[job_id] = dict(status="working", _ts=time.monotonic())
            self._prune_jobs_unlocked(keep_id=job_id)

        def work():
            try:
                self._record_job(job_id, dict(status="complete", result=function(request)))
            except ResearchError as exc:
                self._record_job(job_id, dict(status="failed", message=str(exc)))
            except Exception:
                self._record_job(
                    job_id,
                    dict(
                        status="failed",
                        message=(
                            "Local processing failed. Verify the selected inputs and local setup; "
                            "existing snapshots and exports are preserved."
                        ),
                    ),
                )

        self.executor.submit(work)
        return dict(job_id=job_id)


class ResearchHTTPServer(ThreadingHTTPServer):
    """Exclusive-port loopback server preventing dual-listener collisions on Windows."""

    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


STATIC_ROUTES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/app.js": "app.js",
    "/app.css": "app.css",
    "/presentation.js": "presentation.js",
    "/frequency.html": "frequency.html",
    "/frequency.js": "frequency.js",
    "/frequency-controls.js": "frequency-controls.js",
    "/calendar.html": "calendar.html",
    "/calendar.js": "calendar.js",
    "/release-data.html": "release-data.html",
    "/release-data.js": "release-data.js",
    "/revisions.html": "revisions.html",
    "/revisions.js": "revisions.js",
    "/saved-pair.html": "saved-pair.html",
    "/saved-pair.js": "saved-pair.js",
}

CONTENT_TYPES = {
    "html": "text/html; charset=utf-8",
    "js": "text/javascript; charset=utf-8",
    "css": "text/css; charset=utf-8",
}


DEFAULT_PORT = 8765


def server_for(app: ResearchApp, port: int = DEFAULT_PORT) -> ResearchHTTPServer:
    assets = ROOT / "apps/local"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Suppress default stderr logging to prevent accidental URL/header leakage.

        def host_allowed(self) -> bool:
            hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            origin = self.headers.get("Origin")
            return (
                self.headers.get("Host") in hosts
                and (origin is None or origin in {f"http://{h}" for h in hosts})
                and self.headers.get("Sec-Fetch-Site") not in ("cross-site",)
            )

        def has_valid_header_token(self) -> bool:
            provided = self.headers.get("X-Research-Token", "")
            return bool(provided) and secrets.compare_digest(provided, app.token)

        def has_valid_cookie(self) -> bool:
            raw_cookie = self.headers.get("Cookie", "")
            if not raw_cookie:
                return False
            jar = SimpleCookie()
            try:
                jar.load(raw_cookie)
            except CookieError:
                return False
            morsel = jar.get("econ_research_session")
            return morsel is not None and secrets.compare_digest(morsel.value, app.cookie_token)

        def allowed(self, *, require_auth: bool = True, post: bool = False) -> bool:
            if not self.host_allowed():
                return False
            if not require_auth:
                return True
            if post:
                return self.has_valid_header_token()
            return self.has_valid_header_token() or self.has_valid_cookie()

        def send(
            self,
            value,
            content_type: str = "application/json",
            status: int = 200,
            filename: str | None = None,
            set_session_cookie: bool = False,
        ):
            body = canonical(value) if isinstance(value, (dict, list)) else value
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            )
            if set_session_cookie:
                self.send_header(
                    "Set-Cookie",
                    f"econ_research_session={app.cookie_token}; HttpOnly; SameSite=Strict; Path=/",
                )
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            try:
                self.wfile.write(body)
            except ConnectionError:
                pass

        def do_GET(self):
            if not self.host_allowed():
                return self.send({"message": "Local requests only."}, status=403)
            path = urlsplit(self.path).path

            # Static HTML/JS/CSS shell assets load first so the browser can extract `#token=<secret>`
            if path in STATIC_ROUTES:
                name = STATIC_ROUTES[path]
                ext = name.rsplit(".", 1)[1]
                return self.send((assets / name).read_bytes(), CONTENT_TYPES[ext])

            # All data, job, and export download routes require bearer token or authenticated session cookie
            if not self.allowed(require_auth=True, post=False):
                return self.send(
                    {"message": "Session authentication required. Open the authenticated URL printed in the console."},
                    status=403,
                )
            mint_cookie = self.has_valid_header_token() and not self.has_valid_cookie()

            if path == "/api/database":
                return self.send(app.database_status() or {}, set_session_cookie=mint_cookie)
            if path == "/api/catalog":
                return self.send(app.catalog(), set_session_cookie=mint_cookie)
            if path == "/api/calendar":
                try:
                    return self.send(
                        app.release_calendar(),
                        set_session_cookie=mint_cookie,
                    )
                except (ResearchError, ValueError, KeyError, OSError) as exc:
                    return self.send({"message": f"Release calendar validation failed: {exc}"}, status=500)
            if path == "/api/revisions":
                try:
                    from urllib.parse import parse_qs
                    pair = parse_qs(urlsplit(self.path).query).get("pair", [None])[0]
                    return self.send(app.revisions(pair), set_session_cookie=mint_cookie)
                except ResearchError as exc:
                    return self.send({"message": str(exc)}, status=404)

            pair_run = re.fullmatch(r"/api/pair-run/([a-f0-9]{24})", path)
            if pair_run:
                try:
                    return self.send(app.pair_run(pair_run[1]), set_session_cookie=mint_cookie)
                except ResearchError as exc:
                    return self.send({"message": str(exc)}, status=404)

            if path.startswith("/api/jobs/"):
                job_id = path.rsplit("/", 1)[1]
                with app._jobs_lock:
                    app._prune_jobs_unlocked(keep_id=job_id)
                    raw_state = app.jobs.get(job_id)
                    job_state = (
                        {k: v for k, v in raw_state.items() if not k.startswith("_")}
                        if raw_state is not None
                        else {"status": "failed", "message": "Unknown operation."}
                    )
                return self.send(job_state, set_session_cookie=mint_cookie)

            match = re.fullmatch(r"/download/([a-f0-9]{32})/(excel|csv|native-csv)", path)
            if match:
                comparison = app.resolve_comparison(match[1])
                if comparison:
                    name = (
                        "comparison.xlsx"
                        if match[2] == "excel"
                        else "comparison-native.csv"
                        if match[2] == "native-csv"
                        else "comparison.csv"
                    )
                    mime = (
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                        if match[2] == "excel"
                        else "text/csv; charset=utf-8"
                    )
                    try:
                        return self.send(
                            download_bytes(comparison, name),
                            mime,
                            filename=name,
                            set_session_cookie=mint_cookie,
                        )
                    except ResearchError as exc:
                        return self.send({"message": str(exc)}, status=503)

                output = app.resolve_result(match[1])
                if output:
                    if match[2] == "native-csv":
                        return self.send({"message": "Native comparison CSV is unavailable."}, status=404)
                    try:
                        data = json.loads(read_export(output / "normalized.json"))
                        name = (
                            f"{data['series_id']}.xlsx"
                            if match[2] == "excel"
                            else "derived.csv"
                            if data.get("schema_version") == 3
                            else "observations.csv"
                        )
                        mime = (
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                            if match[2] == "excel"
                            else "text/csv; charset=utf-8"
                        )
                        download_name = f"{data['series_id']}-{match[2]}{Path(name).suffix}"
                        return self.send(
                            download_bytes(output, name),
                            mime,
                            filename=download_name,
                            set_session_cookie=mint_cookie,
                        )
                    except ResearchError as exc:
                        return self.send({"message": str(exc)}, status=503)

            self.send({"message": "Not found."}, status=404)

        def do_POST(self):
            if not self.allowed(require_auth=True, post=True):
                return self.send({"message": "Local request authorization failed."}, status=403)
            mint_cookie = not self.has_valid_cookie()
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not (0 < length <= 16384) or self.headers.get("Content-Type") != "application/json":
                    raise ValueError("Invalid payload length or content type.")
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError("Payload must be a JSON object.")

                if self.path == "/api/open":
                    return self.send(
                        app.submit(app.open_request, body),
                        set_session_cookie=mint_cookie,
                    )
                if self.path == "/api/analyze":
                    return self.send(app.submit(app.analyze, body), set_session_cookie=mint_cookie)
                if self.path == "/api/compare":
                    return self.send(app.submit(app.compare, body), set_session_cookie=mint_cookie)
                if self.path == "/api/comparison/open":
                    return self.send(app.submit(app.open_comparison, body), set_session_cookie=mint_cookie)
                if self.path == "/api/saved-pair":
                    return self.send(app.submit(app.compare_saved_pair, body), set_session_cookie=mint_cookie)
                if self.path == "/api/vintages":
                    return self.send(
                        app.submit(lambda b: app.fresh_dates(b.get("series_id")), body),
                        set_session_cookie=mint_cookie,
                    )
                if self.path == "/api/revisions/refresh":
                    return self.send(app.submit(app.refresh_gdp_revision, body), set_session_cookie=mint_cookie)
            except JobQueueFullError as exc:
                return self.send({"message": str(exc)}, status=429)
            except (ValueError, TypeError):
                return self.send({"message": "Invalid request."}, status=400)
            self.send({"message": "Not found."}, status=404)

    return ResearchHTTPServer(("127.0.0.1", port), Handler)


def launch_server(app: ResearchApp, port: int | None) -> ResearchHTTPServer:
    """Respect an explicit port. Otherwise let the OS assign a free port on conflict."""
    if port is not None:
        return server_for(app, port)
    try:
        return server_for(app, DEFAULT_PORT)
    except OSError as exc:
        if exc.errno not in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
            raise
    return server_for(app, 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, help="Require a specific localhost port, or 0 for any free port")
    parser.add_argument("--open-browser", action="store_true", help="Open the authenticated local app at startup")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Disable live network retrieval and use saved/bundled snapshots only",
    )
    parser.add_argument("--render-workbook", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--database", type=Path, default=default_path(ROOT))
    parser.add_argument("--calendar-only", action="store_true", help="Refresh only release calendars and exit")
    parser.add_argument("--sync", action="store_true", help="Refresh due series and exit")
    parser.add_argument("--series", nargs="+", help="Restrict sync to the specified series IDs")
    parser.add_argument("--force", action="store_true", help="Check now even if recently refreshed")
    parser.add_argument("--import-only", action="store_true", help="Import verified local data without network access")
    parser.add_argument("--no-auto-sync", action="store_true", help="Enable manual live requests only")
    parser.add_argument("--sync-hours", type=int, default=6, help="Hours between automatic checks (default 6)")
    args = parser.parse_args(argv)
    if args.calendar_only:
        if args.series:
            parser.error("--calendar-only cannot be combined with --series")
        args.sync = True
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error("--port must be in the range 0 to 65535")
    if args.sync_hours < 1 or (args.sync and (args.offline or args.import_only)):
        parser.error("Choose a positive interval and use --sync only in live mode.")
    if (args.series or args.force) and not args.sync:
        parser.error("--series and --force require --sync")
    if args.series and set(args.series) - {i["id"] for i in indicators() if i["analysis_supported"]}:
        parser.error("Unknown or unsupported series ID.")
    db = Database(args.database)
    from .resources_path import workspace
    working_root = workspace(db.path)
    imported = db.migrate(working_root, retry_rejected=args.import_only)
    print(f"SQLite {db.path} | Local import {imported}", flush=True)
    if args.import_only:
        return 0
    app = ResearchApp(root=working_root, offline=args.offline, render=args.render_workbook, db=db)
    if args.sync or not (args.no_auto_sync or args.offline):
        app.sync = Sync(app, args.sync_hours)
    if args.sync:
        summary = app.sync.run(args.series, force=args.force, calendar_only=args.calendar_only)
        print(json.dumps(summary), flush=True)
        if "unavailable" in summary.get("calendar", {}).values():
            return 1
        return int(bool(summary.get("failed") or summary.get("busy") or (args.series and summary.get("unconfigured"))))

    try:
        try:
            server = launch_server(app, args.port)
        except OSError as exc:
            requested = DEFAULT_PORT if args.port is None else args.port
            print(f"Could not start the local server (requested port {requested}): {exc}. "
                  "Try --port 0 to request a free port.", flush=True)
            return 2
        with server:
            if args.port is None and server.server_port != DEFAULT_PORT:
                print(f"Port {DEFAULT_PORT} is unavailable. Using local port {server.server_port}.", flush=True)
            launch_url = f"http://127.0.0.1:{server.server_port}/#token={app.token}"
            print(
                f"U.S. Macroeconomic Research Platform: {launch_url} (Ctrl+C to stop)",
                flush=True,
            )
            if args.open_browser:
                import webbrowser
                try:
                    opened = webbrowser.open(launch_url)
                except (OSError, webbrowser.Error):
                    opened = False
                if not opened:
                    print("Open the launch URL above in your browser.", flush=True)
            if app.sync:
                threading.Thread(target=app.sync.background, daemon=True, name="agency-sync").start()
            server.serve_forever()
    except KeyboardInterrupt:
        print("Local server stopped.", flush=True)
    finally:
        if app.sync:
            app.sync.shutdown()
        app.executor.shutdown(wait=True)
    return 0
