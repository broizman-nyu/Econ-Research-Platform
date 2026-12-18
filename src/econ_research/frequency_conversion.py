"""Universal calendar conversion and preserved legacy saved-pair arithmetic."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation, localcontext, ROUND_HALF_EVEN

from .comparison import COLORS, comparison_svg
from .fred import ResearchError
from .series_math import convert_frequency
from .recession_context import chart_context


METHODS = {'sum': 'Sum of three monthly observations',
           'average': 'Arithmetic average of three monthly observations',
           'last': 'Last monthly observation in the quarter'}


def _quarter_index(day: str) -> int:
    d = date.fromisoformat(day)
    return d.year * 4 + (d.month - 1) // 3


def _quarter_months(index: int) -> list[str]:
    year, quarter = divmod(index, 4)
    return [date(year, quarter * 3 + month, 1).isoformat() for month in (1, 2, 3)]


def _decimal(value) -> Decimal | None:
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def aggregate_three(values: list, method: str) -> tuple[str, str] | None:
    """One engine supplies chart number, table text and worked explanation."""
    if method not in METHODS or len(values) != 3:
        return None
    numbers = [_decimal(value) for value in values]
    if any(value is None for value in numbers):
        return None
    with localcontext() as context:
        context.prec = 50
        context.rounding = ROUND_HALF_EVEN
        result = (sum(numbers) if method == 'sum' else
                  sum(numbers) / Decimal(3) if method == 'average' else numbers[2])
        return str(result), format(result, '.6f')


def quarterly_pair(rows: list[dict], selections: list[dict], start: str, end: str,
                   methods: list[str] | None, show_recessions: bool = False) -> dict:
    result = dict(status='unavailable', reason='', rows=[], charts=[], series=[],
                  calculation_version='1.0.0')
    if methods is None or methods == ['none', 'none']:
        result['reason'] = 'Choose an explicit quarterly conversion method for every monthly series to compare quarterly values.'
        return result
    if not isinstance(methods, list) or len(methods) != 2 or any(not isinstance(m, str) for m in methods):
        raise ResearchError('Choose one valid conversion method for each saved series.')
    frequencies = [selection['frequency'] for selection in selections]
    if any(not frequency.startswith(('Monthly', 'Quarterly')) for frequency in frequencies):
        result['reason'] = 'Only monthly-to-quarterly conversion is supported; weekly, daily and other frequencies remain native.'
        return result
    for frequency, method in zip(frequencies, methods):
        if frequency.startswith('Monthly') and method not in METHODS:
            result['reason'] = 'Choose sum, arithmetic average or last observation for each monthly series; no method is inferred from metadata.'
            return result
        if frequency.startswith('Quarterly') and method != 'native':
            result['reason'] = 'A quarterly series stays native; quarterly-to-monthly conversion is unsupported.'
            return result
    if not any(frequency.startswith('Monthly') for frequency in frequencies):
        result['reason'] = 'No monthly series is selected for conversion; both series are already native quarterly.'
        return result
    sources = {row['observation_date']: row for row in rows}
    series = []
    for selection, method in zip(selections, methods):
        original_units = selection['units']
        result_units = f'Sum of monthly {original_units}' if method == 'sum' else original_units
        series.append(dict(series_id=selection['series_id'], title=selection['title'],
                           source_frequency=selection['frequency'], frequency='Quarterly',
                           method=method, method_label=METHODS.get(method, 'Native quarterly observation'),
                           source_units=original_units, units=result_units,
                           seasonal_adjustment=selection.get('seasonal_adjustment'),
                           annual_rate_convention=selection.get('annual_rate_convention'),
                           vintage=selection['vintage'], vintage_kind=selection['vintage_kind'],
                           snapshot_id=selection['snapshot_id'], retrieved_at=selection['retrieved_at'],
                           source_agency=selection['source_agency'], source_url=selection['source_url'],
                           color=COLORS[len(series)]))
    result['series'] = series
    for index in range(_quarter_index(start), _quarter_index(end) + 1):
        months = _quarter_months(index)
        quarter_date = months[0]
        values, displays, statuses, explanations, inputs = {}, {}, {}, {}, {}
        for item in series:
            sid, method = item['series_id'], item['method']
            if method == 'native':
                source = sources.get(quarter_date) if start <= quarter_date <= end else None
                status = source['statuses'][sid] if source else 'outside selected date range'
                value = source['values'][sid] if source else None
                valid = _decimal(value) if status == 'observed' else None
                values[sid], displays[sid] = (float(valid), str(valid)) if valid is not None else (None, None)
                statuses[sid] = 'native quarterly observation' if valid is not None else status
                explanations[sid] = (f'{sid} {index // 4}Q{index % 4 + 1}: native saved quarterly value '
                                     f'{valid} {item["source_units"]} on {quarter_date}; no conversion.' if valid is not None else
                                     f'{sid} {index // 4}Q{index % 4 + 1}: native quarterly value unavailable ({status}).')
                inputs[sid] = [dict(date=quarter_date, value=value, status=status)]
                continue
            month_inputs = []
            for day in months:
                source = sources.get(day) if start <= day <= end else None
                status = source['statuses'][sid] if source else 'outside selected date range'
                value = source['values'][sid] if source else None
                month_inputs.append(dict(date=day, value=value, status=status))
            inputs[sid] = month_inputs
            invalid = [f'{entry["date"]}: {entry["status"]}' for entry in month_inputs
                       if entry['status'] != 'observed' or _decimal(entry['value']) is None]
            computed = aggregate_three([entry['value'] for entry in month_inputs], method) if not invalid else None
            if computed is None:
                reason = '; '.join(invalid) if invalid else 'invalid saved numeric value'
                values[sid], displays[sid], statuses[sid] = None, None, f'incomplete quarter: {reason}'
                explanations[sid] = f'{sid} {index // 4}Q{index % 4 + 1}: no derived quarterly value; {reason}. All three calendar months are required.'
            else:
                exact, rounded = computed
                values[sid], displays[sid], statuses[sid] = float(exact), rounded, 'derived quarterly'
                source_values = ', '.join(f'{entry["date"]}={entry["value"]}' for entry in month_inputs)
                formula = (' + '.join(str(entry['value']) for entry in month_inputs) if method == 'sum' else
                           '(' + ' + '.join(str(entry['value']) for entry in month_inputs) + ') / 3' if method == 'average' else
                           str(month_inputs[2]['value']))
                explanations[sid] = (f'{sid} {index // 4}Q{index % 4 + 1}: {source_values} {item["source_units"]}; '
                                     f'{METHODS[method]} = {formula} = {exact} {item["units"]}; displayed {rounded}.')
        result['rows'].append(dict(period=f'{index // 4}Q{index % 4 + 1}', observation_date=quarter_date,
                                   values=values, display=displays, statuses=statuses,
                                   math=explanations, inputs=inputs))
    result['status'] = 'available'
    result['reason'] = ''
    result['meaning'] = ('These are arithmetic quarterly summaries of saved monthly observations, not agency-published quarterly data. '
                         'A sum totals three monthly reported numbers; an average is their unweighted mean; last uses the third month. '
                         'Economic suitability depends on whether the source is a flow, stock, rate, index or annualized measure.')
    result['assumptions'] = [
        'Every derived quarter requires valid saved observations for all three exact calendar months inside the selected date range; otherwise it stays missing.',
        'No method is inferred from metadata. Summing rates, indexes, stocks or annualized monthly measures may lack useful economic meaning; review each source definition.',
        'Arithmetic average gives each month equal weight. Last observation uses the third month only after all three months are present.',
        'Native quarterly observations remain native. Source monthly values, vintages, retrieval snapshots, missing markers and saved provenance are unchanged.',
        'No interpolation, fill, seasonal adjustment, annual-rate conversion, quarterly-to-monthly or provider request occurs.',
    ]
    shared = series[0]['units'] == series[1]['units']
    result['chart_mode'] = 'shared axis' if shared else 'separate panels'
    for group in ([series] if shared else [[item] for item in series]):
        chart_rows = [dict(observation_date=row['observation_date'], values=row['values'],
                           present=[item['series_id'] for item in group]) for row in result['rows']]
        has_value = any(row['values'][item['series_id']] is not None for row in result['rows'] for item in group)
        context = chart_context(chart_rows, group) if show_recessions else None
        result['charts'].append(dict(series_ids=[item['series_id'] for item in group], units=group[0]['units'],
                                     recession_context=context,
                                     svg=comparison_svg(dict(units=group[0]['units'], series=group, rows=chart_rows),
                                                        context['bands'] if context else None) if has_value else None))
    return result
