"""Presentation of verified engine records, without a second economic calculator."""
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
import json
from .resources_path import RESOURCE_ROOT
from pathlib import Path

from .fred import ResearchError
from .transformations import calculate, definitions

VERSION = '1.0.0'
CATEGORIES = {'Gross Domestic Product': 'Growth and national accounts',
              'Employment Situation': 'Labor', 'Consumer Price Index': 'Inflation and prices'}
_REGISTRY_CACHE: dict[tuple[str, int, int], dict[str, dict]] = {}


def _registry_by_id(root: Path | None = None) -> dict[str, dict]:
    base = root or RESOURCE_ROOT
    path = base / 'metadata/SERIES_REGISTRY.json'
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    cached = _REGISTRY_CACHE.get(key)
    if cached is None:
        _REGISTRY_CACHE.clear()
        cached = {r['identifier']: r for r in json.loads(path.read_bytes())['records']}
        _REGISTRY_CACHE[key] = cached
    return cached


def series_definition(series_id: str) -> dict:
    """Read the authoritative reviewed registry with mtime-validated in-memory caching."""
    from .native import PROFILES
    p = PROFILES.get(series_id, {})
    if p.get('coverage_version'):
        return dict(category=p['category'], definition=p['definition'], concept=p['meaning'], source_agency=p['source_agency'])
    record = _registry_by_id()[series_id]
    return dict(category=CATEGORIES[record['release_category']], definition=record['description'],
                concept=record['economic_concept'], source_agency=record['source_agency'])


def display_number(value: str) -> str:
    """Presentation rounding only; preserve the engine's unrounded decimal separately."""
    with localcontext() as ctx:
        ctx.prec = max(60, len(value) + 10)
        rounded = Decimal(value).quantize(Decimal('0.000001'), rounding=ROUND_HALF_EVEN)
    return format(abs(rounded) if rounded == 0 else rounded, 'f')


