"""Read-only two-series comparison from independently replayed saved snapshots."""
from __future__ import annotations

from datetime import date
import html
import statistics

from .comparison import COLORS, comparison_svg
from .econ_math import ols_regression, pearson_correlation, sample_sd
from .fred import ResearchError, iso_date
from .rebasing import rebase_pair
from .recession_context import chart_context, context_metadata
from .frequency_conversion import quarterly_pair
from .unit_rules import display_rule, convert_value


def _frequency_family(frequency: str) -> str:
    for name in ("Monthly", "Quarterly", "Weekly"):
        if frequency.startswith(name):
            return name
    raise ResearchError("This saved series frequency is not supported for date alignment.")


def scatter_svg(scatter: dict, series: list[dict]) -> str | None:
    """Plot exact-date pairs on separately labeled x and y scales; no fitted line."""
    points = scatter["points"]
    if not points:
        return None
    left, right, top, bottom = 130, 1090, 75, 480
    xs, ys = [float(p["x"]) for p in points], [float(p["y"]) for p in points]
    def bounds(values):
        low, high = min(values), max(values)
        pad = max((high-low)*.08, abs(high)*.005, .01)
        return low-pad, high+pad
    xlow, xhigh = bounds(xs)
    ylow, yhigh = bounds(ys)
    x = lambda value: left+(float(value)-xlow)/(xhigh-xlow)*(right-left)
    y = lambda value: bottom-(float(value)-ylow)/(yhigh-ylow)*(bottom-top)
    x_label = f'{series[0]["series_id"]} ({series[0]["units"]})'
    y_label = f'{series[1]["series_id"]} ({series[1]["units"]})'
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="650" viewBox="0 0 1200 650" role="img">',
           '<rect width="1200" height="650" fill="white"/>',
           '<g font-family="Arial, sans-serif" fill="#172536">',
           f'<title>{html.escape(y_label)} by {html.escape(x_label)}; {len(points)} paired dates</title>',
           f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="#4b6575"/>',
           f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="#4b6575"/>']
    for i in range(5):
        xv, yv = xlow+(xhigh-xlow)*i/4, ylow+(yhigh-ylow)*i/4
        xx, yy = x(xv), y(yv)
        out.append(f'<line x1="{xx:.2f}" y1="{top}" x2="{xx:.2f}" y2="{bottom}" stroke="#e2e9ec"/>')
        out.append(f'<line x1="{left}" y1="{yy:.2f}" x2="{right}" y2="{yy:.2f}" stroke="#e2e9ec"/>')
        out.append(f'<text x="{xx-28:.2f}" y="{bottom+27}" font-size="13">{xv:,.3f}</text>')
        out.append(f'<text x="12" y="{yy+5:.2f}" font-size="13">{yv:,.3f}</text>')
    for point in points:
        out.append(f'<circle cx="{x(point["x"]):.2f}" cy="{y(point["y"]):.2f}" r="5" fill="#236b60"><title>{html.escape(point["observation_date"])}: {point["x"]}, {point["y"]}</title></circle>')
    out.append(f'<text x="{(left+right)/2:.0f}" y="580" text-anchor="middle" font-size="18">{html.escape(x_label)}</text>')
    out.append(f'<text transform="translate(28 280) rotate(-90)" text-anchor="middle" font-size="18">{html.escape(y_label)}</text>')
    out.append('</g></svg>')
    return '\n'.join(out)


def scatter_for_pair(rows: list[dict], series: list[dict]) -> dict:
    """Never pair unlike native frequencies or unmatched/missing dates."""
    compatible = _frequency_family(series[0]["frequency"]) == _frequency_family(series[1]["frequency"])
    first, second = [s["series_id"] for s in series]
    points = []
    excluded = {}
    for row in rows:
        if not compatible:
            reason = "incompatible frequencies"
        elif row["statuses"][first] == row["statuses"][second] == "observed":
            reason = "paired"
            points.append(dict(observation_date=row["observation_date"], x=row["values"][first], y=row["values"][second]))
        else:
            reason = '; '.join(f'{sid}: {row["statuses"][sid]}' for sid in (first,second)
                               if row["statuses"][sid] != "observed")
        row["scatter_status"] = reason
        if reason != "paired":
            excluded[reason] = excluded.get(reason,0)+1
    stats = None
    if compatible and len(points) >= 3:
        xs = [float(p["x"]) for p in points]
        ys = [float(p["y"]) for p in points]
        stats = {
            "n": len(points),
            "x_mean": round(statistics.fmean(xs), 6),
            "y_mean": round(statistics.fmean(ys), 6),
            "x_sd": round(sample_sd(xs), 6) if sample_sd(xs) is not None else None,
            "y_sd": round(sample_sd(ys), 6) if sample_sd(ys) is not None else None,
            "pearson_r": round(pearson_correlation(xs, ys), 6) if pearson_correlation(xs, ys) is not None else None,
            "ols": ols_regression(xs, ys),
        }
    result = dict(compatible_frequencies=compatible, paired_count=len(points),
                  excluded_count=len(rows)-len(points), excluded_by_reason=excluded,
                  x_series_id=first, y_series_id=second, points=points, stats=stats,
                  note="Only two numeric observations on the exact same source date and compatible native frequencies become points. No interpolation, fill, aggregation, fitted line, correlation or causal claim.")
    result["svg"] = scatter_svg(result,series) if compatible else None
    return result


