# U.S. Macroeconomic Research Platform

An offline-first, vintage-aware U.S. macroeconomic data engineering and analytics workbench integrating **215 national indicators** across five official statistical and central bank sources (**FRED/ALFRED**, **BLS**, **BEA NIPA**, **U.S. Census Bureau**, and the **Federal Reserve Bank of New York**).

The application runs locally using Python, SQLite and a browser. The public demonstration includes **eight sample series and one two-vintage GDP comparison**. The catalog covers 215 supported identifiers. Additional observations require locally saved captures or configured providers. A retrieval date does not establish that the data include the latest release.

See [Research conventions and verification](docs/RESEARCH.md) for calculation definitions, workspace behavior and installation checks.

---

## Key Capabilities

- **Multi-Agency U.S. Coverage (215 supported identifiers)**: Unified connectors and validated measurement schemas spanning national accounts (BEA NIPA), labor markets & prices (BLS), housing & manufacturing surveys (U.S. Census EITS/M3), household credit panels (NY Fed HHDC), and monetary/financial series (FRED/ALFRED).
- **Saved ALFRED Vintage & Revision Tracking**: Inspect historical series as they existed on specific release dates and quantify BEA Real GDP (`GDPC1`) revisions for identical reference quarters using exact `Decimal` arithmetic.
- **Measurement Type-Safety**: Enforces dimensional, seasonal-adjustment, annualization (`SAAR` vs. non-annualized), and population compatibility across multi-series comparisons — preventing common macroeconomic errors such as double-differencing growth rates, summing non-additive chained dollars, or bridging missing periods with silent interpolation.
- **Source evidence and offline replay**: The database preserves verified native rows and source evidence. Portable JSON snapshots remain available for replay. Bundled U.S. baseline snapshots (`data/samples/`) allow every workspace to run immediately out of the box with zero configuration or network access.
- **Pure-Python Excel & Vector Exports**: Generates multi-sheet `.xlsx` workbooks with embedded native Excel `LineChart` objects, formula-injection guards, provenance ledgers, CSVs, and high-resolution PNG/SVG figures.

---

## Six Analyst Workspaces

| Workspace | Route | Purpose |
| --- | --- | --- |
| **Indicators** | `/` | Search 215 U.S. indicators, switch stored ALFRED vintages, inspect series-specific statistics, audit observation-level math, pin multi-series overlays, and export `.xlsx` / CSV / SVG / PNG. |
| **Compare** | `/frequency.html` | Align mixed-cadence indicators (Daily, Weekly, Monthly, Quarterly, Annual) onto a common calendar frequency with explicit aggregation rules and dual Y-axes. |
| **Relationships** | `/saved-pair.html` | Bivariate alignment with NBER Business Cycle recession shading, exact-date scatterplots, descriptive Pearson $r$ & OLS diagnostics ($\hat{\beta}_1, \hat{\beta}_0, R^2$, residual $\sigma$), common-base indexing (`Base = 100`), and monthly-to-quarterly conversion. |
| **Revisions** | `/revisions.html` | Cross-quarter signed GDP revision bar chart, summary statistics, and cryptographic response-hash provenance across ALFRED releases. |
| **Release analysis** | `/release-data.html` | Batch-load 1–6 U.S. national statistical releases and compare normalized post-release trajectories from a shared base date. |
| **Calendar** | `/calendar.html` | Verified U.S. federal statistical release schedule (BLS, BEA, Census) with Eastern Time offsets, publication badges, and one-click drill-through. |

---

## Quick Start

### Prerequisites
- **Python 3.11+**

### 1. Install & Launch
```bash
git clone https://github.com/broizman-nyu/Econ-Research-Platform.git
cd Econ-Research-Platform
python -m pip install .
econ-research --offline
```
Installed copies keep working files in a sibling folder named after the database with a `.workspace` suffix. Use that folder for optional provider configuration. The Windows source launcher continues to use the checkout and existing database. To use live refresh, omit `--offline`.

