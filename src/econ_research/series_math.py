"""Provider-independent calendar conversion followed by explicit transformations.

Inputs belong to one series and one vintage/snapshot. Never mutates source rows.
"""
from calendar import monthrange
from datetime import date, timedelta
import math
from statistics import stdev

from .fred import ResearchError

FREQUENCIES = {'D': 'Daily', 'W': 'Weekly', 'M': 'Monthly', 'Q': 'Quarterly', 'A': 'Annual'}
AGGREGATIONS = ['automatic', 'average', 'sum', 'last', 'first', 'minimum', 'maximum']
TRANSFORMATIONS = {
    'level': 'Original level', 'change': 'Absolute change', 'pct_change': 'Percentage change',
    'mom_pct': 'Month-over-month', 'qoq_pct': 'Quarter-over-quarter', 'yoy_pct': 'Year-over-year',
    'mom_annualized_pct': 'Monthly annualized growth', 'qoq_annualized_pct': 'Quarterly annualized growth',
    'index': 'Index to base period', 'log': 'Natural logarithm',
    'rolling_average': 'Rolling average', 'rolling_std': 'Rolling standard deviation (sample)',
    'pp_change': 'Percentage-point change',
    'bp_change': 'Basis-point change',
}


def frequency_code(value):
    if value in FREQUENCIES:
        return value
    for code, label in FREQUENCIES.items():
        if str(value).startswith(label):
            return code
    raise ResearchError('Unsupported observation frequency.')


