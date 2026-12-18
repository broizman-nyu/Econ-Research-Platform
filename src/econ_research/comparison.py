"""Compare completed app selections without changing their saved source evidence."""
from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal, localcontext
import html
from pathlib import Path

from .excel_export import write_comparison_xlsx
from .fred import ResearchError, canonical


COLORS = ('#245a92', '#c05b35', '#257164', '#7756a6', '#a97919', '#8b3f65')
BEA_REAL_QUARTERLY_LEVELS = frozenset({
    'BEA_GDP', 'BEA_PCE', 'BEA_GPDI', 'BEA_GOV', 'BEA_EXPORTS', 'BEA_IMPORTS',
    'BEA_DURABLES', 'BEA_NONDURABLES', 'BEA_SERVICES', 'BEA_NONRES', 'BEA_RESIDENTIAL',
})
HOUSEHOLD_DEBT_SERVICE_RATIOS = frozenset({'TDSP', 'MDSP', 'CDSP'})
M3_BUSINESS_INVESTMENT = frozenset({'DGORDER', 'NEWORDER', 'ANXAVS'})
M3_MOM_KEY = ('derived calculation', 'Census M3 nominal orders and shipments month-over-month percent change')
QUARTERLY_GROWTH_KEY = ('comparable growth rates', 'seasonally adjusted annualized quarter-over-quarter growth')
BEA_QUARTERLY_PUBLISHED_GROWTH = {
    'BEA_GDP_GROWTH': 'annual rate',  # Original GDP growth profile.
    'BEA_PCE_INFLATION': 'annualized quarterly growth',
    'BEA_CORE_PCE_INFLATION': 'annualized quarterly growth',
    'BEA_GDP_PRICE_GROWTH': 'annualized quarterly growth',
}
DFA_ASSET_COMPONENTS = frozenset({
    'WFRBLB50081','WFRBLN40054','WFRBLN09027','WFRBLT01000',
    'WFRBLB50083','WFRBLN40056','WFRBLN09029','WFRBLT01002',
    'WFRBLB50095','WFRBLN40068','WFRBLN09041','WFRBLT01014',
    'WFRBLDEB50','WFRBLDEN40','WFRBLDEN09','WFRBLTOP1DE',
})


def _unit_key(units: str) -> str:
    # FRED transformations use lower-case "percent"; native rates use "Percent".
    return 'percent' if units.strip().lower() == 'percent' else units


def _reviewed_quarterly_growth(result: dict) -> bool:
    if (result.get('frequency') != 'Quarterly'
            or result.get('seasonal_adjustment') != 'Seasonally Adjusted Annual Rate'
            or result.get('units', '').strip().lower() != 'percent at annual rate'):
        return False
    sid = result['series_id']
    calculation = result.get('calculation', 'level')
    convention = result.get('annual_rate_convention')
    if sid == 'GDPC1':
        # Legacy app selections report the basis of the input levels instead of the rate.
        return (calculation == 'qoq_annualized_pct'
                and result.get('provider') in (None, 'FRED/ALFRED')
                and convention in ('annual rate', 'annualized quarterly growth'))
    return (sid in BEA_QUARTERLY_PUBLISHED_GROWTH and calculation == 'level'
            and result.get('provider') == 'BEA'
            and result.get('measure_kind') == 'source-published calculation'
            and convention == BEA_QUARTERLY_PUBLISHED_GROWTH[sid])


