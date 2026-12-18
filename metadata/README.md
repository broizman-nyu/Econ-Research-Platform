# Metadata Registries & Schemas

This directory stores the declarative JSON registries and JSON Schema (`2020-12`) contracts that govern series discovery, measurement compatibility, release schedules, and business-cycle overlays across the U.S. Macroeconomic Research Platform.

## Registry Inventory

| File | Role |
| --- | --- |
| `SERIES_REGISTRY.json` & `SERIES_REGISTRY.schema.json` | Validated measurement metadata for 215 U.S. macroeconomic indicators: units, native frequencies, seasonal adjustment, annual-rate conventions, aggregation defaults, and official agency URLs. |
| `INDICATOR_CATALOG.json` | Discovery taxonomy, sector classifications, aliases, and concept groupings linking related agency variants (e.g., BEA vs. FRED NIPA series, BLS CPS vs. FRED labor series). |
| `CALENDAR_EVENTS.json` | Verified U.S. federal statistical release schedule entries (BLS, BEA, U.S. Census Bureau) with Eastern Time offsets, reference periods, publication stages, and mapped indicator IDs. |
| `RELEASE_REGISTRY.json` & `RELEASE_REGISTRY.schema.json` | Statistical release program definitions, reporting agencies, and methodological boundaries. |
| `RELEASE_SERIES_METADATA.json` | Mapping between recurring statistical releases and analyzable national time series. |
| `DATA_SOURCE_REGISTRY.json` & `DATA_SOURCE_REGISTRY.schema.json` | Upstream agency API specifications, pagination behavior, rate-limit boundaries, and vintage capabilities. |
| `CONSUMER_EXHIBIT_FRED.json` | Household balance-sheet, debt-service, and consumer expenditure group mappings (Federal Reserve DFA & BLS Consumer Expenditure Survey). |
| `REPORTING_LAGS.json` | Documented publication lag profiles between reference period close and initial agency release. |
| `US_RECESSIONS.json` | NBER Business Cycle Dating Committee peak-to-trough U.S. recession chronology used for monthly and quarterly chart shading. |

## Design Invariants

1. **Connector Allowlists**: Presence in `INDICATOR_CATALOG.json` provides search discovery; live retrieval and snapshot analysis require an explicit validated profile in the corresponding agency adapter (`native.py`, `bls.py`, `bea.py`, `census.py`, or `nyfed.py`).
2. **Measurement Type Safety**: `units`, `seasonal_adjustment`, `annual_rate_convention`, `indicator_type`, and `population` are tracked separately so incompatible levels (or non-additive chained-dollar components) are never silently combined on a single axis.
3. **Explicit Unknowns**: Nullable fields represent genuinely unrecorded historical attributes (such as exact historical publication timestamps in ALFRED) rather than inferred approximations.