*(Or run `python -P scripts/local_app.py` directly without installing; as with any repository, review third-party clones before running `pip install` or batch launchers.)*

The Windows launcher opens your browser automatically. For a terminal launch, open the authenticated URL printed in the console. The app tries port 8765 first and automatically picks a free local port if needed. An explicit `--port` fixes the port, and `--port 0` always requests an available one. The browser stores the 256-bit session token in `sessionStorage`, scrubs `#token` from the address bar, and unlocks all six workspaces immediately out of the box using the bundled U.S. baseline snapshots in `data/samples/`.

### 2. Local database and automatic updates

On Windows, double-click **Launch Research App.cmd**. The console prints the database path and authenticated launch link. The first start imports verified snapshots from `data/samples`, `data/snapshots`, `data/revisions` and `exports`. Existing files stay in place. SQLite lives under `~/.econ-research/` by default, outside the project and its OneDrive folder. Each project path has its own database. Use `--database PATH` to choose a fixed local path.

The server starts a background check for due series on launch and every six hours while open. BLS series checks run at most once per day automatically. Only configured providers run. The workbench shows progress and offers to reload when the database changes, so a chart under review keeps its original vintage. For FRED series, **Find a stored vintage by date** opens the most recent locally stored ALFRED vintage on or before the requested date. The release calendar shows local coverage beside each mapped indicator.

**Calendar** checks the public BEA, Census and BLS schedules on the same six-hour cycle, including at startup when due. No API keys are required for calendar checks. The page opens to the current Eastern month and checks SQLite every minute for changes, preserving your selections. Use **All Verified Dates** to see the full saved schedule. The banner shows the last check and any source issues. If BLS is unavailable, the app keeps saved BLS details and uses the federal annual calendar for key dates in years without a detailed BLS schedule. Missing times stay blank or display as *Time not listed*. A scheduled date alone cannot confirm publication.

```powershell
# Run once without opening the server. Also usable from Windows Task Scheduler.
& ".\Launch Research App.cmd" --sync

# Check only the release calendar now.
& ".\Launch Research App.cmd" --calendar-only --force

# Check specific series even if they were checked recently.
& ".\Launch Research App.cmd" --sync --force --series GDPC1 NYFED_HHDC_TOTAL_BALANCE

# Import and retry previously rejected files without contacting a provider.
& ".\Launch Research App.cmd" --import-only
```

The same flags work with `python -P scripts/local_app.py` or `econ-research`. Use `--offline` for local-only analysis with no credential reads, `--no-auto-sync` for manual live access, or `--sync-hours 12` to change the interval. No Windows task is installed. See [database operations and SQL examples](docs/ARCHITECTURE.md#1-local-sqlite-database) for sync policy, history limits and backups.

### 3. Optional Live Agency API Keys
Direct **BLS (v1)** and **NY Fed** connectors work live with **zero API keys**. To enable live upstream queries for **FRED/ALFRED**, **BEA NIPA**, and **U.S. Census Bureau**:

```bash
test -f .env || cp .env.example .env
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
├── data/samples/           # Verified U.S. baseline snapshots (FRED/ALFRED, BLS, BEA)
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

Before committing when local `.env` keys are present, scan tracked files for each configured provider key:

```bash
python -P scripts/check_privacy.py --env-file .env --provider FRED
```

---

## Documentation

- [System Architecture & Security Model](docs/ARCHITECTURE.md)
- [Quantitative & Macroeconomic Methodology](docs/METHODOLOGY.md)
- [Metadata Registries & Schemas](metadata/README.md)

## License

Released under the [MIT License](LICENSE). The MIT license covers project code. Data, source metadata and snapshots retain their respective provider and originating agency terms. Check permissions and attribution before redistribution, including [FRED terms](https://fred.stlouisfed.org/legal/terms-of-use).