def explain(row: dict) -> dict:
    """Build one explanation from a derived record after normal pipeline validation/replay.

    Missing-period/definition statuses belong to derive, not calculate. Do not reinterpret them.
    """
    spec = definitions(row['series_id'], row['transformation_version'])[row['transformation']]
    for key in ('formula', 'lag_periods', 'units'):
        if row[key] != spec[key]:
            raise ResearchError('Learning record disagrees with its versioned calculation definition')
    current, lagged = row['current_original_value'], row['lag_original_value']
    current_date, lag_date = row['current_input_date'], row['lag_input_date']
    status = row['status']
    if status == 'ok':
        calculated, checked_status = calculate(current, lagged, spec)
        if checked_status != 'ok' or calculated != row['value_decimal'] or float(calculated) != row['value']:
            raise ResearchError('Learning result does not match the recorded calculation')
    elif row['value'] is not None or row['value_decimal'] is not None:
        raise ResearchError('Missing learning result contains a numeric value')
    reasons = {
        'missing_current_period': f'No source observation is saved for the required current period {current_date}.',
        'missing_current_value': f'The current observation for {current_date} is missing (source marker {current!r}).',
        'missing_lag_period': f'No source observation is saved for the exact required lag period {lag_date}; a neighboring period cannot replace it.',
        'missing_lag_value': f'The lag observation for {lag_date} is missing (source marker {lagged!r}).',
        'insufficient_history': f'The required lag period {lag_date} precedes the available history in this snapshot. Open a snapshot with that history or explicitly fetch it; inspection never retrieves data.',
        'invalid_denominator': f'The denominator at {lag_date} is {lagged}; this ratio requires a strictly positive denominator.',
        'invalid_input': f'Inputs at {current_date} and {lag_date} must be finite numbers; GDP/CPI levels must be positive.',
        'invalid_numeric_result': 'These inputs cannot produce a finite representable result under the calculation rules.',
        'input_definition_mismatch': f'The inputs at {current_date} and {lag_date} have incompatible units, frequency, adjustment or annual-rate conventions.',
    }
    if status != 'ok' and status not in reasons:
        raise ResearchError('Unsupported learning status')
    sid = row['series_id']
    if sid == 'UNRATE':
        meaning = 'Subtract two unemployment rates already expressed in percent. The signed result is a change in percentage points, not percent growth. A positive value means a higher measured unemployment rate; this arithmetic alone does not establish statistical significance.'
    elif sid in ('CPIAUCSL','PCEPI','PCEPILFE'):
        meaning = 'The relative change in the all-items urban consumer price index measures price inflation over the selected horizon. Positive values mean a higher price index; a smaller positive change means slower price growth, not falling prices. Both horizons here use seasonally adjusted CPI, including year-over-year.'
        if sid in ('PCEPI','PCEPILFE'):
            meaning = ('The year-over-year change in the BEA PCE price index measures inflation in the consumption basket. '
                       + ('This core index excludes food and energy.' if sid == 'PCEPILFE' else 'This headline index includes food and energy.')
                       + ' Positive growth means a higher price level; this is not growth in real spending.')
    elif sid == 'PCEC96':
        meaning = 'The year-over-year change in inflation-adjusted personal consumption expenditures measures real spending growth. The published level is at an annual rate; the ratio does not require another annualization and is not a forecast.'
    elif sid in ('DGORDER', 'NEWORDER', 'ANXAVS'):
        m3_descriptions = {
            'DGORDER': 'nominal manufacturers’ new orders for durable goods',
            'NEWORDER': 'nominal manufacturers’ new orders for nondefense capital goods excluding aircraft (core capital goods orders)',
            'ANXAVS': 'nominal manufacturers’ value of shipments for nondefense capital goods excluding aircraft (core capital goods shipments)',
        }
        flow_note = (
            'Orders reflect new commitments for future delivery rather than realized current-period equipment production.'
            if sid in ('DGORDER', 'NEWORDER')
            else 'Shipments reflect delivered capital equipment valued in current dollars rather than forward order commitments.'
        )
        meaning = (
            f'The relative change in {m3_descriptions[sid]} measures nominal monthly order or shipment momentum in the U.S. Census Bureau M3 survey. '
            f'{flow_note} Values are in current nominal dollars (not inflation-adjusted); price changes and real volume changes both affect the percentage change. This change is not annualized.'
        )
    elif sid == 'GDPC1':
        meaning = 'The relative change in inflation-adjusted domestic output measures real GDP growth over the selected horizon, rather than a change in current-dollar spending.'
        if spec['exponent'] == 4:
            meaning += ' The fourth power compounds this single quarterly pace for four quarters. It is an annualized rate, not realized year-over-year growth or a forecast.'
        else:
            meaning += ' This change is not annualized.'
    else:
        info = series_definition(sid)
        meaning = (
            f"The {spec['label'].lower()} measures the relative change in {info['definition'].rstrip('.')} "
            f"(input units: {row['input_units']})."
        )
        if spec['exponent'] == 4:
            meaning += ' The fourth power compounds a single quarterly pace over four quarters at an annualized rate.'
        elif spec['exponent'] == 12:
            meaning += ' The twelfth power compounds a single monthly pace over twelve months at an annualized rate.'
        else:
            meaning += ' This periodic change is not annualized.'
    horizon = ('one year earlier (same calendar period)' if spec['lag_periods'] in (4, 12)
               else 'the immediately preceding quarter' if row['frequency'].startswith('Quarterly') else 'the immediately preceding month')
    meaning += f' The comparison is with {horizon}. Short-run and year-over-year changes answer different questions; the earlier endpoint can create base effects.'
    assumptions = [
        f"Both inputs use vintage {row['vintage_date']}, native {row['frequency'].lower()} periods and {row['seasonal_adjustment']}. No cross-vintage mixing, frequency conversion or imputation.",
        'Exact calendar endpoints are required. Missing required periods/values remain missing, never zero; intermediate periods are not inputs to an endpoint comparison.',
        'A vintage is a provider change date, not necessarily the exact publication time. Revisions can change the inputs and result; retrieval time is separate.',
        'Published input rounding can differ from calculations made by the source agency with unrounded data.',
    ]
    if sid == 'GDPC1':
        assumptions.append('GDPC1 levels are seasonally adjusted at an annual rate (SAAR). Ratios compare the same scaling; do not divide these levels by four or annualize an already annualized growth rate. Chained-dollar components need not be additive.')
    if sid == 'CPIAUCSL':
        assumptions.append('Seasonal adjustment removes estimated recurring seasonal patterns and can be revised. These SA changes are not interchangeable with headline unadjusted (NSA) changes. The index base is not a percent inflation rate.')
    if sid in ('DGORDER', 'NEWORDER', 'ANXAVS'):
        assumptions.append('Census M3 series are reported in millions of current (nominal) dollars, seasonally adjusted. Because values are not deflated, nominal percent changes combine quantity and price movements.')
    inputs = [dict(variable='x[t]', date=current_date, original_value=current, units=row['input_units']),
              dict(variable='x[t-lag]', date=lag_date, original_value=lagged, units=row['input_units'])]
    substitution = spec['formula'].replace('x[t-lag]', f'({lagged})').replace('x[t]', f'({current})') if status == 'ok' else None
    result = display_number(row['value_decimal']) if status == 'ok' else None
    links = [dict(label='Official calculation methodology', url=spec['methodology_url']),
             dict(label='Source series definition', url=row['source_url'])]
    if sid == 'CPIAUCSL':
        links.append(dict(label='BLS seasonal adjustment and revisions', url='https://www.bls.gov/cpi/seasonal-adjustment/'))
    return dict(learning_version=VERSION, observation_date=row['observation_date'], vintage=row['vintage_date'],
                transformation=row['transformation'], transformation_version=row['transformation_version'],
                equation=spec['formula'], variables=f"t is the selected observation period; x is the published source level in {row['input_units']}; lag = {spec['lag_periods']} {row['frequency'].lower()} periods. ** means exponentiation. Both x values come from the same vintage.",
                inputs=inputs, substituted_arithmetic=substitution, result_decimal=row['value_decimal'],
                result_display=result, units=row['units'], status=status,
                unavailable_reason=reasons.get(status), economic_meaning=meaning, assumptions=assumptions,
                rounding='Result shown to six decimal places using half-even rounding; maximum display rounding difference is 0.0000005 in the stated output units. Inputs retain published strings. The engine uses 50-digit Decimal arithmetic; CSV/Excel numeric values use floating point. No rounded intermediate is used.',
                links=links)


