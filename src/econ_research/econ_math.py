"""Centralized, independently tested macroeconomic and statistical formulas.

All chart pipelines, summary tables, formula builders, and reconciliation checks
consume these primitives so growth, indexing, compounding, spreads, sample SD,
correlations, and calendar shifts behave identically across workspaces.
"""
from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
import math
import statistics as st


def safe_shift_date(day: date, count: int, freq: str) -> date:
    """Shift a calendar date by ``count`` native periods without Feb-29 ValueError."""
    if freq == 'D':
        return day + timedelta(days=count)
    if freq == 'W':
        return day + timedelta(days=7 * count)
    months = {'M': 1, 'Q': 3, 'A': 12, '5Y': 60}.get(freq)
    if not months:
        raise ValueError(f'Unsupported frequency for calendar shift: {freq!r}')
    total_months = day.year * 12 + (day.month - 1) + count * months
    year, month0 = divmod(total_months, 12)
    month = month0 + 1
    clamped_day = min(day.day, monthrange(year, month)[1])
    return date(year, month, clamped_day)


def pct_change(
    current: float,
    prior: float,
    *,
    exponent: float = 1.0,
    allow_negative_current: bool = True,
    allow_zero_current: bool = True,
) -> float | None:
    """Compute 100 * ((current / prior) ** exponent - 1) with strict denominator guards."""
    if current is None or prior is None:
        return None
    if not (math.isfinite(current) and math.isfinite(prior)):
        return None
    if prior <= 0:
        return None
    if current < 0 and (exponent != 1.0 or not allow_negative_current):
        return None
    if current == 0 and (exponent != 1.0 or not allow_zero_current):
        return None
    value = 100.0 * ((current / prior) ** exponent - 1.0)
    return value if math.isfinite(value) else None


def pp_change(current: float, prior: float) -> float | None:
    """Percentage-point difference (current - prior)."""
    if current is None or prior is None:
        return None
    val = current - prior
    return val if math.isfinite(val) else None


def bp_change(current: float, prior: float) -> float | None:
    """Basis-point difference: 100 * (current - prior)."""
    diff = pp_change(current, prior)
    return 100.0 * diff if diff is not None else None


def index_value(
    current: float,
    base_value: float,
    *,
    base: float = 100.0,
    allow_negative_current: bool = False,
) -> float | None:
    """Index level relative to positive base_value."""
    if current is None or base_value is None:
        return None
    if not (math.isfinite(current) and math.isfinite(base_value)) or base_value <= 0:
        return None
    if current < 0 and not allow_negative_current:
        return None
    val = base * (current / base_value)
    return val if math.isfinite(val) else None


def cumulative_pct(current: float, base_value: float, *, allow_negative_current: bool = False) -> float | None:
    """Cumulative percentage change from base_value: 100 * (current / base_value - 1)."""
    idx = index_value(current, base_value, base=100.0, allow_negative_current=allow_negative_current)
    return idx - 100.0 if idx is not None else None


def cagr_pct(end_val: float, start_val: float, years: float, *, min_years: float = 1.0) -> float | None:
    """Compound annual growth rate (%) over elapsed calendar years >= min_years."""
    if end_val is None or start_val is None or years is None or years <= 0 or years < min_years:
        return None
    if not (math.isfinite(end_val) and math.isfinite(start_val) and math.isfinite(years)):
        return None
    if start_val <= 0 or end_val <= 0:
        return None
    val = 100.0 * ((end_val / start_val) ** (1.0 / years) - 1.0)
    return val if math.isfinite(val) else None


def compound_rates(rates: list[float] | tuple[float, ...]) -> float | None:
    """Compound sequence of non-overlapping periodic percentage rates."""
    path = compound_path(rates)
    return path[-1] if path else None


def compound_path(rates: list[float] | tuple[float, ...]) -> list[float] | None:
    """Return cumulative compounded percentage path over periodic percentage rates."""
    if not rates:
        return None
    factor = 1.0
    out = []
    for r in rates:
        if r is None or not math.isfinite(r):
            return None
        step = 1.0 + r / 100.0
        if step <= 0:
            return None
        factor *= step
        val = 100.0 * (factor - 1.0)
        if not math.isfinite(val):
            return None
        out.append(val)
    return out


def sample_sd(values: list[float] | tuple[float, ...]) -> float | None:
    """Sample standard deviation (n - 1 denominator), None if fewer than 2 observations."""
    if len(values) < 2:
        return None
    val = st.stdev(values)
    return val if math.isfinite(val) else None


def pearson_correlation(xs: list[float], ys: list[float]) -> float | None:
    """Pearson r over paired finite observations (requires n >= 3 and nonzero variance)."""
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None and math.isfinite(x) and math.isfinite(y)]
    if len(pairs) < 3:
        return None
    mx = math.fsum(x for x, _ in pairs) / len(pairs)
    my = math.fsum(y for _, y in pairs) / len(pairs)
    num = math.fsum((x - mx) * (y - my) for x, y in pairs)
    den_x = math.fsum((x - mx) ** 2 for x, _ in pairs)
    den_y = math.fsum((y - my) ** 2 for _, y in pairs)
    denom = math.sqrt(den_x * den_y)
    if denom <= 0:
        return None
    r = max(-1.0, min(1.0, num / denom))
    return r


def ols_regression(xs: list[float], ys: list[float]) -> dict | None:
    """Ordinary least squares y = intercept + slope * x with diagnostics."""
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None and math.isfinite(x) and math.isfinite(y)]
    n = len(pairs)
    if n < 3:
        return None
    mx = math.fsum(x for x, _ in pairs) / n
    my = math.fsum(y for _, y in pairs) / n
    sxx = math.fsum((x - mx) ** 2 for x, _ in pairs)
    if sxx <= 0:
        return None
    sxy = math.fsum((x - mx) * (y - my) for x, y in pairs)
    syy = math.fsum((y - my) ** 2 for _, y in pairs)
    slope = sxy / sxx
    intercept = my - slope * mx
    sse = math.fsum((y - (intercept + slope * x)) ** 2 for x, y in pairs)
    r2 = 1.0 - sse / syy if syy > 0 else (1.0 if sse == 0 else 0.0)
    residual_sd = math.sqrt(sse / (n - 2))
    se_slope = residual_sd / math.sqrt(sxx)
    return dict(n=n, slope=slope, intercept=intercept, r2=r2, residual_sd=residual_sd, se_slope=se_slope)