def measure_key(result: dict) -> tuple:
    """Classify the displayed measure using reviewed metadata, not label similarity."""
    calculation = result.get('calculation', 'level')
    if _reviewed_quarterly_growth(result):
        return QUARTERLY_GROWTH_KEY
    if (calculation == 'mom_pct' and result['series_id'] in M3_BUSINESS_INVESTMENT
            and result.get('units') == 'percent' and result.get('frequency') == 'Monthly'
            and result.get('seasonal_adjustment') == 'Seasonally Adjusted'
            and result.get('annual_rate_convention') == 'not annualized'
            and result.get('source_agency') == 'U.S. Census Bureau'):
        return M3_MOM_KEY
    if calculation != 'level':
        return ('derived calculation', calculation)
    if (result['series_id'] in {'EIUIR', 'EIUIQ'}
            and result.get('provider') == 'BLS'
            and result.get('measure_kind', 'native level') == 'native level'
            and result.get('units') == 'Index 2000=100'
            and result.get('frequency') == 'Monthly'
            and result.get('seasonal_adjustment') == 'Not Seasonally Adjusted'
            and result.get('annual_rate_convention') == 'not annualized'):
        return ('native level', 'BLS import/export merchandise price index')
    if (result['series_id'] in DFA_ASSET_COMPONENTS and result.get('units') == 'Millions of Dollars'
            and result.get('frequency') == 'Quarterly'
            and result.get('seasonal_adjustment') == 'Not Seasonally Adjusted'
            and result.get('annual_rate_convention') == 'not annualized'
            and result.get('group_scheme') == 'DFA wealth percentile'):
        return ('native level', 'DFA household assets and selected components')
    if (result['series_id'] in HOUSEHOLD_DEBT_SERVICE_RATIOS
            and result.get('measure_kind') == 'source-published calculation'
            and result.get('source_agency') == 'Board of Governors of the Federal Reserve System (US)'
            and result.get('units') == 'Percent'
            and result.get('frequency') == 'Quarterly'
            and result.get('seasonal_adjustment') == 'Seasonally Adjusted'
            and result.get('annual_rate_convention') == 'not annualized'):
        return ('source-published calculation', 'Federal Reserve household debt-service ratio')
    if (result['series_id'] in BEA_REAL_QUARTERLY_LEVELS
            and result.get('provider') == 'BEA'
            and result.get('units') == 'Millions of chained (2017) dollars'
            and result.get('frequency') == 'Quarterly'
            and result.get('seasonal_adjustment') == 'Seasonally Adjusted Annual Rate'
            and result.get('annual_rate_convention') == 'annual rate'
            and result.get('measure_kind', 'native level') == 'native level'):
        return ('native level', 'BEA real chained-2017-dollar NIPA quarterly flow')
    return (result.get('measure_kind', 'native level'),
            result.get('concept_group') or result['series_id'])


