"""Calendar-aware summaries for the displayed series and one selected vintage."""
from datetime import date, timedelta
from functools import lru_cache
import json
from statistics import mean

from .resources_path import RESOURCE_ROOT

YIELDS = {"GS2", "GS10", "FEDFUNDS", "MORTGAGE30US", "TERMCBCCINTNS", "TERMCBCCALLNS"}
BALANCES = {"MTSDS133FMS", "BOPGSTB", "IEABC"}


@lru_cache(maxsize=1)
def registry():
    records = json.loads((RESOURCE_ROOT / "metadata/SERIES_REGISTRY.json").read_bytes())["records"]
    return {r["identifier"]: r for r in records}


def profile(sid):
    r = registry()[sid]
    if sid in YIELDS:
        return "yield"
    if sid in BALANCES:
        return "balance"
    if sid in {"ICSA", "CCSA"}:
        return "claims"
    if sid.startswith("CES") and sid.endswith("0001"):
        return "payroll"
    if r["already_percentage_change"]:
        return "published"
    if r["indicator_type"] == "rate":
        return "share" if r["units"].startswith("Percent") or r["units"] == "Rate" else "earnings"
    return r["indicator_type"]


def summaries(result):
    sid = result["series_id"]
    freq = result["frequency"].split(",")[0].lower()
    cadence = {"monthly": 12, "quarterly": 4, "weekly": 52, "annual": 1}.get(freq)
    if not cadence or sid not in registry():
        return []
    family = profile(sid) if result["calculation"] == "level" else "derived"
    points = {date.fromisoformat(r["observation_date"]): r["value"] for r in result["rows"]}
    valid = [d for d in points if points[d] is not None]
    if not valid:
        return []
    end = max(valid)
    # A missing date must never turn a multi-period change into a one-period change.
    if cadence == 52:
        def at(n):
            return points.get(end - timedelta(weeks=n))
    else:
        def key(d):
            return d.year * cadence + (d.month - 1) // (12 // cadence)
        periods = {key(d): v for d, v in points.items()}

        def at(n):
            return periods.get(key(end) - n)

    def diff(n, scale=1):
        return (at(0) - at(n)) * scale if at(n) is not None else None

    def change(n, exponent=1):
        if at(n) is None or at(n) <= 0 or at(0) < 0:
            return None
        return ((at(0) / at(n)) ** exponent - 1) * 100

    def average(count, differences=False):
        values = [at(i) for i in range(count + int(differences))]
        if None in values:
            return None
        return (values[0] - values[-1]) / count if differences else mean(values)

    step = {12: "MoM", 4: "QoQ", 52: "WoW", 1: "YoY"}[cadence]
    year = "52 weeks" if cadence == 52 else "YoY"
    unit = result["units"]
    metrics = []

    def add(label, value, units, note):
        metrics.append(dict(label=label, value=value, units=units, note=note if value is not None
                            else "Required inputs unavailable", as_of=end.isoformat()))

    add("Latest observation", at(0), unit, end.isoformat())
    if family in {"yield", "share", "published", "balance", "derived"}:
        scale = 100 if family == "yield" else 1
        units = {"share": "pp", "yield": "bp", "published": "pp"}.get(family, unit)
        if family == "derived" and ("%" in unit or "percent" in unit.lower()):
            units = "pp"
        add(step + " change", diff(1, scale), units, "Current less previous")
        add(year + " change", diff(cadence, scale), units, "Same interval last year")
        add("Previous", at(1), unit, "Prior " + freq + " observation")
    elif family in {"payroll", "claims"}:
        add(step + " change", diff(1), unit, "Net change")
        if family == "claims":
            add("4-week average", average(4), unit, "Four consecutive weeks")
        else:
            add("3-month average", average(3, True), unit, "Monthly net jobs")
        add(year + " growth", change(cadence), "%", "Relative change")
    elif cadence == 1:
        add("Annual growth", change(1), "%", "Previous year")
        add("Annual change", diff(1), unit, "Absolute difference")
        add("Previous year", at(1), unit, "Annual observation")
    else:
        add(step + " growth", change(1), "%", "One period")
        add("YoY growth", change(cadence), "%", "Same period last year")
        if cadence == 4 and sid.startswith(("BEA_", "GDPC1")):
            add("QoQ annualized", change(1, 4), "%", "Compounded quarterly pace")
            metrics.insert(0, metrics.pop())
        elif cadence == 12 and family == "index" and registry()[sid]["seasonal_adjustment"].lower().startswith("seasonally adjusted"):
            add("3M annualized", change(3, 4), "%", "Compounded 3-month pace")
        else:
            add("Previous", at(1), unit, "Prior observation")
    return metrics