def period_start(day, frequency):
    d = date.fromisoformat(day)
    f = frequency_code(frequency)
    if f == 'A': return date(d.year, 1, 1).isoformat()
    if f == 'Q': return date(d.year, (d.month-1)//3*3+1, 1).isoformat()
    if f == 'M': return date(d.year, d.month, 1).isoformat()
    return day


def next_period(day, frequency, count=1):
    d = date.fromisoformat(day)
    f = frequency_code(frequency)
    if f in ('D', 'W'):
        return (d + timedelta(days=count*(7 if f == 'W' else 1))).isoformat()
    n = d.year*12+d.month-1+count*{'M':1,'Q':3,'A':12}[f]
    return date(n//12, n%12+1, 1).isoformat()


def measurement_metadata(meta):
    """Use explicit reviewed fields first; conservative unit/convention fallbacks."""
    units = meta.get('original_units', meta.get('units', ''))
    annual = meta.get('annual_rate_convention', '')
    kind = meta.get('indicator_type')
    growth = (meta.get('already_percentage_change', False) or kind=='growth rate'
              or str(meta.get('cl_unit','')).lower().startswith('percent change')
              or 'growth' in annual or 'change' in units.lower())
    if not kind:
        if growth: kind = 'growth rate'
        elif 'index' in units.lower(): kind = 'index'
        elif units.lower() in ('percent','rate','percentage points'): kind = 'rate'
        else: kind = 'unknown'
    annualized = meta.get('annualization_status', annual)
    annualized_text=str(annualized).lower()
    default = meta.get('default_aggregation_method')
    if not default:
        default = ('last' if kind == 'stock' else 'average' if kind in ('index','rate','growth rate')
                   or (kind == 'flow' and ('annual' in annualized_text or annualized_text=='saar') and not annualized_text.startswith('not '))
                   else 'sum' if kind == 'flow' else None)
    return dict(native_frequency=meta.get('native_frequency', meta.get('frequency')),
                supported_api_frequencies=meta.get('supported_api_frequencies', []),
                original_units=units, seasonal_adjustment=meta.get('seasonal_adjustment'),
                annualization_status=annualized, indicator_type=kind,
                default_aggregation_method=default, already_percentage_change=bool(growth),
                source_table=meta.get('table_name'), source_series_identifier=meta.get('series_code',meta.get('series_id')))


def _number(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (ValueError, TypeError, OverflowError): return None


def convert_frequency(rows, source_frequency, target_frequency='native', method='automatic', *,
                      metadata=None, partial_periods=False, as_of=None):
    source = frequency_code(source_frequency)
    target = source if target_frequency == 'native' else frequency_code(target_frequency)
    if list(FREQUENCIES).index(target) < list(FREQUENCIES).index(source):
        raise ResearchError('Cannot convert lower-frequency observations to a higher frequency; interpolation is disabled.')
    if target != source and target not in ('M','Q','A'):
        raise ResearchError('Choose monthly, quarterly or annual conversion.')
    if target != source and measurement_metadata(metadata or {})['already_percentage_change']:
        raise ResearchError('Source-published growth rates cannot be aggregated into a new period growth rate. Retrieve the native target frequency or select the underlying level/index, convert it, then calculate growth.')
    aliases = {'end_of_period':'last','beginning_of_period':'first','min':'minimum','max':'maximum','auto':'automatic','mean':'average'}
    if isinstance(method,str):method=method.lower().replace(' ','_')
    method = aliases.get(method, method)
    if method not in AGGREGATIONS: raise ResearchError('Unknown aggregation method.')
    if method == 'automatic':
        method = measurement_metadata(metadata or {})['default_aggregation_method']
        if target != source and not method:
            raise ResearchError('Automatic aggregation needs reviewed stock, flow, index or rate metadata. Choose a method explicitly.')
        method=aliases.get(method,method)
        if target!=source and method not in AGGREGATIONS:raise ResearchError('Unknown metadata aggregation method.')
    observations = {}
    for row in rows:
        day = period_start(row['observation_date'], source)
        if day in observations: raise ResearchError('Duplicate observations in a calendar period.')
        observations[day] = _number(row.get('value'))
    if not observations: return []
    if source == target:
        result=[]
        current, end = min(observations), max(observations)
        while current <= end:
            value=observations.get(current)
            result.append(dict(observation_date=current,value=value,status='observed' if value is not None else 'missing source observation',inputs=[current],preliminary=False))
            current=next_period(current,source)
        return result
    grouped = {}
    for day, value in observations.items(): grouped.setdefault(period_start(day,target), {})[day]=value
    current, end = min(grouped), max(grouped)
    today = date.fromisoformat(as_of) if as_of else date.today()
    result=[]
    while current <= end:
        stop=next_period(current,target)
        group=grouped.get(current,{})
        expected=[]
        if source in ('M','Q'):
            day=current
            while day < stop:
                expected.append(day);day=next_period(day,source)
        elif source == 'W':
            # Fixed seven-day source calendar, anchored to an actual provider date.
            anchor=date.fromisoformat(min(observations)); start=date.fromisoformat(current)
            day=start+timedelta(days=(anchor-start).days % 7)
            while day.isoformat()<stop:
                expected.append(day.isoformat());day+=timedelta(days=7)
        else:
            day=date.fromisoformat(current)
            # Business-day financial series may explicitly declare their calendar.
            business=(metadata or {}).get('observation_calendar') == 'business_days'
            while day.isoformat()<stop:
                if not business or day.weekday()<5: expected.append(day.isoformat())
                day+=timedelta(days=1)
        complete = bool(expected) and all(group.get(d) is not None for d in expected) and date.fromisoformat(stop)<=today
        values=[group[d] for d in sorted(group) if group[d] is not None]
        preliminary=not complete and partial_periods and bool(values)
        value=None
        if complete or preliminary:
            value={'sum':lambda:sum(values),'average':lambda:math.fsum(values)/len(values),
                   'first':lambda:values[0],'last':lambda:values[-1],
                   'minimum':lambda:min(values),'maximum':lambda:max(values)}[method]()
        result.append(dict(observation_date=current,value=value,
                           status='preliminary partial period' if preliminary else 'complete period' if complete else 'incomplete period',
                           preliminary=preliminary, aggregation_method=method, inputs=sorted(group),
                           expected_observations=len(expected), available_observations=len(values)))
        current=stop
    return result


def transform_rows(rows, frequency, transformation='level', *, metadata=None, window=3, base_period=None):
    f=frequency_code(frequency)
    if transformation not in TRANSFORMATIONS: raise ResearchError('Unknown transformation.')
    meta=measurement_metadata(metadata or {})
    ratios={'pct_change','mom_pct','qoq_pct','yoy_pct','mom_annualized_pct','qoq_annualized_pct'}
    if meta['already_percentage_change'] and transformation in ratios:
        raise ResearchError('This source already reports a growth rate. Select a level/index input to calculate growth or annualize.')
    if transformation.startswith('mom_') and f!='M': raise ResearchError('Monthly growth requires monthly display frequency.')
    if transformation.startswith('qoq_') and f!='Q': raise ResearchError('Quarterly growth requires quarterly display frequency.')
    if transformation=='yoy_pct' and f not in ('M','Q','A'): raise ResearchError('Year-over-year requires monthly, quarterly or annual data.')
    percentage_units=meta['original_units'].lower()
    if transformation == "bp_change":
        from .statistics_profiles import YIELDS
        if (metadata or {}).get("identifier") not in YIELDS or percentage_units != "percent":
            raise ResearchError("Basis-point changes require a registered yield expressed in percent.")
    if transformation=='pp_change' and (meta['indicator_type'] not in ('rate','growth rate') or not ('percent' in percentage_units or percentage_units=='rate')):
        raise ResearchError('Percentage-point change requires a percentage/rate series.')
    if transformation.startswith('rolling_') and (isinstance(window,bool) or not isinstance(window,int) or not 2<=window<=1000):
        raise ResearchError('Rolling window must contain 2 to 1000 observations.')
    lookup={r['observation_date']:r for r in rows}
    base=lookup.get(period_start(base_period,f)) if base_period else None
    if transformation=='index' and (not base or base['value'] is None or base['value']<=0):
        raise ResearchError('Choose a base period with a positive observation.')
    output=[]
    for row in rows:
        x=row['value']; value=None; status=row['status']; used=[row]
        try:
            if x is not None:
                if transformation=='level': value=x
                elif transformation=='log':
                    if x<=0: raise ValueError()
                    value=math.log(x)
                elif transformation=='index': value=100*x/base['value'];used.append(base)
                elif transformation.startswith('rolling_'):
                    used=[lookup.get(next_period(row['observation_date'],f,-i)) for i in range(window)]
                    if any(r is None or r['value'] is None for r in used): status='insufficient rolling history'
                    else:
                        nums=[r['value'] for r in used]
                        value=math.fsum(nums)/window if transformation=='rolling_average' else stdev(nums)
                else:
                    lag={'M':12,'Q':4,'A':1}[f] if transformation=='yoy_pct' else 1
                    prior=lookup.get(next_period(row['observation_date'],f,-lag));used.append(prior)
                    if prior is None or prior['value'] is None: status='missing lag observation'
                    elif transformation == 'bp_change': value = (x - prior['value']) * 100
                    elif transformation in ('change','pp_change'): value=x-prior['value']
                    else:
                        y=prior['value']
                        if y<=0 or (transformation.endswith('annualized_pct') and x<=0): raise ValueError()
                        exponent=12 if transformation=='mom_annualized_pct' else 4 if transformation=='qoq_annualized_pct' else 1
                        value=100*((x/y)**exponent-1)
                if value is not None and not math.isfinite(value): raise ValueError()
        except (ValueError,OverflowError,ZeroDivisionError): value=None;status='invalid transformation input'
        preliminary=any(r and r.get('preliminary') for r in used)
        if value is not None and preliminary: status='preliminary partial-period input'
        output.append({**row,'value':value,'status':status,'preliminary':preliminary,'transformation':transformation})
    units=('Percent at annual rate' if transformation in ('mom_annualized_pct','qoq_annualized_pct') else 'percent' if transformation in ratios else 'bp' if transformation=='bp_change' else 'percentage points' if transformation=='pp_change'
           else 'Index (base period = 100)' if transformation=='index' else 'Natural log of '+meta['original_units']
           if transformation=='log' else meta['original_units'])
    return output, units
