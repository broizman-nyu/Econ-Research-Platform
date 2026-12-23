"""Extensible discovery inventory; connector allowlists, not catalog membership, enable analysis."""
from __future__ import annotations

from copy import deepcopy
import json
from .resources_path import RESOURCE_ROOT
from pathlib import Path

from .bea import PROFILES as BEA
from .bls import PROFILES as BLS
from .census import PROFILES as CENSUS
from .learning import series_definition
from .native import PROFILES as FRED
from .nyfed import PROFILES as NYFED
from .transformations import definitions

_CATALOG_CACHE: dict[tuple, list[dict]] = {}


def _clone_catalog(rows: list[dict]) -> list[dict]:
    return [deepcopy(row) for row in rows]


def indicators(root: Path | None = None) -> list[dict]:
    base = root or RESOURCE_ROOT
    reg_path = base / "metadata/SERIES_REGISTRY.json"
    cat_path = base / "metadata/INDICATOR_CATALOG.json"
    reg_st = reg_path.stat()
    cat_st = cat_path.stat()
    cache_key = (
        str(base),
        reg_st.st_mtime_ns,
        reg_st.st_size,
        cat_st.st_mtime_ns,
        cat_st.st_size,
    )
    cached = _CATALOG_CACHE.get(cache_key)
    if cached is not None:
        return _clone_catalog(cached)

    registry = {r["identifier"]: r for r in json.loads(reg_path.read_bytes())["records"]}
    entries = json.loads(cat_path.read_bytes())["entries"]
    result = []

    for entry in entries:
        sid, provider = entry["id"], entry["provider"]
        supported = (
            (provider == "FRED" and sid in FRED)
            or (provider == "BLS" and sid in BLS)
            or (provider == "BEA" and sid in BEA)
            or (provider == "Census" and sid in CENSUS)
            or (provider == "NY Fed" and sid in NYFED)
        )
        row = {
            **entry,
            "analysis_supported": supported,
            "calculations": [dict(id="level", label="Original level")] if supported else [],
        }

        if provider == "FRED" and sid in FRED:
            profile = FRED[sid]
            row.update(
                series_definition(sid),
                name=profile.get("display_name", profile["title"]),
                units=profile.get("units", registry.get(sid, {}).get("units")),
                frequency=profile["frequency"],
                seasonal_adjustment=profile["seasonal_adjustment"],
                methodology_url=f"https://fred.stlouisfed.org/series/{sid}",
            )
            for opt_key in ("suggested_start", "default_start", "default_calculation", "minimum_reviewed_date"):
                if profile.get(opt_key):
                    row[opt_key] = profile[opt_key]
            if profile.get("display_label"):
                row["calculations"][0]["label"] = profile["display_label"]
            row["calculations"] += [dict(id=k, label=v["label"]) for k, v in definitions(sid).items()]
        elif provider == "BLS" and sid in BLS:
            profile = BLS[sid]
            row.update(
                name=profile["title"],
                definition=profile["definition"],
                category=profile.get("category", "Labor"),
                units=profile["units"],
                frequency="Monthly",
                seasonal_adjustment=profile.get("seasonal_adjustment", "Seasonally Adjusted"),
                methodology_url=profile["methodology_url"],
            )
        elif provider == "BEA" and sid in BEA:
            profile = BEA[sid]
            table_name = profile.get("table_name", "T10106")
            row.update(
                source_id=f"NIPA/{table_name}/{profile['line']}/{profile['series_code']}",
                aliases=[profile["series_code"], table_name, "NIPA"],
                name=profile["title"],
                definition=profile["definition"],
                category=profile["category"],
                units=profile["units"],
                frequency=profile.get("frequency", "Quarterly"),
                seasonal_adjustment=profile.get("seasonal_adjustment", "Seasonally Adjusted Annual Rate"),
                methodology_url=profile["methodology_url"],
            )
        elif provider == "Census" and sid in CENSUS:
            profile = CENSUS[sid]
            program = profile.get("program", "RESCONST").lower()
            data_type = profile.get("data_type_code", "TOTAL")
            sa_short = profile.get("seasonal_adjustment_short", "SAAR")
            row.update(
                source_id=f"{program}/{profile['category_code']}/{data_type}/US/{sa_short}",
                aliases=[profile["category_code"], data_type, program, profile["category"]],
                name=profile["title"],
                definition=profile["definition"],
                category=profile["category"],
                units=profile["units"],
                frequency="Monthly",
                seasonal_adjustment=profile.get("seasonal_adjustment", "Seasonally Adjusted Annual Rate"),
                methodology_url=profile["methodology_url"],
            )
        elif provider == "NY Fed" and sid in NYFED:
            profile = NYFED[sid]
            row.update(
                name=profile["title"],
                definition=profile["definition"],
                category=profile["category"],
                units=profile["units"],
                frequency=profile["frequency"],
                seasonal_adjustment=profile["seasonal_adjustment"],
                methodology_url=profile["methodology_url"],
            )

        if supported and provider == "BEA" and BEA[sid].get("measure_kind") == "source-published calculation":
            row["calculations"] = [dict(id="level", label="Source-published calculation")]

        if supported:
            row.setdefault("source_id", sid)
            reg_entry = registry.get(sid, {})
            for field in (
                "native_frequency",
                "supported_api_frequencies",
                "display_frequency",
                "original_units",
                "transformed_units",
                "annualization_status",
                "indicator_type",
                "default_aggregation_method",
                "already_percentage_change",
                "source_table",
                "source_series_identifier",
                "observation_calendar",
            ):
                if field in reg_entry:
                    row[field] = reg_entry[field]
            default_agencies = {
                "BLS": "U.S. Bureau of Labor Statistics",
                "BEA": "U.S. Bureau of Economic Analysis",
                "Census": "U.S. Census Bureau / HUD",
            }
            row["source_agency"] = profile.get(
                "source_agency", default_agencies.get(provider, reg_entry.get("source_agency", ""))
            )

        row["category"] = {
            "Inflation": "Inflation and prices",
            "Housing and construction": "Housing and Construction",
        }.get(row["category"], row["category"])

        if entry.get("concept_group"):
            row["aliases"] = list(dict.fromkeys(row.get("aliases", []) + [entry["concept_group"]]))

        row["capability"] = (
            "Retrieval and analysis supported"
            if supported
            else entry.get("support_note", "Catalog only - retrieval and analysis not implemented")
        )
        result.append(row)

    if len({r["id"] for r in result}) != len(result):
        raise ValueError("Duplicate catalog identity")

    grouped: list[dict] = []
    seen: set[str] = set()
    for row in result:
        key = row.get("concept_group", row["id"])
        if key in seen:
            continue
        seen.add(key)
        grouped.extend(x for x in result if x.get("concept_group", x["id"]) == key)

    _CATALOG_CACHE.clear()
    _CATALOG_CACHE[cache_key] = grouped
    return _clone_catalog(grouped)
