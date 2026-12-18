# U.S. Macroeconomic Research Platform

An offline-first, vintage-aware U.S. macroeconomic data engineering and analytics workbench integrating **215 national indicators** across five official statistical and central bank sources (**FRED/ALFRED**, **BLS**, **BEA NIPA**, **U.S. Census Bureau**, and the **Federal Reserve Bank of New York**).

Built with a **zero-external-framework Python backend** (`src/econ_research/` + `openpyxl`) and a **zero-build vanilla ES6 browser workbench** (`apps/local/`), every analysis produces content-addressed SHA-256 snapshots, interactive vector charts (SVG/PNG), observation-level formula audits, and native Excel (`.xlsx`) research workbooks.

---

## Key Capabilities

- **Multi-Agency U.S. Coverage (215 Series)**: Unified connectors and validated measurement schemas spanning national accounts (BEA NIPA), labor markets & prices (BLS), housing & manufacturing surveys (U.S. Census EITS/M3), household credit panels (NY Fed HHDC), and monetary/financial series (FRED/ALFRED).
- **Real-Time ALFRED Vintage & Revision Tracking**: Inspect historical series as they existed on specific release dates and quantify BEA Real GDP (`GDPC1`) revisions for identical reference quarters using exact `Decimal` arithmetic.
- **Measurement Type-Safety**: Enforces dimensional, seasonal-adjustment, annualization (`SAAR` vs. non-annualized), and population compatibility across multi-series comparisons — preventing common macroeconomic errors such as double-differencing growth rates, summing non-additive chained dollars, or bridging missing periods with silent interpolation.
- **Cryptographic Reproducibility & Offline Replay**: Every API response is stored in content-addressed `<sha256>.json` snapshots. Bundled public-domain U.S. baseline snapshots (`data/samples/`) allow every workspace to run immediately out of the box with zero configuration or network access.
- **Pure-Python Excel & Vector Exports**: Generates multi-sheet `.xlsx` workbooks with embedded native Excel `LineChart` objects, formula-injection guards, provenance ledgers, CSVs, and high-resolution PNG/SVG figures.

---

## Six Analyst Workspaces

| Workspace | Route | Purpose |
| --- | --- | --- |
| **Indicator Workbench** | `/` | Search 215 U.S. indicators, switch real-time ALFRED vintages, inspect executive KPI strips, audit observation-level math, pin multi-series overlays, and export `.xlsx` / CSV / SVG / PNG. |
| **Multi-Frequency Lab** | `/frequency.html` | Align mixed-cadence indicators (Daily, Weekly, Monthly, Quarterly, Annual) onto a common calendar frequency with explicit aggregation rules and dual Y-axes. |
| **Pair Econometrics** | `/saved-pair.html` | Bivariate alignment with NBER Business Cycle recession shading, exact-date scatterplots, descriptive Pearson $r$ & OLS diagnostics ($\hat{\beta}_1, \hat{\beta}_0, R^2$, residual $\sigma$), common-base indexing (`Base = 100`), and monthly-to-quarterly conversion. |
| **Vintage Revisions** | `/revisions.html` | Cross-quarter signed GDP revision bar chart, summary statistics, and cryptographic response-hash provenance across ALFRED releases. |
| **Release Monitor** | `/release-data.html` | Batch-load 1–6 U.S. national statistical releases and compare normalized post-release trajectories from a shared base date. |
| **Release Calendar** | `/calendar.html` | Verified U.S. federal statistical release schedule (BLS, BEA, Census) with Eastern Time offsets, publication badges, and one-click drill-through. |

---

## Quick Start

### Prerequisites
- **Python 3.11+**

### 1. Install & Launch
```bash
git clone https://github.com/broizman-nyu/Econ-Research-Platform.git
cd Econ-Research-Platform
pip install .
econ-research
```
*(Or run `python -P scripts/local_app.py` directly without installing; as with any repository, review third-party clones before running `pip install` or batch launchers.)*

