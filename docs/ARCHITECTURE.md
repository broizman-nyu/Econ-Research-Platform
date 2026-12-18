# System Architecture & Reproducibility Design

The U.S. Macroeconomic Research Platform is architected around **cryptographic data provenance**, **strict measurement type-safety**, and **zero-build local execution**.

```mermaid
flowchart LR
    subgraph Agencies["U.S. Federal Statistical & Central Bank Sources"]
        FRED["St. Louis Fed FRED & ALFRED"]
        BLS["Bureau of Labor Statistics (v1)"]
        BEA["Bureau of Economic Analysis (NIPA)"]
        CENSUS["U.S. Census Bureau (EITS / M3)"]
        NYFED["Federal Reserve Bank of New York (HHDC)"]
    end

    subgraph Storage["Validated Ingestion & Content-Addressed Store"]
        ADAPT["Agency Adapters: fred.py, bls.py, bea.py, census.py, nyfed.py"]
        NORM["Schema & Metadata Verifier: normalize.py, io_safety.py"]
        SQL["Local SQLite database, observations and vintage history"]
        SNAP["Verified archival snapshots"]
    end

    subgraph Engine["Deterministic Time-Series & Econometric Core"]
        MATH["Economic Primitives: econ_math.py, series_math.py, transformations.py"]
        FREQ["Cadence Alignment: frequency_conversion.py, frequency_comparison.py"]
        REV["ALFRED Vintage Diffs & Pair Analytics: revisions.py, saved_pair.py"]
    end

    subgraph Delivery["Loopback Workbench & Portable Artifacts"]
        SRV["Exclusive Loopback Server (127.0.0.1:8765): local_app.py"]
        UI["6 Zero-Build ES6 Analyst Workspaces: apps/local/"]
        XLSX["Pure-Python OpenPyXL Workbooks & Vector SVG/PNG: excel_export.py, outputs.py"]
    end

    Agencies --> ADAPT --> NORM --> SQL
    SNAP --> NORM
    SQL --> MATH & FREQ & REV
    MATH & FREQ & REV --> SRV
    SRV --> UI & XLSX
```

---

## 1. Local SQLite database

The server and one-shot sync share `database.py` and `sync.py`. SQLite uses write-ahead logging with a separate connection per operation. Each successful capture, its observations and audit entry commit together. A lease prevents concurrent automatic syncs. An interrupted lease expires after 30 minutes. Offline startup still imports local files.

`series` identifies the provider. Each immutable `captures` row stores verified metadata, SHA-256 digests and compressed replay evidence. `observations` keeps dates, original numeric strings, numeric values, missingness and response hashes. `alfred_vintages` lists dates with actual stored observations. Direct agency retrievals have no ALFRED vintage. `current_observations` chooses a single capture and vintage per series and native frequency, prioritizing the newest covered observation, vintage and retrieval. This keeps old price bases and revised values separate. To query the latest quarterly GDP levels, run the following against the database printed at startup.

```sql
SELECT observation_date, original_value, vintage_date, response_sha256
FROM current_observations
WHERE series_id = 'GDPC1' AND frequency = 'Q'
  AND observation_date BETWEEN '2020-01-01' AND date('now')
ORDER BY observation_date DESC;

SELECT series_id, checked_at, status, reason
FROM ingestion_log ORDER BY checked_at DESC LIMIT 20;

SELECT path FROM imports WHERE status = 'rejected';
```

The importer verifies both content and normalization hashes before admitting local evidence. It preserves the original hash in `imports` when promoting a chart selection to native data. Exact historical display labels for A008RL1Q225SBEA and the New York Fed are supported only when the original hashes reproduce. Synthetic fixtures, reference sidecars and duplicate content add no new observations. The server keeps legacy saved runs available. Automatic export cleanup applies only to app-generated folders marked `.sql-managed` in database mode.

### Refresh policy

- The rolling request window covers up to ten inclusive calendar years, subject to reviewed series start dates. Older captures remain available. The NY Fed request uses the full report from 2003.
- FRED checks change dates first. A new vintage triggers a native retrieval, including the previous vintage for GDPC1. The as-of search uses stored ALFRED change dates, independent of retrieval timestamps. It cannot reconstruct vintages never fetched.
- BLS checks the full window daily. BEA and Census compare overlapping recent periods and fetch the bounded history when a change appears or a full check is due. These providers can revise earlier periods. Identical NIPA tables and Census program metadata are shared within each batch.
- NY Fed discovery checks the public landing page and probes quarter URLs when necessary. An unchanged report URL is periodically rechecked for corrections. A single workbook download and parse serves all 14 series. The workbook remains source evidence. Workbench Excel exports are generated on demand.
- A failed check leaves prior evidence usable. Three consecutive failures defer the remaining series for that provider until another run. `--sync --force --series ID` retries an individual series.

