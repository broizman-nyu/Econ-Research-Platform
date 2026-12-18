"""Reviewed display scales for saved, native real-GDP observations."""
from __future__ import annotations

from decimal import Decimal

from .fred import ResearchError


BILLIONS = "Billions of Chained 2017 Dollars"
MILLIONS = "Millions of chained (2017) dollars"


def display_choices(series_id: str, native_units: str) -> list[dict]:
    choices = [dict(units=native_units, label=f"Native: {native_units}", factor="1")]
    if series_id == "GDPC1" and native_units == BILLIONS:
        choices.append(dict(units=MILLIONS, label=f"Derived: {MILLIONS} (× 1,000)", factor="1000"))
    elif series_id == "BEA_GDP" and native_units == MILLIONS:
        choices.append(dict(units=BILLIONS, label=f"Derived: {BILLIONS} (÷ 1,000)", factor="0.001"))
    return choices


def display_rule(series_id: str, native_units: str, requested_units: str | None) -> dict:
    chosen = native_units if requested_units is None else requested_units
    for option in display_choices(series_id, native_units):
        if option["units"] == chosen:
            return option
    raise ResearchError("Unsupported display-unit conversion for this saved series and native metadata.")


def convert_value(value, rule: dict):
    if value is None or rule["factor"] == "1":
        return value
    return float(Decimal(str(value)) * Decimal(rule["factor"]))