Open the authenticated **`http://127.0.0.1:8765/#token=...`** launch URL printed in your terminal. The browser stores the 256-bit session token in `sessionStorage`, scrubs `#token` from the address bar, and unlocks all six workspaces immediately out of the box using the bundled public-domain U.S. baseline snapshots in `data/samples/`.

### 2. Optional Live Agency API Keys
Direct **BLS (v1)** and **NY Fed** connectors work live with **zero API keys**. To enable live upstream queries for **FRED/ALFRED**, **BEA NIPA**, and **U.S. Census Bureau**:

```bash
cp .env.example .env
chmod 600 .env   # On Linux/macOS, restrict read/write permissions to your user account
```
Add your free official keys to `.env` (gitignored; read strictly server-side). Note that official FRED, BEA, and Census REST APIs require API keys as HTTPS URL query parameters by upstream specification, so avoid running live fetches through untrusted TLS-intercepting proxies:

| Provider | Environment Variable | Registration |
| --- | --- | --- |
| St. Louis Fed (FRED / ALFRED) | `FRED_API_KEY` | https://fredaccount.stlouisfed.org/apikeys |
| Bureau of Economic Analysis | `BEA_API_KEY` | https://apps.bea.gov/API/signup/ |
| U.S. Census Bureau | `CENSUS_API_KEY` | https://api.census.gov/data/key_signup.html |
| Offline Snapshot-Only Mode | `--offline` CLI flag | Disables all outbound network calls and credential reads |

---

## Command-Line Interface

In addition to the web workbench, individual pipelines and reproducible offline replays can be executed directly from the terminal:

```bash
# Fetch live FRED/ALFRED series with vintage selection and derived transformations
python -P scripts/fred_series.py fetch \
  --series-id UNRATE \
  --env-file .env \
  --start 2019-01-01 \
  --vintages previous,latest \
  --transformations all \
  --output exports/unrate-run

# Fetch direct BLS series (no API key required)
python -P scripts/bls_series.py --series-id CES0000000001 --start 2020-01-01 --end 2026-12-01

# Strictly offline replay under Python socket & credential audit-hook guards
python -P scripts/replay_offline.py data/samples/GDPC1.json \
  --output exports/gdpc1-replay \
  --evidence exports/gdpc1-replay-guard.json
```

---

## Repository Structure

```text
econ-research-platform/
├── apps/local/             # Zero-build ES6 analyst workspaces, interactive SVG views, and CSS design system
├── data/samples/           # Verified public-domain U.S. baseline snapshots (FRED/ALFRED, BLS, BEA)
├── docs/
│   ├── ARCHITECTURE.md     # Content-addressed storage, loopback security model, and workbook engine design
│   └── METHODOLOGY.md      # Time-series formulas, vintage revision math, and frequency conversion rules
├── metadata/               # JSON registries & JSON Schemas (215 series, release schedules, NBER recessions)
├── scripts/                # CLI entry points (local_app, agency fetchers, offline replay, privacy scanner)
├── src/econ_research/      # Core Python package (connectors, math primitives, normalization, openpyxl exports)
├── tests/                  # Deterministic unit & integration test suite (zero live network dependencies)
├── .env.example            # Template for optional local agency API credentials
├── LICENSE                 # MIT License
└── pyproject.toml          # Package configuration & `econ-research` console entry point
```

---

## Testing & Verification

The test suite runs deterministically offline using synthetic fixtures and content-addressed snapshots (zero live API calls or keys required):

```bash
python -m unittest discover -s tests -v
```

Before committing when local `.env` keys are present, verify that zero credentials appear anywhere in tracked files or `.xlsx` archives:

```bash
python -P scripts/check_privacy.py --env-file .env --provider FRED
```

---

## Documentation

- [System Architecture & Security Model](docs/ARCHITECTURE.md)
- [Quantitative & Macroeconomic Methodology](docs/METHODOLOGY.md)
- [Metadata Registries & Schemas](metadata/README.md)

## License

Released under the [MIT License](LICENSE). Economic data series remain subject to the terms of their respective U.S. originating statistical agencies.
