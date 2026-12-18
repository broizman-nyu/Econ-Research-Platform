"""Explicit, versioned economic transformations. No I/O or mutable source records.

Calendar endpoint comparisons are performed independently within each vintage.
An intermediate missing month is not an input to a twelve-month endpoint comparison.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from decimal import Decimal, DecimalException, InvalidOperation, localcontext, ROUND_HALF_EVEN
import math

from .fred import ResearchError, canonical, digest, iso_date
from .native import normalize_native, period_index, profile_for
from .series_math import transform_rows

VERSION = '1.0.0'
BEA = 'https://www.bea.gov/help/faq/122'
BLS_CPI = 'https://www.bls.gov/cpi/factsheets/calculating-percent-changes.htm'
BLS_CPS = 'https://www.bls.gov/cps/factsheets/statistical-significance-unemployment-rate-change-over-time.htm'
M3 = 'https://www.census.gov/manufacturing/m3/'


def definitions(series_id: str, version: str = VERSION) -> dict:
    """Return a fresh catalog suitable for a future app's available-transformation selector."""
    if version != VERSION:
        raise ResearchError('Unsupported transformation version; no silent migration')
    profile = profile_for(series_id)
    specifications = {
        'GDPC1': [('qoq_pct',1,1,'Quarter-over-quarter growth (%)'),
                  ('qoq_annualized_pct',1,4,'Quarter-over-quarter growth (annualized %)'),
                  ('yoy_pct',4,1,'Year-over-year growth (%)')],
        'CPIAUCSL': [('mom_pct',1,1,'Month-over-month change (%, seasonally adjusted CPI)'),
                    ('yoy_pct',12,1,'Year-over-year change (%, seasonally adjusted CPI)')],
        'UNRATE': [('mom_pp',1,1,'Month-over-month change (percentage points)'),
                   ('yoy_pp',12,1,'Year-over-year change (percentage points)')],
        'PCEPI': [('yoy_pct',12,1,'Year-over-year PCE price inflation (%)')],
        'PCEPILFE': [('yoy_pct',12,1,'Year-over-year core PCE price inflation (%)')],
        'PCEC96': [('yoy_pct',12,1,'Year-over-year real PCE growth (%)')],
        'DGORDER': [('mom_pct',1,1,'Month-over-month change (%, nominal durable goods orders)')],
        'NEWORDER': [('mom_pct',1,1,'Month-over-month change (%, nominal core capital goods orders)')],
        'ANXAVS': [('mom_pct',1,1,'Month-over-month change (%, nominal core capital goods shipments)')],
    }.get(series_id,[])
    result = {}
    for name,lag,exponent,label in specifications:
        difference = series_id == 'UNRATE'
        result[name] = dict(id=name, version=version, series_id=series_id, label=label,
            lag_periods=lag, frequency=profile['frequency'], frequency_short=profile['frequency_short'],
            operation='difference' if difference else 'percent_change', exponent=exponent,
            formula='x[t] - x[t-lag]' if difference else f'100 * ((x[t] / x[t-lag]) ** {exponent} - 1)',
            units='percentage points' if difference else ('percent at annual rate' if exponent==4 else 'percent'),
            seasonal_adjustment=profile['seasonal_adjustment'],
            annual_rate_convention='annualized quarterly growth' if exponent==4 else 'not annualized',
            methodology_url=M3 if series_id in ('DGORDER','NEWORDER','ANXAVS') else BEA if series_id in ('GDPC1','PCEPI','PCEPILFE','PCEC96') else BLS_CPS if difference else BLS_CPI)
    return result


def select_transformations(series_id: str, selection: str) -> list[str]:
    catalog = definitions(series_id)
    chosen = list(catalog) if selection == 'all' else [s.strip() for s in selection.split(',')]
    if not chosen or len(chosen)!=len(set(chosen)) or any(s not in catalog for s in chosen):
        raise ResearchError('Unknown, empty or duplicate transformation for selected series')
    return chosen


def shift_period(value: str, frequency: str, periods: int) -> str:
    period_index(value, frequency)
    d = date.fromisoformat(value)
    month = d.year*12+d.month-1+periods*({'M':1,'Q':3,'A':12}[frequency])
    year, month = divmod(month,12)
    if not 1 <= year <= 9999:
        raise ResearchError('Requested history falls outside supported calendar')
    return date(year,month+1,1).isoformat()


def period_dates(start: str, end: str, frequency: str) -> list[str]:
    current=iso_date(start)
    iso_date(end)
    result=[]
    while current<=end:
        result.append(current)
        if current[:4]=='9999' and int(current[5:7])>=10:
            break
        current=shift_period(current,frequency,1)
    return result


