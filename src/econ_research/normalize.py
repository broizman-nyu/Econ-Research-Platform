"""Validate GDPC1 without altering original source values or mixing vintage definitions."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .fred import ResearchError, SOURCE, choose_vintages, decode_response, iso_date

METHODS = {
    'level': 'Source GDPC1 level, unchanged; quarterly real GDP at a seasonally adjusted annual rate.',
    'qoq_annualized_percent': '100 * ((level[t] / level[t-1]) ** 4 - 1); consecutive calendar quarters within one vintage.',
    'annual_rate': 'Level annual-rate scaling is distinct from annualized growth; no further scaling of source levels.',
    'missingness': 'Source dot becomes null, never zero. Growth is null if either adjacent level is missing. No filling.',
    'dates': 'observation_date is quarter start; vintage_date is provider change date selected from its list; retrieval is UTC.',
    'publication': 'Exact official publication timestamp is unknown. Provider last_updated and query real-time bounds are not substituted.',
    'realtime': 'Returned real-time intervals may be clipped to the requested single day; they do not establish an original release date.',
    'vintages': 'All available change dates through as_of are listed; observations fetched only for explicitly selected dates.',
    'units': 'Historical reference-year units are retained per vintage. No subtraction/comparison of levels across differing bases.',
    'geography': 'United States, based on the official series definition; not inferred from an absent API geography field.',
    'alignment': 'No cross-vintage sample intersection, aggregation, interpolation or forward filling. Gaps in quarterly dates fail validation.',
    'outliers': 'Positive finite levels retained. Absolute annualized growth above 50 percent flagged, not deleted; heuristic is not a validity bound.',
}


def quarter_index(value: str) -> int:
    d = date.fromisoformat(iso_date(value))
    if d.day != 1 or d.month not in (1, 4, 7, 10):
        raise ResearchError('GDPC1 observation date must be a calendar quarter start')
    return d.year * 4 + (d.month - 1) // 3


def page_rows(entries: list[dict], field: str) -> list[tuple[dict | str, dict]]:
    result, total = [], None
    if not entries:
        raise ResearchError('Missing response pages')
    for entry in entries:
        obj = decode_response(entry)
        rows = obj.get(field)
        count = obj.get('count')
        if type(count) is not int or count < 0 or not isinstance(rows, list):
            raise ResearchError('Malformed page count or rows')
        if total is not None and count != total:
            raise ResearchError('Inconsistent page counts')
        if obj.get('offset') != len(result) or entry['request']['parameters'].get('offset') != len(result):
            raise ResearchError('Missing, overlapping or reordered page')
        total = count
        result.extend((row, entry) for row in rows)
    if len(result) != total:
        raise ResearchError('Truncated paginated response')
    return result


def metadata_for(entry: dict, vintage: str) -> dict:
    obj = decode_response(entry)
    series = obj.get('seriess')
    if not isinstance(series, list) or len(series) != 1:
        raise ResearchError('Expected one series metadata record')
    meta = series[0]
    if not isinstance(meta, dict):
        raise ResearchError('Malformed series metadata record')
    expected = {'id': 'GDPC1', 'title': 'Real Gross Domestic Product', 'frequency': 'Quarterly',
                'frequency_short': 'Q', 'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                'seasonal_adjustment_short': 'SAAR'}
    if any(meta.get(k) != v for k, v in expected.items()):
        raise ResearchError('GDPC1 identity, frequency or adjustment metadata mismatch')
    if not re.fullmatch(r'Billions of (?:Chained \d{4}|1987) Dollars', meta.get('units', '')):
        raise ResearchError('Unsupported GDPC1 units; review official metadata before continuing')
    for container in (obj, meta):
        if not iso_date(container.get('realtime_start')) <= vintage <= iso_date(container.get('realtime_end')):
            raise ResearchError('Metadata real-time interval excludes selected vintage')
    for key in ('observation_start', 'observation_end'):
        quarter_index(meta.get(key))
    if meta['observation_start'] > meta['observation_end']:
        raise ResearchError('Invalid metadata observation bounds')
    return {**meta, 'source_agency': 'U.S. Bureau of Economic Analysis',
            'retrieval_provider': 'FRED/ALFRED', 'dataset': 'National Income and Product Accounts',
            'geography': 'United States', 'source_url': SOURCE, 'scale': 'billions',
            'seasonal_adjustment_normalized': 'seasonally adjusted', 'annual_rate_convention': 'annual rate',
            'metadata_retrieved_at': entry['retrieved_at'], 'publication_timestamp': None,
            'metadata_response_sha256': entry['sha256']}


def normalize(payload: dict) -> dict:
    if payload.get('schema_version') == 8:
        from .nyfed import normalize as normalize_nyfed
        return normalize_nyfed(payload)
    if payload.get('schema_version') == 7:
        from .census import normalize as normalize_census
        return normalize_census(payload)
    if payload.get('schema_version') == 6:
        from .bea import normalize as normalize_bea
        return normalize_bea(payload)
    if payload.get('schema_version') == 5:
        from .bls import normalize as normalize_bls
        return normalize_bls(payload)
    if payload.get('schema_version') == 4:
        from .views import normalize_view
        return normalize_view(payload)
    """Rebuild from raw response envelopes; the same pure function is used for replay."""
    if payload.get('schema_version') == 3:
        from .transformations import normalize_transformed
        return normalize_transformed(payload)
    if payload.get('schema_version') == 2:
        from .native import normalize_native
        return normalize_native(payload)
    if payload.get('schema_version') != 1 or payload.get('series_id') != 'GDPC1':
        raise ResearchError('Unsupported snapshot schema or series')
    if payload.get('evidence_kind') not in ('live API', 'synthetic fixture'):
        raise ResearchError('Missing evidence classification')
    entries = payload['vintage_pages'] + [e for g in payload['vintages'].values() for e in [g['metadata'], *g['observations']]]
    if any(e['request']['parameters']['series_id'] != 'GDPC1' for e in entries):
        raise ResearchError('Saved request series mismatch')
    request = payload['query']
    start, end, as_of = [iso_date(request[key]) for key in ('start', 'end', 'as_of')]
    quarter_index(start)
    if start > end or as_of < '1776-07-04':
        raise ResearchError('Invalid requested range')
    vintage_pages = payload['vintage_pages']
    for entry in vintage_pages:
        params = entry['request']['parameters']
        if entry['request']['endpoint'] != 'series/vintagedates' or params.get('realtime_start') != '1776-07-04' or params.get('realtime_end') != as_of:
            raise ResearchError('Vintage-list request scope mismatch')
    available = [v for v, _ in page_rows(vintage_pages, 'vintage_dates')]
    chosen = choose_vintages(available, request['selection'], as_of)
    if set(payload['vintages']) != set(chosen):
        raise ResearchError('Saved vintage data do not match requested selection')
    metadata, observations = {}, []
    for vintage in chosen:
        group = payload['vintages'][vintage]
        entries = [group['metadata']] + group['observations']
        for i, entry in enumerate(entries):
            params = entry['request']['parameters']
            endpoint = 'series' if i == 0 else 'series/observations'
            if entry['request']['endpoint'] != endpoint or params.get('realtime_start') != vintage or params.get('realtime_end') != vintage:
                raise ResearchError('Request does not pin the selected vintage')
            if i and (params.get('units') != 'lin' or params.get('output_type') != 1 or
                      params.get('observation_start') != start or params.get('observation_end') != end or 'frequency' in params):
                raise ResearchError('Observations request must preserve native levels/frequency and requested dates')
        meta = metadata_for(group['metadata'], vintage)
        metadata[vintage] = meta
        previous_date, previous_value, count_valid = None, None, 0
        actual_periods = []
        for raw, entry in page_rows(group['observations'], 'observations'):
            if not isinstance(raw, dict):
                raise ResearchError('Malformed observation record')
            obj = decode_response(entry)
            if obj.get('units') != 'lin' or obj.get('output_type') != 1:
                raise ResearchError('Response changed level units or output type')
            if not iso_date(obj.get('realtime_start')) <= vintage <= iso_date(obj.get('realtime_end')):
                raise ResearchError('Response excludes selected vintage')
            period = iso_date(raw.get('date'))
            index = quarter_index(period)
            actual_periods.append(index)
            if not start <= period <= end or not meta['observation_start'] <= period <= meta['observation_end']:
                raise ResearchError('Observation outside requested or metadata date range')
            if previous_date is not None and index != quarter_index(previous_date) + 1:
                raise ResearchError('Duplicate, unsorted or missing quarter dates')
            rs, re_ = iso_date(raw.get('realtime_start')), iso_date(raw.get('realtime_end'))
            if not rs <= vintage <= re_:
                raise ResearchError('Observation real-time interval excludes selected vintage')
            original = raw.get('value')
            if not isinstance(original, str):
                raise ResearchError('Original observation value must be a string')
            if original == '.':
                value = None
            else:
                try:
                    value = Decimal(original)
                except InvalidOperation:
                    raise ResearchError('Invalid numeric observation value') from None
                if not value.is_finite() or value <= 0 or value > Decimal('1e15'):
                    raise ResearchError('Invalid positive finite GDPC1 level')
                count_valid += 1
            growth = None if value is None or previous_value is None else float(100 * ((value / previous_value) ** 4 - 1))
            observations.append({'series_id': 'GDPC1', 'vintage_date': vintage,
                                 'observation_date': period, 'quarter': f'{period[:4]} Q{(int(period[5:7])-1)//3+1}',
                                 'value': float(value) if value is not None else None, 'original_value': original,
                                 'qoq_annualized_percent': growth, 'units': meta['units'],
                                 'frequency': 'Quarterly', 'seasonal_adjustment': 'seasonally adjusted',
                                 'annual_rate_convention': 'annual rate', 'geography': 'United States',
                                 'source_realtime_start': rs, 'source_realtime_end': re_,
                                 'publication_timestamp': None, 'retrieved_at': entry['retrieved_at'],
                                 'response_sha256': entry['sha256'], 'source_url': SOURCE,
                                 'missing': value is None, 'extreme_growth_flag': growth is not None and abs(growth) > 50})
            previous_date, previous_value = period, value
        if not count_valid:
            raise ResearchError('Selected vintage has no usable observations in the requested range')
        last_bound = min(end, meta['observation_end'])
        last_quarter = date.fromisoformat(last_bound).year * 4 + (date.fromisoformat(last_bound).month - 1) // 3
        expected_periods = list(range(quarter_index(max(start, meta['observation_start'])), last_quarter + 1))
        if actual_periods != expected_periods:
            raise ResearchError('Response omits leading or trailing quarters within its metadata coverage')
    return {'series_id': 'GDPC1', 'evidence_kind': payload['evidence_kind'], 'query': request,
            'available_vintages': available, 'selected_vintages': chosen, 'metadata': metadata,
            'observations': observations, 'methods': METHODS}