### Release calendar

Full sync and `--calendar-only` check the [BEA calendar](https://www.bea.gov/news/schedule/full), [Census schedule](https://www.census.gov/economic-indicators/calendar-listview.html) and [BLS annual listings](https://www.bls.gov/schedule/) without series API credentials. September through December checks include the following year. Targeted series runs skip calendar checks. The background worker shares the same SQLite lease and interval as series sync. The browser reads local changes every minute.

The reviewed schedule in `metadata/CALENDAR_EVENTS.json` supplies the baseline and release families. Only recognized families are linked to indicators. The parser converts BEA UTC times to Eastern time and uses Census for the joint trade release. Each validated annual schedule replaces its own row in `calendar_schedules` with the source URL, SHA-256 digest, check time and normalized events. `calendar_checks` records the latest attempt for each agency. A failed download or rejected schedule leaves the previous year of data available.

If direct BLS access fails, `pypdf` reads the principal federal economic indicators calendar hosted by Census. This fallback covers seven labor releases and supplies dates only. A detailed BLS year takes priority because it can include rescheduling. Schedule changes use agency, release name, reference period and stage as the identity. Reviewed publication evidence is preserved. New observations and elapsed dates do not establish publication.

### Backup and replay

Close the server and any sync processes before copying the database, or use SQLite's online backup API. Keep the database on a local disk. Preserve the original snapshots and exports separately. Reimporting them alone cannot restore automatically fetched vintages held only in SQLite.

Portable JSON selections still include the source evidence required for independent replay.

- **Bit-Exact Offline Replay**: `storage.replay()` recomputes the outer snapshot SHA-256, verifies every embedded raw HTTP response digest (`body_base64`), re-runs schema normalization, and confirms the resulting `normalized_sha256` matches the frozen digest before returning any observation.
- **Process-Level Offline Guards**: `scripts/replay_offline.py` installs a Python `sys.addaudithook` guard that blocks all `socket.*` operations and `.env` credential reads, proving deterministic offline reproducibility without network access.
- **Atomic Persistence**: All file writes go through `io_safety.atomic_write_bytes` / `atomic_write_text` (`temp` + `os.fsync` + `os.replace`) so interrupted runs never corrupt existing snapshots or exports.

## 2. Loopback Security & Privacy Model

`local_app.py` runs a single-user `ThreadingHTTPServer` hardened for local workstation security:

- **Exclusive Loopback Binding**: Binds strictly to `127.0.0.1` and sets `SO_EXCLUSIVEADDRUSE` on Windows so stale background processes cannot hijack or shadow the active port.
- **Console Bearer Authentication & CSRF Defense**: Prints a 256-bit per-session token exclusively to the launching user's console in a URL fragment (`http://127.0.0.1:8765/#token=...`, never sent over HTTP query strings or returned by `/api/catalog`). All `/api/*` and `/download/*` endpoints require `X-Research-Token` (or the `HttpOnly; SameSite=Strict` session cookie minted after valid token presentation for `GET` downloads), alongside `Host`, `Origin`, `Sec-Fetch-Site`, `Referrer-Policy: no-referrer`, and strict `Content-Security-Policy` headers (`default-src 'self'`).
- **Bounded Resource & Archive Hardening**: Caps concurrent queued jobs (`429` backpressure), evicts completed in-memory jobs by TTL/FIFO, bounds managed exports, and pre-validates `.xlsx` ZIP members against decompression bombs, spoofed sizes, and XML DTD/entity declarations (`defusedxml`) before `openpyxl` parsing.
- **Server-Side Credential Isolation**: Optional API keys (`FRED_API_KEY`, `BEA_API_KEY`, `CENSUS_API_KEY`) are read exclusively server-side (warning on permissive POSIX `.env` modes > `0600`), stripped from error messages and saved request envelopes, and verified by `scripts/check_privacy.py` across tracked Git blobs and `.xlsx` ZIP members. Note that FRED, BEA, and Census v1 HTTPS endpoints require API keys as URL query parameters per upstream agency design, so live fetches should not traverse untrusted TLS-intercepting proxies.

## 3. Pure-Python Excel Workbook Engine (`excel_export.py`)

Workbooks are authored directly in Python via `openpyxl` without external Node or binary spreadsheet runtimes:

- Multi-sheet research workbooks include `Chart data` (with embedded native Excel `LineChart` objects), `Source observations`, `Metadata`, `Available vintages`, and `Methods and run` (plus `Source history` and `Derived observations` for transformed runs).
- String values beginning with `=`, `+`, `-`, `@`, or ISO date prefixes are explicitly typed as Excel string literals (`data_type = "s"`, `number_format = "@"`) to prevent spreadsheet formula injection and preserve exact source decimal strings (e.g., `"101.000"`).