def learning_records(data: dict) -> list[dict]:
    """Deterministic, network-free explanation artifact, reproducible from a saved selection."""
    if data.get('schema_version')==7 and not data['metadata']['snapshot'].get('program'):
        from .census import DEFINITIONS, SOC, FOOTNOTES
        meta=data['metadata']['snapshot']
        assumptions=[
            'Monthly, seasonally adjusted annual rate (SAAR), in thousands of units. Census multiplies the seasonally adjusted monthly estimate by 12. This annualized pace is not the actual number recorded that month, a growth rate, a forecast or a realized annual total. The app preserves the published annual-rate level without further scaling.',
            'Permits are authorizations; starts mark excavation for footings or foundations; completions mark finished construction (including finished flooring). These stages occur at different times and are not interchangeable. Units count dwellings, not buildings; total includes single-family and multifamily units.',
            'Seasonal adjustment removes recurring seasonal patterns, not unusual weather. Publicly owned housing, HUD-code manufactured homes, group quarters and conversions in existing structures are excluded.',
            meta['caveat'],data['methods']['vintages'],meta['revision_flag_availability'],
            'Permits cover permit-issuing places and are subject to nonsampling error and imputation. Starts use the Survey of Construction including nonpermit areas, with sampling and nonsampling error. The API error_data field identifies sampling-error rows; it is not a preliminary/revision flag. Those rows are not combined with levels.',
            'Observation month, source update text and retrieval UTC differ. This snapshot does not establish historical as-of availability. No interpolation, imputation by the app or frequency conversion.']
        if meta.get('coverage_version'):
            assumptions[1]='Permits, starts and completions are different stages, not interchangeable measures. Units count dwellings, not buildings. '+meta['structure_scope']
        return [dict(learning_version=VERSION,observation_date=r['observation_date'],vintage=None,
            transformation='level',transformation_version='native',equation='x[t] (original level; no calculation)',
            variables='t is the observation month. x[t] is the published level in thousands of units at a seasonally adjusted annual rate.',
            inputs=[dict(variable='Published observation',date=r['observation_date'],original_value=r['original_value'],units=r['units'])],
            substituted_arithmetic=None,result_decimal=r['original_value'].replace(',','') if not r['missing'] else None,
            result_display=display_number(r['original_value'].replace(',','')) if not r['missing'] else None,
            units=r['units'],status=r['status'],unavailable_reason=('No usable Census value for '+r['observation_date']+'; '+r['status']+'. Missing source code: '+str(r['original_value'])+'. No value was substituted.' if r['missing'] else None),
            economic_meaning=meta['meaning'],assumptions=assumptions,
            rounding='Original source text and native precision are preserved. Display separators and rounding never alter source observations or exported values.',
            links=[dict(label='Census units and annual rates',url=DEFINITIONS),dict(label='Starts and completions definitions',url=SOC),dict(label='Source methodology',url=meta['methodology_url']),dict(label='Revisions and source notes',url=FOOTNOTES)]) for r in data['observations']]
    if data.get('schema_version') in (2,5,6,7,8) and next(iter(data['metadata'].values())).get('coverage_version'):
        return [dict(learning_version=VERSION,observation_date=r['observation_date'],vintage=r['vintage_date'],
            transformation='level',transformation_version='native',equation='Published value (no local calculation)',
            variables='t is the observation period; x[t] is the source-published value in '+r['units']+'.',
            inputs=[dict(variable='Published observation',date=r['observation_date'],original_value=r['original_value'],units=r['units'])],
            substituted_arithmetic=None,result_decimal=r['original_value'].replace(',','') if not r['missing'] else None,
            result_display=display_number(r['original_value'].replace(',','')) if not r['missing'] else None,
            units=r['units'],status=r['status'],unavailable_reason=('No published value for '+r['period']+'; '+r['status']+'. No missing value is converted to zero.'+(' Source marker: '+str(r['original_value'])+'.' if data.get('schema_version')==7 else '') if r['missing'] else None),
            economic_meaning=meta['meaning'],assumptions=meta['assumptions']+[meta['caveat'],data['methods']['vintages']],
            rounding='Original source text and exported precision are unchanged. Chart/table rounding is presentation only.',
            links=[dict(label='Official methodology',url=meta['methodology_url']),dict(label='Official source table',url=meta['source_url'])]) for r in data['observations'] for meta in [data['metadata'][r['vintage_date'] if data.get('schema_version')==2 else 'snapshot']]]
    if data.get('schema_version')==6:
        from .bea import HANDBOOK, CHAINED, ANNUAL
        meta=data['metadata']['snapshot']
        assumptions=[
            'Quarterly, seasonally adjusted at an annual rate (SAAR). Annual-rate scaling expresses the quarterly flow at a yearly pace; it is not a growth rate, forecast or realized full-year total. No division by four or growth calculation is applied.',
            'Chained-dollar levels adjust for price changes using chain-type quantity measures. Weights change across periods, so components generally cannot be added together or used directly as GDP contribution shares.',
            meta['caveat'],data['methods']['vintages'],meta['unit_interpretation'],
            'Observation quarter, response production time, table revision note and retrieval timestamp are distinct. Exact publication time is unknown. Missing values are not zero; no interpolation or cross-provider reconciliation is applied.']
        return [dict(learning_version=VERSION,observation_date=r['observation_date'],vintage=None,
            transformation='level',transformation_version='native',equation='x[t] (original level; no calculation)',
            variables='t is the observation quarter. x[t] is the source level in '+r['units']+' at an annual rate.',
            inputs=[dict(variable='Published observation',date=r['observation_date'],original_value=r['original_value'],units=r['units'])],
            substituted_arithmetic=None,result_decimal=r['original_value'].replace(',','') if not r['missing'] else None,
            result_display=display_number(r['original_value'].replace(',','')) if not r['missing'] else None,
            units=r['units'],status=r['status'],unavailable_reason=('No published BEA value for '+r['observation_date']+'; '+r['status']+'. Source markers/notes are retained.' if r['missing'] else None),
            economic_meaning=meta['meaning'],assumptions=assumptions,
            rounding='Original comma-formatted source text and native numeric scale are preserved. Display rounding never changes exports.',
            links=[dict(label='BEA NIPA concepts and methods',url=HANDBOOK),dict(label='Chained dollars and nonadditivity',url=CHAINED),dict(label='Annual-rate levels',url=ANNUAL),dict(label='Official source table',url=meta['source_url'])]) for r in data['observations']]
    if data.get('schema_version')==5:
        meta=data['metadata']['snapshot']
        return [dict(learning_version=VERSION,observation_date=r['observation_date'],vintage=None,
          transformation='level',transformation_version='native',equation='x[t] (original level; no calculation)',
          variables='t is the observation month. x[t] is the published native level; no lag or transformation is applied.',
          inputs=[dict(variable='x[t]',date=r['observation_date'],original_value=r['original_value'],units=r['units'])],
          substituted_arithmetic=r['original_value'] if r['value'] is not None else None,
          result_decimal=r['original_value'].replace(',','') if r['value'] is not None else None,
          result_display=display_number(r['original_value'].replace(',','')) if r['value'] is not None else None,
          units=r['units'],status=r['status'],unavailable_reason=(f"No usable BLS value for {r['observation_date']}; {r['status']}. Footnotes: {r['footnotes']}" if r['missing'] else None),
          economic_meaning=meta['meaning'],assumptions=[meta['caveat'],data['methods']['vintages'],
            'Monthly, seasonally adjusted. Observation month, retrieval time and publication time are different. No historical vintage or exact publication timestamp is supplied.',
            'Footnotes for this observation: '+json.dumps(r['footnotes'])],
          rounding='Original source text is preserved. Numeric display uses six decimal places; no economic transformation or annualization.',
          links=[dict(label='Official methodology',url=meta['methodology_url']),dict(label='BLS source series',url=meta['source_url'])]) for r in data['observations']]
    return [explain(row) for row in data.get('derived_observations', [])]
