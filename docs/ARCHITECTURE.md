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
        SNAP["Immutable SHA-256 Snapshots: data/samples/ & data/snapshots/"]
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

    Agencies --> ADAPT --> NORM --> SNAP
    SNAP --> MATH & FREQ & REV
    MATH & FREQ & REV --> SRV
    SRV --> UI & XLSX
```

---

## 1. Content-Addressed Immutable Snapshots

Every upstream API retrieval is normalized and stored as a content-addressed JSON bundle named by its canonical SHA-256 digest (`<sha256>.json`).

- **Bit-Exact Offline Replay**: `storage.replay()` recomputes the outer snapshot SHA-256, verifies every embedded raw HTTP response digest (`body_base64`), re-runs schema normalization, and confirms the resulting `normalized_sha256` matches the frozen digest before returning any observation.
- **Process-Level Offline Guards**: `scripts/replay_offline.py` installs a Python `sys.addaudithook` guard that blocks all `socket.*` operations and `.env` credential reads, proving deterministic offline reproducibility without network access.
- **Atomic Persistence**: All file writes go through `io_safety.atomic_write_bytes` / `atomic_write_text` (`temp` + `os.fsync` + `os.replace`) so interrupted runs never corrupt existing snapshots or exports.

## 2. Loopback Security & Privacy Model

`local_app.py` runs a single-user `ThreadingHTTPServer` hardened for local workstation security:

- **Exclusive Loopback Binding**: Binds strictly to `127.0.0.1` and sets `SO_EXCLUSIVEADDRUSE` on Windows so stale background processes cannot hijack or shadow the active port.
- **Console Bearer Authentication & CSRF Defense**: Prints a 256-bit per-session token exclusively to the launching user's console in a URL fragment (`http://127.0.0.1:8765/#token=...`, never sent over HTTP query strings or returned by `/api/catalog`). All `/api/*` and `/download/*` endpoints require `X-Research-Token` (or the `HttpOnly; SameSite=Strict` session cookie minted after valid token presentation for `GET` downloads), alongside `Host`, `Origin`, `Sec-Fetch-Site`, `Referrer-Policy: no-referrer`, and strict `Content-Security-Policy` headers (`default-src 'self'`).
- **Bounded Resource & Archive Hardening**: Caps concurrent queued jobs (`429` backpressure), evicts completed in-memory jobs by TTL/FIFO, prunes ephemeral `exports/app-*` and `data/snapshots/` artifacts, and pre-validates `.xlsx` ZIP members against decompression bombs, spoofed sizes, and XML DTD/entity declarations (`defusedxml`) before `openpyxl` parsing.
- **Server-Side Credential Isolation**: Optional API keys (`FRED_API_KEY`, `BEA_API_KEY`, `CENSUS_API_KEY`) are read exclusively server-side (warning on permissive POSIX `.env` modes > `0600`), stripped from error messages and saved request envelopes, and verified by `scripts/check_privacy.py` across tracked Git blobs and `.xlsx` ZIP members. Note that FRED, BEA, and Census v1 HTTPS endpoints require API keys as URL query parameters per upstream agency design, so live fetches should not traverse untrusted TLS-intercepting proxies.

## 3. Pure-Python Excel Workbook Engine (`excel_export.py`)

Workbooks are authored directly in Python via `openpyxl` without external Node or binary spreadsheet runtimes:

- Multi-sheet research workbooks include `Chart data` (with embedded native Excel `LineChart` objects), `Source observations`, `Metadata`, `Available vintages`, and `Methods and run` (plus `Source history` and `Derived observations` for transformed runs).
- String values beginning with `=`, `+`, `-`, `@`, or ISO date prefixes are explicitly typed as Excel string literals (`data_type = "s"`, `number_format = "@"`) to prevent spreadsheet formula injection and preserve exact source decimal strings (e.g., `"101.000"`).
