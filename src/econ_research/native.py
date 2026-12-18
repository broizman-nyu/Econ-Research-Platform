"""Native monthly/quarterly normalization with reviewed, configurable series profiles.

Schema 1 remains in normalize.py for exact replay of legacy two-vintage snapshots.
These profiles define the deliberately limited reviewed catalog, not all of FRED.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
import re

from .fred import ResearchError, choose_vintages, decode_response, iso_date
from .normalize import page_rows

PROFILES = {
    'GDPC1': dict(title='Real Gross Domestic Product', frequency='Quarterly', frequency_short='Q',
        seasonal_adjustment='Seasonally Adjusted Annual Rate', seasonal_adjustment_short='SAAR',
        units_pattern=r'Billions of (?:Chained \d{4}|1987) Dollars', scale='billions',
        source_agency='U.S. Bureau of Economic Analysis', dataset='National Income and Product Accounts',
        geography='United States', annual_rate_convention='annual rate'),
    'UNRATE': dict(title='Unemployment Rate', frequency='Monthly', frequency_short='M',
        seasonal_adjustment='Seasonally Adjusted', seasonal_adjustment_short='SA',
        units_pattern='Percent', scale='percent', source_agency='U.S. Bureau of Labor Statistics',
        dataset='Current Population Survey (Household Survey)', geography='United States',
        annual_rate_convention='not annualized'),
    'CPIAUCSL': dict(title='Consumer Price Index for All Urban Consumers: All Items in U.S. City Average',
        frequency='Monthly', frequency_short='M', seasonal_adjustment='Seasonally Adjusted',
        seasonal_adjustment_short='SA', units_pattern='Index 1982-1984=100', scale='index',
        source_agency='U.S. Bureau of Labor Statistics', dataset='Consumer Price Index',
        geography='U.S. city average', annual_rate_convention='not annualized'),
}

from .fred_coverage import PROFILES as COVERAGE_PROFILES
PROFILES.update(COVERAGE_PROFILES)
from .release_series import PROFILES as RELEASE_PROFILES
PROFILES.update(RELEASE_PROFILES)

METHODS = {
    'normalization': 'Native source values only. No growth, annualization, rebasing or other transformations.',
    'missingness': 'Source dot becomes null, never zero; original strings retained. No filling or interpolation.',
    'dates': 'Observation date is calendar period start; vintage date is a provider change date; retrieval timestamp is UTC.',
    'publication': 'Exact publication timestamp remains unknown. last_updated and query-clipped real-time bounds are not publication dates.',
    'vintages': 'List all available provider change dates through as_of; fetch observations only for selected vintages. Not a complete release calendar.',
    'alignment': 'One series per run at native monthly or quarterly frequency. No aggregation, mixed-frequency alignment or cross-vintage sample intersection.',
    'units': 'Preserve native units and adjustment per vintage. SAAR level scaling is distinct from a calculated growth rate. Do not compare levels across differing bases.',
    'validation': 'Reviewed series identity, units, frequency and adjustment; contiguous calendar dates, counts, bounds, missingness and numeric domain checks. Retain valid extremes.',
    'metadata_origin': 'Agency, dataset and geography are reviewed official-series-page definitions; response fields and notes are preserved separately in immutable raw bytes.',
    'replay': 'Rebuild only from saved raw envelopes and verify the normalized hash; no current metadata, cache or network lookup.',
}

def profile_for(series_id):
    if series_id not in PROFILES:
        raise ResearchError('Series has no reviewed metadata profile; select a supported catalog indicator')
    return PROFILES[series_id]

def period_index(value, frequency, *, require_start=True):
    d = date.fromisoformat(iso_date(value))
    if frequency=='W':return d.toordinal()
    step = {'M': 1, 'Q': 3, 'A': 12}.get(frequency)
    if step is None:
        raise ResearchError('Unsupported native frequency')
    if require_start and (d.day != 1 or (d.month-1) % step):
        raise ResearchError('Observation/request start must be a native calendar period start')
    return d.year*(12//step)+(d.month-1)//step

def validate_native_range(series_id,start,end):
    p=profile_for(series_id);iso_date(start);iso_date(end);period_index(start,p['frequency_short'])
    if start>end:raise ResearchError('Start date must be on or before end date.')
    if p.get('coverage_version'):
        if int(end[:4])-int(start[:4])+1>10:raise ResearchError('Select at most ten inclusive calendar years for expanded FRED coverage.')
        if start<p.get('minimum_reviewed_date','1776-07-04'):raise ResearchError('This indicator supports reviewed dates from '+p['minimum_reviewed_date']+'. Earlier calendar/methodology regimes are not yet verified.')


def weekly_source_date(anchor,profile):
    """Reviewed PMMS Thursday-holiday convention; preserve actual Wednesday labels."""
    from datetime import timedelta
    if profile.get('weekly_calendar')=='PMMS':
        holiday=(anchor.month,anchor.day) in ((1,1),(6,19),(7,4),(11,11),(12,25)) or (anchor.month==11 and 22<=anchor.day<=28)
        if anchor.weekday()==3 and holiday:return anchor-timedelta(days=1)
    return anchor


def metadata_for(entry, vintage, series_id):
    profile = profile_for(series_id)
    obj = decode_response(entry)
    records = obj.get('seriess')
    if not isinstance(records, list) or len(records) != 1 or not isinstance(records[0], dict):
        raise ResearchError('Expected one series metadata record')
    meta = records[0]
    expected = {k: profile[k] for k in ('title','frequency','frequency_short','seasonal_adjustment','seasonal_adjustment_short')}
    if meta.get('id') != series_id or any(meta.get(k) != v for k,v in expected.items()):
        raise ResearchError('Series identity, frequency or adjustment metadata mismatch')
    if series_id == 'INDPRO' and meta.get('units') == 'Index 2017=100':
        # Retain the previous reviewed base and wording for exact historical replay.
        profile = {**profile, 'units': meta['units'], 'scale': meta['units'],
                   'units_pattern': re.escape(meta['units']),
                   'assumptions': [a.replace('2022=100', '2017=100') for a in profile['assumptions']]}
    if not isinstance(meta.get('units'), str) or not re.fullmatch(profile['units_pattern'], meta['units']):
        raise ResearchError('Unreviewed units; verify official vintage metadata before continuing')
    for container in (obj, meta):
        if not iso_date(container.get('realtime_start')) <= vintage <= iso_date(container.get('realtime_end')):
            raise ResearchError('Metadata interval excludes selected vintage')
    for key in ('observation_start','observation_end'):
        period_index(meta.get(key), profile['frequency_short'])
    if meta['observation_start'] > meta['observation_end']:
        raise ResearchError('Invalid metadata date bounds')
    result = {**meta, **{k:profile[k] for k in ('source_agency','dataset','geography','scale','annual_rate_convention')},
            'retrieval_provider':'FRED/ALFRED', 'source_url':f'https://fred.stlouisfed.org/series/{series_id}',
            'seasonal_adjustment_normalized':'seasonally adjusted',
            'metadata_retrieved_at':entry['retrieved_at'], 'metadata_response_sha256':entry['sha256'],
            'publication_timestamp':None}
    if profile.get('coverage_version'):
        result.update({k:v for k,v in profile.items() if k not in ('units_pattern',)})
        result['seasonal_adjustment_normalized']=profile['seasonal_adjustment'].lower()
    return result

def normalize_native(payload, *, allow_gaps=False):
    sid = payload['series_id']
    profile = profile_for(sid)
    freq = profile['frequency_short']
    if payload.get('evidence_kind') not in ('live API','synthetic fixture'):
        raise ResearchError('Missing evidence classification')
    query = payload['query']
    start, end, as_of = [iso_date(query[k]) for k in ('start','end','as_of')]
    validate_native_range(sid,start,end)
    if start > end or as_of < '1776-07-04':
        raise ResearchError('Invalid requested range')
    all_entries = payload['vintage_pages'] + [e for g in payload['vintages'].values() for e in [g['metadata'],*g['observations']]]
    for e in all_entries:
        decode_response(e)
        if e['request']['parameters']['series_id'] != sid:
            raise ResearchError('Saved request series mismatch')
    for e in payload['vintage_pages']:
        p = e['request']['parameters']
        if e['request']['endpoint'] != 'series/vintagedates' or p.get('realtime_start') != '1776-07-04' or p.get('realtime_end') != as_of:
            raise ResearchError('Vintage-list request scope mismatch')
    available = [v for v,_ in page_rows(payload['vintage_pages'],'vintage_dates')]
    chosen = choose_vintages(available, query['selection'], as_of)
    if set(payload['vintages']) != set(chosen):
        raise ResearchError('Saved vintage data do not match requested selection')
    metadata, observations = {}, []
    for vintage in chosen:
        group = payload['vintages'][vintage]
        for i,e in enumerate([group['metadata'],*group['observations']]):
            p = e['request']['parameters']
            if e['request']['endpoint'] != ('series' if i == 0 else 'series/observations') or p.get('realtime_start') != vintage or p.get('realtime_end') != vintage:
                raise ResearchError('Request does not pin selected vintage')
            if i and (p.get('units') != 'lin' or p.get('output_type') != 1 or p.get('observation_start') != start or p.get('observation_end') != end or 'frequency' in p or 'aggregation_method' in p):
                raise ResearchError('Request must preserve native units, frequency and date range')
        meta = metadata_for(group['metadata'], vintage, sid)
        metadata[vintage] = meta
        actual, usable = [], 0
        first_row=len(observations);extended=bool(profile.get('coverage_version'))
        for raw,e in page_rows(group['observations'],'observations'):
            if not isinstance(raw,dict):
                raise ResearchError('Malformed observation')
            obj = decode_response(e)
            if obj.get('units') != 'lin' or obj.get('output_type') != 1:
                raise ResearchError('Response transformed source values')
            for container in (obj,raw):
                if not iso_date(container.get('realtime_start')) <= vintage <= iso_date(container.get('realtime_end')):
                    raise ResearchError('Observation interval excludes selected vintage')
            period = iso_date(raw.get('date'))
            index = period_index(period, freq)
            if not start <= period <= end or not meta['observation_start'] <= period <= meta['observation_end']:
                raise ResearchError('Observation outside request or metadata coverage')
            if freq=='W':
                from datetime import timedelta
                day=date.fromisoformat(period)
                if profile.get('weekly_calendar')=='PMMS':
                    if day.weekday() not in (2,3):raise ResearchError('PMMS source date is neither reviewed Thursday nor holiday Wednesday.')
                    anchor=day+timedelta(days=3-day.weekday())
                    if weekly_source_date(anchor,profile)!=day:raise ResearchError('PMMS observation date does not match its reviewed holiday schedule.')
                    index=anchor.toordinal()
                elif day.weekday()!=profile['weekday']:raise ResearchError('Weekly observation date differs from the reviewed source weekday.')
            if actual and (index<=actual[-1] or (not extended and not allow_gaps and index!=actual[-1]+1)):
                raise ResearchError('Duplicate, unsorted or missing native period dates')
            actual.append(index)
            original = raw.get('value')
            if not isinstance(original,str):
                raise ResearchError('Original observation value must be a string')
            value = None
            if original != '.':
                try:
                    value = Decimal(original)
                except InvalidOperation:
                    raise ResearchError('Invalid numeric observation') from None
                if not value.is_finite() or abs(value) > Decimal('1e15'):
                    raise ResearchError('Nonfinite or unsupported numeric magnitude')
                bad=(value<=0 if profile.get('domain')=='positive' else value<0 if profile.get('domain')=='nonnegative' else False) if extended else ((sid == 'UNRATE' and not 0 <= value <= 100) or (sid != 'UNRATE' and value <= 0))
                if bad:
                    raise ResearchError('Value outside reviewed series domain')
                usable += 1
            observations.append(dict(series_id=sid, vintage_date=vintage, observation_date=period,
                period=period if freq=='W' else period[:7] if freq == 'M' else period[:4] if freq == 'A' else f'{period[:4]} Q{(int(period[5:7])-1)//3+1}',
                value=float(value) if value is not None else None, original_value=original,
                units=meta['units'], frequency=meta['frequency'], seasonal_adjustment=meta['seasonal_adjustment'],
                annual_rate_convention=meta['annual_rate_convention'], geography=meta['geography'],
                source_realtime_start=raw['realtime_start'], source_realtime_end=raw['realtime_end'],
                publication_timestamp=None, retrieved_at=e['retrieved_at'], response_sha256=e['sha256'],
                source_url=meta['source_url'], missing=value is None))
            if extended:observations[-1]['status']='missing_source_value' if value is None else 'ok'
        if not usable:
            raise ResearchError('Selected vintage has no usable observations')
        if extended:
            from datetime import timedelta
            if freq=='W':
                left=date.fromisoformat(max(start,meta['observation_start']));right=date.fromisoformat(min(end,meta['observation_end']))
                left+=timedelta(days=(profile['weekday']-left.weekday())%7)
                days=[weekly_source_date(date.fromordinal(i),profile).isoformat() for i in range(left.toordinal(),right.toordinal()+(2 if profile.get('weekly_calendar')=='PMMS' else 1),7)]
                days=[d for d in days if max(start,meta['observation_start'])<=d<=min(end,meta['observation_end'])]
            else:
                from .transformations import period_dates
                days=period_dates(max(start,meta['observation_start']),min(end,meta['observation_end']),freq)
            existing={r['observation_date']:r for r in observations[first_row:]}
            template=observations[first_row]
            for day in days:
                if day not in existing:
                    existing[day]={**template,'observation_date':day,'period':day if freq=='W' else day[:7] if freq=='M' else day[:4] if freq=='A' else f'{day[:4]} Q{(int(day[5:7])-1)//3+1}',
                      'value':None,'original_value':None,'missing':True,'status':'missing_source_period','source_realtime_start':None,'source_realtime_end':None,'response_sha256':None}
            observations[first_row:]=[existing[d] for d in sorted(existing)]
        else:
            expected = list(range(period_index(max(start,meta['observation_start']),freq),
                                 period_index(min(end,meta['observation_end']),freq,require_start=False)+1))
            if not allow_gaps and actual != expected:
                raise ResearchError('Response omits boundary periods within metadata coverage')
    methods=METHODS if not profile.get('coverage_version') else {**METHODS,
      'dates':'Monthly/quarterly dates label native periods; weekly dates retain the reviewed source week-ending day. Vintage/change date and retrieval UTC are separate.',
      'alignment':'One series at its native frequency. No aggregation or frequency conversion. Reviewed weekly dates use exact seven-day steps.',
      'missingness':'Original dot values and omitted expected native periods remain null, never zero. No interpolation or bridging of missing periods.',
      'validation':'Reviewed identity, units, frequency, adjustment, numeric domain, exact native calendar, ordering and duplicates. Source publication notes retained.'}
    if profile.get('weekly_calendar')=='PMMS':
        methods={**methods,'alignment':'One native weekly PMMS observation per reviewed Thursday anchor; source Wednesday dates are preserved for Thursday holidays. No duplicate weeks or invented Thursday rows; no frequency conversion.'}
    if freq=='A':
        methods={**methods,'dates':'Monthly, quarterly and annual dates label native periods; weekly dates retain the reviewed source week-ending day. Vintage/change date and retrieval UTC are separate.'}
    return dict(schema_version=2, series_id=sid, evidence_kind=payload['evidence_kind'], query=query,
                available_vintages=available, selected_vintages=chosen, metadata=metadata,
                observations=observations, methods=methods)