def history_start(series_id: str, start: str, selected: list[str]) -> str:
    catalog=definitions(series_id)
    if not selected or any(s not in catalog for s in selected):
        raise ResearchError('Unsupported transformation selection')
    return shift_period(start,profile_for(series_id)['frequency_short'],-max(catalog[s]['lag_periods'] for s in selected))


def calculate(current: str | None, lagged: str | None, definition: dict) -> tuple[str | None,str]:
    """Decimal text result + explicit status. Ratios reject nonpositive denominators."""
    if current in (None,'.'):
        return None,'missing_current_value'
    if lagged in (None,'.'):
        return None,'missing_lag_value'
    try:
        x,y=Decimal(current),Decimal(lagged)
    except (InvalidOperation,TypeError,ValueError):
        return None,'invalid_input'
    if not x.is_finite() or not y.is_finite():
        return None,'invalid_input'
    if definition['operation']=='percent_change' and y<=0:
        return None,'invalid_denominator'
    if definition['operation']=='percent_change' and x<=0:
        return None,'invalid_input'
    try:
        with localcontext() as ctx:
            ctx.prec=50
            ctx.rounding=ROUND_HALF_EVEN
            value=x-y if definition['operation']=='difference' else 100*((x/y)**definition['exponent']-1)
        if not value.is_finite() or not math.isfinite(float(value)):
            return None,'invalid_numeric_result'
    except (DecimalException,OverflowError):
        return None,'invalid_numeric_result'
    return format(value,'f'),'ok'


def make_analysis_payload(source_payload: dict, start: str, end: str, selected: list[str],
                          preview: str | None = None, *, parent_snapshot_id: str | None = None) -> dict:
    """Wrap native response envelopes; never modify the source payload or saved snapshot."""
    sid=source_payload['series_id']
    catalog=definitions(sid)
    if not selected or len(selected)!=len(set(selected)) or any(s not in catalog for s in selected):
        raise ResearchError('Unsupported transformation selection')
    preview=preview or selected[0]
    if preview not in selected and preview!='level':
        raise ResearchError('Preview must be level or one of the selected transformations')
    payload=deepcopy(source_payload)
    payload.pop('normalized_sha256',None)
    payload.update(schema_version=3,analysis=dict(version=VERSION,output_start=iso_date(start),output_end=iso_date(end),
        transformations=selected,preview=preview,definitions={s:catalog[s] for s in selected},
        requested_history_start=history_start(sid,start,selected),parent_snapshot_id=parent_snapshot_id))
    return payload


def derive(source: dict, analysis: dict) -> list[dict]:
    """Pure calendar lookup; outputs a separate long table without changing source observations."""
    sid=source['series_id']
    catalog=definitions(sid,analysis['version'])
    selected=analysis['transformations']
    frequency=profile_for(sid)['frequency_short']
    start,end=iso_date(analysis['output_start']),iso_date(analysis['output_end'])
    period_index(start,frequency)
    if start>end:
        raise ResearchError('Output start exceeds output end')
    if not selected or len(selected)!=len(set(selected)) or any(s not in catalog for s in selected):
        raise ResearchError('Unsupported transformation selection')
    by_vintage={v:{} for v in source['selected_vintages']}
    for row in source['observations']:
        if row['series_id']!=sid or row['vintage_date'] not in by_vintage:
            raise ResearchError('Source contains a different series or unselected vintage')
        period_index(row['observation_date'],frequency)
        group=by_vintage[row['vintage_date']]
        if row['observation_date'] in group:
            raise ResearchError('Duplicate source period within vintage')
        group[row['observation_date']]=row
    result=[]
    for vintage in source['selected_vintages']:
        meta=source['metadata'][vintage]
        group=by_vintage[vintage]
        for day in period_dates(max(start,meta['observation_start']),min(end,meta['observation_end']),frequency):
            for name in selected:
                spec=catalog[name]
                lag_day=shift_period(day,frequency,-spec['lag_periods'])
                current,lag=group.get(day),group.get(lag_day)
                value=None
                if current is None:
                    status='missing_current_period'
                elif current['original_value']=='.':
                    status='missing_current_value'
                elif lag is None:
                    status='insufficient_history' if lag_day<max(source['query']['start'],meta['observation_start']) else 'missing_lag_period'
                elif any(current.get(k)!=lag.get(k) for k in ('units','frequency','seasonal_adjustment','annual_rate_convention')):
                    status='input_definition_mismatch'
                else:
                    value,status=calculate(current['original_value'],lag['original_value'],spec)
                result.append(dict(series_id=sid,vintage_date=vintage,observation_date=day,
                    period=day[:7] if frequency=='M' else f'{day[:4]} Q{(int(day[5:7])-1)//3+1}',
                    transformation=name,transformation_version=analysis['version'],label=spec['label'],
                    value=float(value) if value is not None else None,value_decimal=value,status=status,
                    units=spec['units'],frequency=spec['frequency'],seasonal_adjustment=meta['seasonal_adjustment'],
                    annual_rate_convention=spec['annual_rate_convention'],formula=spec['formula'],lag_periods=spec['lag_periods'],
                    current_input_date=day,lag_input_date=lag_day,
                    current_original_value=current['original_value'] if current else None,
                    lag_original_value=lag['original_value'] if lag else None,input_units=meta['units'],
                    input_annual_rate_convention=meta['annual_rate_convention'],
                    current_response_sha256=current['response_sha256'] if current else None,
                    lag_response_sha256=lag['response_sha256'] if lag else None,
                    current_retrieved_at=current['retrieved_at'] if current else None,
                    lag_retrieved_at=lag['retrieved_at'] if lag else None,
                    metadata_response_sha256=meta['metadata_response_sha256'],source_url=meta['source_url'],
                    methodology_url=spec['methodology_url']))
    if not result:
        raise ResearchError('No observation periods in requested output range')
    return result