def comparison_data(results: list[dict], *, selected_date: str | None = None,
                    view: str = 'level', base_date: str | None = None) -> dict:
    # The existing aggregate UNRATE run predates grouped CPS mappings. Its official
    # population is the same civilian noninstitutional age-16+ CPS universe.
    if any(result.get('group_scheme') == 'CPS age group' for result in results):
        results = [({**result, 'concept_group': 'CPS unemployment rate SA',
                     'population': 'civilian noninstitutional population age 16 and older',
                     'group_scheme': 'CPS age group', 'group_label': 'all persons',
                     'group_reference': 'CPS individual age in years'}
                    if result['series_id'] == 'UNRATE' and result.get('calculation', 'level') == 'level'
                    and result.get('units') == 'Percent' and result.get('frequency') == 'Monthly'
                    and result.get('seasonal_adjustment') == 'Seasonally Adjusted' else result)
                   for result in results]
    if not 2 <= len(results) <= len(COLORS):
        raise ResearchError('Choose 2 to 6 displayed indicators for one graph.')
    ids = [result['series_id'] for result in results]
    if len(ids) != len(set(ids)):
        raise ResearchError('Choose each indicator once for a comparison.')
    units = results[0]['units']
    indexed = view in ('indexed', 'base_change')
    keys = [measure_key(result) for result in results] if not indexed else []
    quarterly_growth = bool(keys) and all(key == QUARTERLY_GROWTH_KEY for key in keys)
    if indexed and any(result.get('calculation', 'level') != 'level' for result in results):
        raise ResearchError('Shared-base indexing requires original source values; choose Original level for every indicator.')
    if quarterly_growth:
        units = 'Percent at annual rate'
    elif not indexed and any(_unit_key(result['units']) != _unit_key(units) for result in results[1:]):
        raise ResearchError('All indicators on one graph must have compatible displayed output units.')
    if not indexed and measure_key(results[0]) == ('source-published calculation', 'BEA real nonresidential investment annualized quarter-over-quarter growth') and any(result['frequency'] != results[0]['frequency'] for result in results[1:]):
        raise ResearchError('Investment growth comparison requires matching native frequencies; no frequency conversion is applied.')
    if not indexed and measure_key(results[0]) == M3_MOM_KEY and any(result['frequency'] != results[0]['frequency'] for result in results[1:]):
        raise ResearchError('M3 month-over-month comparison requires matching native frequencies.')
    measure_type = ('derived calculation', 'shared-base index') if indexed else keys[0]
    if not indexed and any(key != measure_type for key in keys[1:]):
        raise ResearchError('These displayed calculations have different measure types or economic concepts; matching unit labels alone are insufficient.')
    group_fields = ('population', 'group_scheme', 'group_reference')
    if not indexed and any(result.get('group_scheme') for result in results):
        if any(not result.get('group_scheme') for result in results):
            raise ResearchError('Grouped and ungrouped populations cannot be compared without reviewed common definitions.')
        for field in group_fields:
            if any(result.get(field) != results[0].get(field) for result in results[1:]):
                raise ResearchError(f'Group comparison has incompatible {field.replace("_", " ")} definitions.')
        if any(result.get('frequency') != results[0].get('frequency') for result in results[1:]):
            raise ResearchError('Group comparison requires matching native frequencies; no frequency conversion is applied.')
    for field, label in (('seasonal_adjustment', 'seasonal adjustment'),
                         ('annual_rate_convention', 'annual-rate convention')):
        if quarterly_growth and field == 'annual_rate_convention':
            continue  # Validated above against each reviewed rate's source/selection metadata.
        if not indexed and any(result.get(field) != results[0].get(field) for result in results[1:]):
            raise ResearchError(f'These displayed calculations have different {label}; choose matching measurement bases.')
    series = []
    dates = set()
    by_id = {}
    for result in results:
        sid = result['series_id']
        values = {row['observation_date']: row['value'] for row in result['rows']}
        dates.update(values)
        if values and result['frequency'].startswith(('Monthly','Quarterly','Annual')):
            step = 1 if result['frequency'].startswith('Monthly') else 3 if result['frequency'].startswith('Quarterly') else 12
            first, last = min(values), max(values)
            current = date.fromisoformat(first)
            while current.isoformat() <= last:
                dates.add(current.isoformat())
                month = current.year * 12 + current.month - 1 + step
                current = date(month // 12, month % 12 + 1, 1)
        by_id[sid] = values
        series.append({key: result.get(key) for key in ('series_id', 'title', 'provider', 'calculation', 'label', 'measure_kind', 'concept_group',
            'population', 'group_scheme', 'group_label', 'group_reference',
            'units', 'frequency', 'seasonal_adjustment', 'annual_rate_convention', 'vintage', 'start', 'end', 'origin', 'retrieved_at',
            'source_agency', 'source_url', 'methodology_url')}
            | {'provider': result.get('provider') or 'FRED/ALFRED',
               'snapshot_id': result['details']['snapshot_id'], 'color': COLORS[len(series)]})
    rows = [{'observation_date': day, 'values': {sid: by_id[sid].get(day) for sid in ids},
             'statuses': {sid: ('observed' if by_id[sid][day] is not None else 'missing source value') if day in by_id[sid] else 'no observation on this date' for sid in ids},
             'present': [sid for sid in ids if day in by_id[sid]]}
            for day in sorted(dates)]
    if not rows or not any(value is not None for row in rows for value in row['values'].values()):
        raise ResearchError('The selected indicators have no numeric observations to graph.')
    native_rows = None
    native_units = units if quarterly_growth or all(result['units'] == units for result in results) else 'Mixed units; see each series metadata'
    if view != 'level':
        if not indexed and (view != 'yoy_pct' or not all(result.get('group_scheme') for result in results)
                or any(result['frequency'] not in ('Annual', 'Quarterly') for result in results)
                or any(result['frequency'] != results[0]['frequency'] for result in results)):
            raise ResearchError('This comparison view requires compatible annual or quarterly group series.')
        native_rows = [{'observation_date': row['observation_date'], 'values': dict(row['values'])} for row in rows]
        if indexed:
            if not isinstance(base_date, str) or base_date not in dates:
                raise ResearchError('Choose an observed common base period for indexed comparison.')
            bases = {sid: by_id[sid].get(base_date) for sid in ids}
            if any(value is None or (value <= 0 if view == 'indexed' else value == 0) for value in bases.values()):
                raise ResearchError('Index = 100 requires positive base values; change / absolute base requires nonzero base values for every indicator. Choose a different date or calculation.')
            for row in rows:
                for sid in ids:
                    value = row['values'][sid]
                    if value is not None:
                        with localcontext() as context:
                            context.prec = 50
                            current, base = Decimal(str(value)), Decimal(str(bases[sid]))
                            row['values'][sid] = float(current / base * 100 if view == 'indexed' else (current - base) / abs(base) * 100)
            units = 'Index (common base period = 100)' if view == 'indexed' else 'Change divided by absolute base value (%)'
        else:
            for row in rows:
                previous = f'{int(row["observation_date"][:4])-1:04d}{row["observation_date"][4:]}'
                for sid in ids:
                    value, lag = row['values'][sid], by_id[sid].get(previous)
                    row['values'][sid] = float((Decimal(str(value)) / Decimal(str(lag)) - 1) * 100) if value is not None and lag is not None and value > 0 and lag > 0 else None
            units = 'Percent change from prior year'
        for row in rows:
            for sid in ids:
                if row['values'][sid] is None and row['statuses'][sid] == 'observed':
                    row['statuses'][sid] = 'missing comparison input'
    overlap = sum(all(row['values'][sid] is not None for sid in ids) for row in rows)
    if any(result.get('group_scheme') for result in results) and not overlap:
        raise ResearchError('Selected groups have no shared date with native numeric values; choose overlapping periods.')
    if selected_date is not None:
        if not isinstance(selected_date, str) or selected_date not in {row['observation_date'] for row in rows}:
            raise ResearchError('Selected comparison date is unavailable in the aligned native observations.')
        point = next(row for row in rows if row['observation_date'] == selected_date)
        if any(point['values'][sid] is None for sid in ids):
            raise ResearchError('Selected comparison date lacks a native value for at least one group.')
    else:
        point = None
    note = 'Actual native observation dates and gaps are shown without frequency conversion or filling. Each blank cell identifies a missing source value or absent observation.'
    if view == 'yoy_pct': note += ' Year-over-year changes use exact prior-year native endpoints and require positive inputs; native values are retained separately.'
    if view == 'indexed': note += f' Each series is divided by its own positive native value at {base_date} and multiplied by 100; native values are retained separately.'
    if view == 'indexed': note += ' Indexing compares relative paths across different units and concepts; it does not make their economic definitions, seasonal adjustments or annual-rate conventions identical. Percentage-valued series are indexed as relative ratios, not percentage-point changes.'
    if view == 'base_change': note += f' Each value is (value minus its own {base_date} value) divided by the absolute base value, times 100. This permits signed balances with a nonzero base. It is not a growth rate or percentage-point change; definitions, seasonal adjustments and annual-rate conventions remain distinct.'
    if any(result.get('group_scheme') for result in results):
        if results[0].get('group_scheme') == 'annual before-tax income quintile of complete income reporters':
            note += ' CE group boundaries are source-published and change each year. The all-consumer-unit estimate includes incomplete income reporters and is not the arithmetic mean of ranked quintiles.'
        elif results[0].get('group_scheme') == 'DFA wealth percentile':
            note += ' DFA balance-sheet groups use modeled household wealth ranks; assets, liabilities and net worth are distinct source-published stocks, not automatically additive chart lines.'
            if measure_type == ('native level', 'DFA household assets and selected components'):
                note += ' Real estate, equities plus mutual funds, and deposits are selected asset components, not an exhaustive breakdown; no values are summed.'
        elif results[0].get('group_scheme') == 'Debt type':
            note += ' New York Fed Consumer Credit Panel / Equifax debt types describe credit-report balances; 90+ day rates are shares of outstanding balances, not transitions. No values are summed.'
        note += ' Differences and trends do not establish causation.'
    if measure_type == ('native level', 'BEA real chained-2017-dollar NIPA quarterly flow'):
        note += ' These chained-dollar GDP levels and components are plotted for comparison; their values are not additive.'
    if quarterly_growth:
        note += ' These rates share an annualized quarter-over-quarter scale. Real output growth and price inflation remain distinct measures. No rate is recalculated or annualized again.'
    if measure_type == ('source-published calculation', 'Federal Reserve household debt-service ratio'):
        note += ' Total, mortgage, and consumer debt-service ratios are separate source-published lines; no ratios are added or recalculated.'
    m3_chart = set(ids) == M3_BUSINESS_INVESTMENT and measure_type == M3_MOM_KEY
    if m3_chart:
        note += ' DGORDER covers total durable goods orders; NEWORDER is a proxy for planned business equipment spending; ANXAVS tracks shipments and is a proxy for current equipment investment. Orders and shipments differ. Source levels are nominal, not inflation-adjusted, and none directly measures AI investment.'
    return {'units': units, 'native_units': native_units, 'view': view, 'base_date': base_date if indexed else None,
            'native_rows': native_rows, 'measure_type': measure_type, 'series': series, 'rows': rows, 'overlap_dates': overlap,
            'selected_point': point,
            'note': note, **({'title': 'US Durable Goods and Business Capital Investment'} if m3_chart else {})}


def comparison_svg(data: dict, recession_bands: list[dict] | None = None) -> str:
    if data.get('comparison_kind')=='frequency':
        from .frequency_comparison import configured_svg
        return configured_svg(data)
    rows, series = data['rows'], data['series']
    values = [float(row['values'][s['series_id']]) for row in rows for s in series
              if row['values'][s['series_id']] is not None]
    low, high = min(values), max(values)
    pad = max((high - low) * .12, abs(high) * .005, .01)
    low, high = low - pad, high + pad
    left, right, top, bottom = 110, 1090, 145, 475
    first, last = date.fromisoformat(rows[0]['observation_date']).toordinal(), date.fromisoformat(rows[-1]['observation_date']).toordinal()
    x = lambda day: left + (date.fromisoformat(day).toordinal() - first) / max(1, last - first) * (right - left)
    y = lambda value: bottom - (float(value) - low) / (high - low) * (bottom - top)
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="650" viewBox="0 0 1200 650">',
           '<rect width="1200" height="650" fill="white"/>', '<g font-family="Arial, sans-serif" fill="#172536">']
    for band in recession_bands or []:
        if first == last:
            start_x, end_x = (left, right) if band['start_ordinal'] <= first <= band['end_ordinal'] else (left, left)
        else:
            start_x = max(left, min(right, left + (band['start_ordinal'] - first) / (last - first) * (right - left)))
            end_x = max(left, min(right, left + (band['end_ordinal'] - first) / (last - first) * (right - left)))
        if end_x > start_x:
            out.append(f'<rect class="recession-band" x="{start_x:.2f}" y="{top}" width="{end_x-start_x:.2f}" height="{bottom-top}" fill="#e9edf1"><title>NBER historical recession: {html.escape(band["label"])}</title></rect>')
    def label(px, py, value, size=15):
        out.append(f'<text x="{px}" y="{py}" font-size="{size}">{html.escape(str(value))}</text>')
    label(40, 45, data.get('title', 'Indicator comparison'), 25)
    label(40, 75, f"{data['units']} | Native observation dates; no frequency conversion", 16)
    for i in range(5):
        value = low + (high - low) * i / 4
        yy = y(value)
        out.append(f'<line x1="{left}" x2="{right}" y1="{yy:.2f}" y2="{yy:.2f}" stroke="#dce2e9"/>')
        label(12, f'{yy + 5:.2f}', f'{value:,.3f}')
    for s in series:
        segment = []
        for row in rows:
            if s['series_id'] not in row['present']:
                if data.get('view') in ('indexed', 'base_change'):
                    day = date.fromisoformat(row['observation_date'])
                    frequency = s['frequency']
                    expected = (day.day == 1 and (not frequency.startswith('Quarterly') or day.month in (1,4,7,10))
                                and (not frequency.startswith('Annual') or day.month == 1))
                    if frequency.startswith(('Monthly','Quarterly','Annual')) and not expected:
                        continue  # Another series' date is not a missing native period here.
                if segment:
                    out.append(f'<polyline points="{" ".join(segment)}" fill="none" stroke="{s["color"]}" stroke-width="3"/>')
                    segment = []
                continue
            value = row['values'][s['series_id']]
            if value is None:
                if segment:
                    out.append(f'<polyline points="{" ".join(segment)}" fill="none" stroke="{s["color"]}" stroke-width="3"/>')
                    segment = []
                continue
            xx, yy = x(row['observation_date']), y(value)
            segment.append(f'{xx:.2f},{yy:.2f}')
            out.append(f'<circle cx="{xx:.2f}" cy="{yy:.2f}" r="3" fill="{s["color"]}"/>')
        if segment:
            out.append(f'<polyline points="{" ".join(segment)}" fill="none" stroke="{s["color"]}" stroke-width="3"/>')
    for index in sorted({round(i * (len(rows) - 1) / min(4, len(rows) - 1)) for i in range(min(4, len(rows) - 1) + 1)} if len(rows) > 1 else {0}):
        label(f'{x(rows[index]["observation_date"])-24:.2f}', 505, rows[index]['observation_date'], 13)
    for index, s in enumerate(series):
        yy = 535 + index * 22
        out.append(f'<line x1="40" x2="66" y1="{yy-5}" y2="{yy-5}" stroke="{s["color"]}" stroke-width="4"/>')
        label(75, yy, f'{s["series_id"]}: {s["title"]}', 13)
    out.append('</g></svg>')
    return '\n'.join(out)