def _expected_dates(frequency: str, start: date, end: date) -> set[str]:
    if not frequency.startswith(("Monthly", "Quarterly")):
        return set()  # Weekly schedules can shift; use only actual saved dates.
    step = 1 if frequency.startswith("Monthly") else 3
    month = (start.year * 12 + start.month - 1)
    if step == 3:
        month -= (start.month - 1) % 3
    result = set()
    while True:
        current = date(month // 12, month % 12 + 1, 1)
        if current > end:
            break
        if current >= start:
            result.add(current.isoformat())
        month += step
    return result


def saved_pair_data(selections: list[dict], start: str, end: str, base_date: str | None = None,
                    show_recessions: bool = False, conversion_methods: list[str] | None = None,
                    display_units: list[str] | None = None) -> dict:
    if len(selections) != 2 or selections[0]["series_id"] == selections[1]["series_id"]:
        raise ResearchError("Choose two distinct saved series.")
    start, end = iso_date(start), iso_date(end)
    if start > end or int(end[:4]) - int(start[:4]) + 1 > 10:
        raise ResearchError("Choose an ordered date range of at most ten inclusive calendar years.")
    begin, finish = date.fromisoformat(start), date.fromisoformat(end)
    dates = set()
    series = []
    lookup = {}
    expected = {}
    for index, selection in enumerate(selections):
        sid = selection["series_id"]
        _frequency_family(selection["frequency"])
        entries = {}
        for row in selection["rows"]:
            day = row["observation_date"]
            if day in entries:
                raise ResearchError("Duplicate observation date in saved series.")
            entries[day] = row
            if start <= day <= end:
                dates.add(day)
        lookup[sid] = entries
        expected[sid] = _expected_dates(selection["frequency"], begin, finish)
        dates.update(expected[sid])
        series.append({key: selection[key] for key in ("series_id", "title", "units", "frequency", "vintage",
                       "vintage_kind", "snapshot_id", "retrieved_at", "source_agency", "source_url",
                       "saved_start", "saved_end")} | {"color": COLORS[index],
                       "concept_group": selection.get("concept_group"),
                       "measure_kind": selection.get("measure_kind", "native level")})
    rows = []
    for day in sorted(dates):
        values, statuses, present = {}, {}, []
        for selection in selections:
            sid = selection["series_id"]
            row = lookup[sid].get(day)
            if row is not None:
                values[sid] = row["value"]
                statuses[sid] = "missing source value" if row["value"] is None else "observed"
                present.append(sid)
            elif day < selection["saved_start"] or day > selection["saved_end"]:
                values[sid], statuses[sid] = None, "outside saved range"
            elif day in expected[sid]:
                values[sid], statuses[sid] = None, "no saved observation"
                present.append(sid)
            else:
                values[sid], statuses[sid] = None, "not an observed native date"
        rows.append(dict(observation_date=day, values=values, statuses=statuses, present=present))
    if not rows or not any(value is not None for row in rows for value in row["values"].values()):
        raise ResearchError("No saved numeric observations in this range. Choose another range.")
    if display_units is not None and (not isinstance(display_units, list) or len(display_units) != 2 or
                                      any(not isinstance(unit, str) for unit in display_units)):
        raise ResearchError("Choose one supported display unit for each saved series.")
    native_rows, native_series = rows, series
    rules = [display_rule(item["series_id"], item["units"],
                          display_units[index] if display_units is not None else None)
             for index, item in enumerate(native_series)]
    series = [{**item, "source_units": item["units"], "units": rule["units"],
               "display_factor": rule["factor"], "display_unit_label": rule["label"]}
              for item, rule in zip(native_series, rules)]
    rows = [{**row, "values": {item["series_id"]: convert_value(row["values"][item["series_id"]], rule)
                                 for item, rule in zip(native_series, rules)}} for row in native_rows]
    same_units = series[0]["units"] == series[1]["units"]
    same_measure = (series[0]["measure_kind"] == series[1]["measure_kind"] and
                    series[0]["concept_group"] == series[1]["concept_group"])
    shared = same_units and same_measure
    charts = []
    groups = [series] if shared else [[item] for item in series]
    for group in groups:
        has_value = any(row["values"][item["series_id"]] is not None for row in rows for item in group)
        context = chart_context(rows, group) if show_recessions else None
        charts.append(dict(series_ids=[item["series_id"] for item in group],
                           units=group[0]["units"],
                           recession_context=context,
                           svg=comparison_svg(dict(units=group[0]["units"], series=group, rows=rows),
                                              context['bands'] if context else None) if has_value else None))
    scatter = scatter_for_pair(rows,series)
    rebase_context = chart_context(native_rows, native_series) if show_recessions else None
    rebasing = rebase_pair(native_rows,native_series,base_date,start,end,
                          rebase_context['bands'] if rebase_context else None)
    conversion = quarterly_pair(native_rows,selections,start,end,conversion_methods,show_recessions)
    return dict(start=start, end=end, chart_mode="shared axis" if shared else "separate panels",
                axis_reason="displayed units match but economic measure types or concepts differ" if same_units and not same_measure else
                            "displayed units differ" if not same_units else "displayed units and measure type match",
                series=series, rows=rows, charts=charts, scatter=scatter, rebasing=rebasing,
                conversion=conversion,
                recession_context=context_metadata() if show_recessions else None,
                rebase_recession_context=rebase_context,
                note="Rows use actual observation dates plus expected monthly or quarterly period starts. Display-unit scaling, when selected, changes chart/scatter/table numbers only; indexed and derived-quarterly calculations use untouched native inputs. Blank values are labeled; no filling or new retrieval. Weekly dates are only those present in saved evidence.")