def normalize_transformed(payload: dict) -> dict:
    analysis=payload['analysis']
    sid=payload['series_id']
    catalog=definitions(sid,analysis['version'])
    chosen=analysis['transformations']
    if not chosen or len(chosen)!=len(set(chosen)) or any(s not in catalog for s in chosen):
        raise ResearchError('Unsupported transformation selection')
    if analysis['definitions']!={s:catalog[s] for s in chosen}:
        raise ResearchError('Saved transformation definition differs from its version')
    if analysis['requested_history_start']!=history_start(sid,analysis['output_start'],chosen):
        raise ResearchError('Saved history requirement mismatch')
    if analysis['preview'] not in ['level',*chosen]:
        raise ResearchError('Invalid saved preview selection')
    if not payload['query']['start']<=analysis['output_start']<=analysis['output_end']<=payload['query']['end']:
        raise ResearchError('Output range exceeds the saved request range; no online fallback')
    # Legacy/native modes retain strict continuity. Analysis mode can explicitly represent omitted periods.
    source=normalize_native(payload,allow_gaps=True)
    return transform_native(source, analysis)


def transform_native(source, analysis):
    """Compute derived outputs from already validated native rows."""
    derived=derive(source,analysis)
    observations=[r for r in source['observations'] if analysis['output_start']<=r['observation_date']<=analysis['output_end']]
    if not observations:
        raise ResearchError('No source observations in requested output range')
    methods={**source['methods'],
        'derived_values':'Separate versioned derived table; source values unchanged. Explicit selected transformations only.',
        'derived_calendar':'Exact current and lag endpoints within a vintage; never use the previous available row. Intermediate periods are not inputs to endpoint comparisons.',
        'derived_missingness':'Absent required periods/values or invalid inputs produce null with a status; no filling, interpolation or zero substitution.',
        'derived_history':'Retrieve the maximum selected calendar lag before output start. Exports/charts retain the requested output range; source history is separate.',
        'derived_precision':'Decimal arithmetic with precision 50 and ROUND_HALF_EVEN; decimal result text retained, numeric CSV/XLSX uses floating point.',
        'derived_interpretation':'GDP annualized QoQ is four-quarter compounding, not a forecast. CPI changes use seasonally adjusted CPI, including YoY. UNRATE differences are percentage points, not percentage changes.',
        'derived_significance':'Mechanical changes do not establish statistical significance or an economic interpretation.',
        'validation':'Native identity, units, frequency, adjustment, bounds, counts and values checked; omitted calendar periods preserved and flagged by derived statuses.'}
    return {**source,'schema_version':3,'source_query':source['query'],
            'query':{**source['query'],'start':analysis['output_start'],'end':analysis['output_end']},
            'observations':observations,'source_observations':source['observations'],
            'analysis':analysis,'derived_observations':derived,'derived_sha256':digest(canonical(derived)),'methods':methods}


def chart_rows(data: dict, vintage: str | None = None) -> list[dict]:
    """Wide requested-range table for previews/Excel/app use; source records remain untouched."""
    vintage=vintage or data['selected_vintages'][-1]
    if vintage not in data['selected_vintages']:
        raise ResearchError('Chart vintage was not saved')
    sources={r['observation_date']:r for r in data['observations'] if r['vintage_date']==vintage}
    rows={}
    for r in data['derived_observations']:
        if r['vintage_date']!=vintage:
            continue
        day=r['observation_date']
        if day not in rows:
            rows[day]=dict(observation_date=day,period=r['period'],value=sources.get(day,{}).get('value'))
        rows[day][r['transformation']]=r['value']
    return list(rows.values())
