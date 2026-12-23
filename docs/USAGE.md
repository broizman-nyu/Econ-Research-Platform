# Running U.S. Macro Research

[Quick start](../README.md#run-the-offline-demo) · [Research conventions](RESEARCH.md)

## Local database and updates

On Windows, double-click **Launch Research App.cmd**. The console prints the database path and authenticated launch link. The first start imports verified snapshots from `data/samples`, `data/snapshots`, `data/revisions` and `exports`. Existing files stay in place. SQLite lives under `~/.econ-research/` by default, outside the project directory. Each project path has its own database. Use `--database PATH` to choose a fixed local path.

With live updates enabled, the server starts a background check for due series on launch and every six hours while open. BLS series checks run at most once per day automatically. Only configured providers run. The workbench shows progress and offers to reload when the database changes, so a chart under review keeps its original vintage. For FRED series, **Find a stored vintage by date** opens the most recent locally stored ALFRED vintage on or before the requested date. The release calendar shows local coverage beside each mapped indicator.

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

The same flags work with `python -P scripts/local_app.py` or `econ-research`. Use `--offline` for local-only analysis with no credential reads, `--no-auto-sync` for manual live access, or `--sync-hours 12` to change the interval. No Windows task is installed. See [database operations and SQL examples](ARCHITECTURE.md#1-local-sqlite-database) for sync policy, history limits and backups.

## Provider configuration
Direct **BLS (v1)** and **NY Fed** connectors work live with **zero API keys**. To enable live upstream queries for **FRED/ALFRED**, **BEA NIPA**, and **U.S. Census Bureau**:

```bash
test -f .env || cp .env.example .env
chmod 600 .env   # On Linux/macOS, restrict read/write permissions to your user account
```
These examples assume a source checkout. For a wheel installation, copy the template into the database workspace as `.env`. Keep the file private. Note that official FRED, BEA, and Census REST APIs require API keys as HTTPS URL query parameters by upstream specification, so avoid running live fetches through untrusted TLS-intercepting proxies:

| Provider | Environment Variable | Registration |
| --- | --- | --- |
| St. Louis Fed (FRED / ALFRED) | `FRED_API_KEY` | https://fredaccount.stlouisfed.org/apikeys |
| Bureau of Economic Analysis | `BEA_API_KEY` | https://apps.bea.gov/API/signup/ |
| U.S. Census Bureau | `CENSUS_API_KEY` | https://api.census.gov/data/key_signup.html |
| Offline Snapshot-Only Mode | `--offline` CLI flag | Disables all outbound network calls and credential reads |

---

## Command-line workflows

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

## Verification

The test suite runs deterministically offline using synthetic fixtures and content-addressed snapshots (zero live API calls or keys required):

```bash
python -m unittest discover -s tests -v
```

Before committing when local `.env` keys are present, scan tracked files for each configured provider key:

```bash
python -P scripts/check_privacy.py --env-file .env --provider FRED
```
