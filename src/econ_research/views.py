"""Reproducible selections over native snapshots; no provider access or economic formulas."""
from copy import deepcopy

from .fred import ResearchError, canonical, digest, iso_date
from .native import normalize_native, period_index, profile_for
from .transformations import definitions, make_analysis_payload, normalize_transformed


def selection_payload(source: dict, parent_id: str, start: str, end: str,
                      vintage: str, calculation: str) -> dict:
    payload = deepcopy(source)
    payload.pop('normalized_sha256', None)
    payload.pop('analysis', None)
    if isinstance(payload.get('vintages'), dict) and vintage in payload['vintages']:
        payload['vintages'] = {vintage: payload['vintages'][vintage]}
    payload.update(schema_version=4, view=dict(version=1, parent_snapshot_id=parent_id,
                   start=start, end=end, vintage=vintage, calculation=calculation))
    return payload


def normalize_view(payload: dict) -> dict:
    view = payload['view']
    if view['version'] != 1:
        raise ResearchError('Unsupported saved selection version')
    start, end = iso_date(view['start']), iso_date(view['end'])
    period_index(start, profile_for(payload['series_id'])['frequency_short'])
    if start > end:
        raise ResearchError('Start date must be on or before end date.')
    if not payload['query']['start'] <= start <= end <= payload['query']['end']:
        raise ResearchError('Dates exceed this saved snapshot. Choose dates inside its saved range or explicitly fetch fresh data.')
    vintage = iso_date(view['vintage'])
    if vintage not in payload['vintages']:
        raise ResearchError('This vintage has no observations in the saved snapshot. Select a saved vintage or fetch fresh data.')
    calculation = view['calculation']
    if calculation != 'level' and calculation not in definitions(payload['series_id']):
        raise ResearchError('Calculation is not supported for this series.')
    source = deepcopy(payload)
    source['schema_version'] = 2
    source['query']['selection'] = vintage
    source['vintages'] = {vintage: source['vintages'][vintage]}
    if calculation != 'level':
        analysis = make_analysis_payload(source, start, end, [calculation], calculation,
                                         parent_snapshot_id=view['parent_snapshot_id'])
        return normalize_transformed(analysis)
    data = normalize_native(source)
    data['observations'] = [r for r in data['observations'] if start <= r['observation_date'] <= end]
    if not data['observations'] or not any(r['value'] is not None for r in data['observations']):
        raise ResearchError('No usable source observations in this date range. Choose a wider range.')
    data['query'] = {**data['query'], 'start': start, 'end': end}
    return data


def selected_rows(data: dict) -> list[dict]:
    """Chart/table/download rows share the same validated table, including nulls and reasons."""
    return data['derived_observations'] if data.get('schema_version') == 3 else data['observations']
