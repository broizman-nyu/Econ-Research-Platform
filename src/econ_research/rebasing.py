"""Optional, read-only base-100 comparison of two saved native series."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, localcontext, ROUND_HALF_EVEN

from .comparison import comparison_svg
from .fred import ResearchError, iso_date


def _number(value):
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def indexed_value(current, base):
    """Return full-precision Decimal text and six-place display from one calculation."""
    numerator, denominator = _number(current), _number(base)
    if numerator is None or denominator is None or denominator <= 0:
        return None
    with localcontext() as context:
        context.prec = 50
        context.rounding = ROUND_HALF_EVEN
        result = Decimal(100) * numerator / denominator
        if not result.is_finite():
            return None
        return str(result), format(result, '.6f')


def rebase_pair(rows: list[dict], series: list[dict], base_date: str | None,
                start: str, end: str, recession_bands: list[dict] | None = None) -> dict:
    """Keep every aligned source date; reject an unavailable common base."""
    result = dict(status='unavailable', base_date=base_date, reason='', rows=[], svg=None,
                  units='Index (selected base = 100)', calculation_version='1.0.0')
    if not base_date:
        result['reason'] = 'Choose a common base observation date to compute indexed values.'
        return result
    try:
        base_date = iso_date(base_date)
    except (ResearchError, TypeError, ValueError):
        result['reason'] = 'The base observation date is invalid.'
        return result
    result['base_date'] = base_date
    if not start <= base_date <= end:
        result['reason'] = 'The base observation date must be within the selected range.'
        return result
    families = [next((name for name in ('Monthly', 'Quarterly', 'Weekly')
                      if item['frequency'].startswith(name)), None) for item in series]
    if families[0] != families[1]:
        result['reason'] = 'Native frequencies differ; choose two series with compatible frequencies.'
        return result
    base_row = next((row for row in rows if row['observation_date'] == base_date), None)
    if base_row is None:
        result['reason'] = 'Neither saved series has an observation on that exact base date.'
        return result
    bases = {}
    for item in series:
        sid = item['series_id']
        status = base_row['statuses'][sid]
        if status != 'observed':
            result['reason'] = f'{sid} cannot use {base_date} as the base: {status}.'
            return result
        number = _number(base_row['values'][sid])
        if number is None or number <= 0:
            result['reason'] = f'{sid} cannot use {base_date} as the base: the saved value must be finite and greater than zero.'
            return result
        bases[sid] = number
    result['base_values'] = {sid: str(value) for sid, value in bases.items()}
    chart_rows = []
    for row in rows:
        values, display, statuses, math = {}, {}, {}, {}
        for item in series:
            sid = item['series_id']
            source_status = row['statuses'][sid]
            computed = indexed_value(row['values'][sid], bases[sid]) if source_status == 'observed' else None
            if computed is None:
                values[sid], display[sid] = None, None
                statuses[sid] = source_status if source_status != 'observed' else 'invalid saved value'
                math[sid] = f'{sid}: indexed value unavailable on {row["observation_date"]} ({statuses[sid]}).'
            else:
                exact, rounded = computed
                values[sid], display[sid], statuses[sid] = float(exact), rounded, 'indexed'
                math[sid] = (f'{sid} on {row["observation_date"]}: 100 × '
                             f'({row["values"][sid]} {item["units"]} / {bases[sid]} {item["units"]} '
                             f'on {base_date}) = {exact} index points; displayed {rounded}.')
        result['rows'].append(dict(observation_date=row['observation_date'], values=values,
                                   display=display, statuses=statuses, math=math))
        chart_rows.append(dict(observation_date=row['observation_date'], values=values,
                               present=row['present']))
    result['status'] = 'available'
    result['reason'] = ''
    result['meaning'] = ('Indexed values compare each series with its own value on the common base date. '
                         'A value above or below 100 describes relative movement from that base, '
                         'not a comparison of the series’ absolute levels or original units.')
    result['assumptions'] = [
        'Each series uses its own positive, finite saved value on the exact same base observation date.',
        'Only compatible native frequencies are compared. No dates are filled, interpolated or aggregated.',
        'The selected ALFRED vintage or retrieval snapshot remains isolated for each series; later retrieval does not establish earlier publication availability.',
        'An index point is relative to the base. Original units, values and observation dates remain unchanged.',
    ]
    result['svg'] = comparison_svg(dict(units=result['units'], series=series, rows=chart_rows), recession_bands)
    return result