def export_comparison(data: dict, output: Path, *, xlsx: bool = True, recession_bands: list[dict] | None = None) -> None:
    import io
    from .io_safety import atomic_write_bytes, atomic_write_text
    output.mkdir(parents=True, exist_ok=False)
    atomic_write_bytes(output / 'comparison.json', canonical(data))
    atomic_write_text(output / 'preview.svg', comparison_svg(data, recession_bands=recession_bands), encoding='utf-8')
    ids = [s['series_id'] for s in data['series']]
    buf = io.StringIO()
    writer = csv.writer(buf)
    if data.get('comparison_kind')=='frequency':
        writer.writerow(['Observation date', *[field for s in data['series'] for field in (s['series_id']+' ['+s['units']+']',s['series_id']+' status')]])
        writer.writerows([row['observation_date'], *[value for sid in ids for value in (row['values'][sid],row['statuses'][sid])]] for row in data['rows'])
    else:
        writer.writerow(['Observation date', *ids])
        writer.writerows([row['observation_date'], *(row['values'][sid] for sid in ids)] for row in data['rows'])
    atomic_write_text(output / 'comparison.csv', buf.getvalue(), encoding='utf-8-sig')
    if data.get('native_rows'):
        nbuf = io.StringIO()
        writer = csv.writer(nbuf)
        writer.writerow(['Observation date', *[s['series_id']+' ['+s['original_units']+']' if data.get('comparison_kind')=='frequency' else s['series_id'] for s in data['series']]])
        writer.writerows([row['observation_date'], *(row['values'][sid] for sid in ids)] for row in data['native_rows'])
        atomic_write_text(output / 'comparison-native.csv', nbuf.getvalue(), encoding='utf-8-sig')
    if xlsx:
        write_comparison_xlsx(data, output / 'comparison.xlsx')
