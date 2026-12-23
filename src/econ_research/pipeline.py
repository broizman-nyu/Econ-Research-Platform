"""One configurable FRED series per run; native values, saved vintages and offline replay."""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import date
from .resources_path import RESOURCE_ROOT
from pathlib import Path

import openpyxl

from .fred import FredClient, ResearchError, canonical, choose_vintages, digest, iso_date, load_key, utc_now
from .normalize import page_rows, quarter_index
from .native import PROFILES, profile_for, period_index, metadata_for
from .outputs import export_outputs
from .storage import replay, save_snapshot
from .transformations import history_start, select_transformations, make_analysis_payload

ROOT = RESOURCE_ROOT


def code_identity() -> dict:
    package = Path(__file__).resolve().parent
    hashes = {p.name: digest(p.read_bytes()) for p in sorted(package.iterdir()) if p.suffix in ('.py', '.mjs')}
    return {'source_sha256': digest(canonical(hashes)), 'source_files': hashes,
            'revision_note': 'Source hashes identify this working tree even without a Git commit.'}


def retrieve(client: FredClient, query: dict, evidence_kind: str, *, native: bool = False, vintage_pages=None) -> dict:
    for field in ('start', 'end', 'as_of'):
        iso_date(query[field])
    if native:
        from .native import validate_native_range
        validate_native_range(client.series_id,query['start'],query['end'])
    else:
        quarter_index(query['start'])
        if client.series_id != 'GDPC1':
            raise ResearchError('Legacy schema is GDPC1 only')
    if query['start'] > query['end'] or query['as_of'] > date.today().isoformat():
        raise ResearchError('Invalid range or future as-of date')
    pages = vintage_pages or client.pages('series/vintagedates', {'realtime_start': '1776-07-04', 'realtime_end': query['as_of']}, 'vintage_dates')
    available = [v for v, _ in page_rows(pages, 'vintage_dates')]
    chosen = choose_vintages(available, query['selection'], query['as_of'])
    groups = {}
    for vintage in chosen:
        params = {'realtime_start': vintage, 'realtime_end': vintage}
        metadata = client.request('series', params)
        if native:
            metadata_for(metadata, vintage, client.series_id)
        observations = client.pages('series/observations', {**params, 'observation_start': query['start'],
            'observation_end': query['end'], 'units': 'lin', 'output_type': 1}, 'observations')
        groups[vintage] = {'metadata': metadata, 'observations': observations}
    return {'schema_version': 2 if native else 1, 'series_id': client.series_id, 'evidence_kind': evidence_kind,
            'query': query, 'vintage_pages': pages, 'vintages': groups, 'created_at': utc_now(),
            'code_identity': code_identity()}


def fixture_payload(fixture_path: Path, data_dir: Path) -> dict:
    fixture = json.loads(fixture_path.read_bytes())
    def transport(endpoint, params):
        key = endpoint + (':' + params['realtime_start'] if endpoint != 'series/vintagedates' else '')
        if params.get('offset', 0) != 0:
            raise ResearchError('Fixture has only one page per endpoint')
        return canonical(fixture['responses'][key])
    client = FredClient('0' * 32, data_dir, transport=transport, force_refresh=True)
    return retrieve(client, fixture['query'], 'synthetic fixture')


def retrieve_transformed(client: FredClient, query: dict, selection: str, preview: str | None = None) -> dict:
    """Reusable live analysis API: plan calendar history, retrieve native values, freeze choices."""
    selected=select_transformations(client.series_id,selection)
    expanded={**query,'start':history_start(client.series_id,query['start'],selected)}
    payload=retrieve(client,expanded,'live API',native=True)
    return make_analysis_payload(payload,query['start'],query['end'],selected,preview)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    fetch = sub.add_parser('fetch', help='Live native-value retrieval; requires your FRED_API_KEY')
    fetch.add_argument('--series-id', choices=sorted(PROFILES), default='GDPC1', help='Reviewed FRED series ID')
    fetch.add_argument('--start', default='2019-01-01', help='Native month/quarter start, inclusive')
    fetch.add_argument('--end', default=date.today().isoformat(), help='Observation-date bound, inclusive')
    fetch.add_argument('--as-of', default=date.today().isoformat(), help='Upper bound for available provider vintage dates')
    fetch.add_argument('--vintages', default='previous,latest', help='Comma-separated exact dates, latest or previous')
    fetch.add_argument('--env-file', type=Path)
    fetch.add_argument('--cache-max-age-seconds', type=int, default=0)
    fetch.add_argument('--force-refresh', action='store_true')
    fetch.add_argument('--transformations', help='Explicit comma-separated IDs or all; omitted means native values only')
    fetch.add_argument('--preview', help='Selected transformation ID or level')
    fixture = sub.add_parser('fixture', help='SYNTHETIC test data, never economic evidence')
    fixture.add_argument('--fixture-file', type=Path, default=ROOT/'tests/fixtures/gdpc1_synthetic.json')
    offline = sub.add_parser('replay', help='Strictly offline replay from a portable snapshot')
    offline.add_argument('snapshot', type=Path)
    derived=sub.add_parser('derive',help='Create an explicit derived snapshot from saved raw data, without fetching history')
    derived.add_argument('snapshot',type=Path)
    derived.add_argument('--transformations',required=True)
    derived.add_argument('--start')
    derived.add_argument('--end')
    derived.add_argument('--preview')
    for command in (fetch, fixture, offline, derived):
        command.add_argument('--data-dir', type=Path, default=ROOT/'data')
        command.add_argument('--output', type=Path, required=True, help='New output directory; never overwritten')
        command.add_argument('--csv-only', action='store_true', help='Omit optional XLSX; retain CSV, JSON and SVG/HTML')
        command.add_argument('--render-workbook', action='store_true', help='Save workbook QA previews')
        command.add_argument('--question', help='Research question recorded with this execution')
    args = parser.parse_args(argv)
    started = utc_now()
    timer = time.perf_counter()
    try:
        if args.output.exists():
            raise ResearchError('Output directory exists; choose a new --output to preserve prior work')
        if args.command == 'fetch':
            key = load_key(args.env_file)
            client = FredClient(key, args.data_dir, max_age=args.cache_max_age_seconds, force_refresh=args.force_refresh,
                                series_id=args.series_id)
            query = {'start': args.start, 'end': args.end, 'as_of': args.as_of, 'selection': args.vintages}
            if args.preview and not args.transformations:
                raise ResearchError('--preview requires explicit --transformations')
            payload = retrieve_transformed(client,query,args.transformations,args.preview) if args.transformations else retrieve(client, query, 'live API', native=True)
            snapshot, normalized = save_snapshot(payload, args.data_dir/'snapshots')
            snapshot_id, payload, checked = replay(snapshot)
            if normalized != checked:
                raise ResearchError('Immediate saved-snapshot replay mismatch')
        elif args.command == 'fixture':
            payload = fixture_payload(args.fixture_file, args.data_dir/'fixture')
            snapshot, normalized = save_snapshot(payload, args.data_dir/'snapshots')
            snapshot_id, payload, checked = replay(snapshot)
            if normalized != checked:
                raise ResearchError('Immediate fixture replay mismatch')
        elif args.command == 'derive':
            parent_id,source_payload,source_data=replay(args.snapshot)
            selected=select_transformations(source_payload['series_id'],args.transformations)
            payload=make_analysis_payload(source_payload,args.start or source_data['query']['start'],
                args.end or source_data['query']['end'],selected,args.preview,parent_snapshot_id=parent_id)
            payload['source_code_identity']=payload['code_identity']
            payload['code_identity']=code_identity()
            snapshot,normalized=save_snapshot(payload,args.data_dir/'snapshots')
            snapshot_id,payload,checked=replay(snapshot)
            if checked!=normalized:
                raise ResearchError('Immediate derived snapshot replay mismatch')
        else:
            snapshot = args.snapshot
            snapshot_id, payload, normalized = replay(snapshot)
        runtime = {'python': platform.python_version(), 'openpyxl': openpyxl.__version__}
        responses = [payload['response']] if payload.get('schema_version') in (5, 6, 7, 8) else payload['vintage_pages'] + [e for g in payload['vintages'].values() for e in [g['metadata'], *g['observations']]]
        run = {'schema_version': payload['schema_version'], 'series_id': payload['series_id'], 'command': args.command,
               'evidence_kind': payload['evidence_kind'], 'question': args.question or
               ('Inspect explicitly selected economic transformations within each vintage.' if normalized.get('schema_version')==3 else
                'Inspect native source values using selected vintages; no transformations or frequency alignment.'),
               'snapshot_id': snapshot_id, 'snapshot_file': str(snapshot.resolve()),
               'normalized_sha256': payload['normalized_sha256'], 'started_at': started,
               'input_processing_seconds': round(time.perf_counter()-timer, 6),
               'runtime_versions': runtime, 'source_sha256': code_identity()['source_sha256'],
               'query': normalized['query'], 'selected_vintages': normalized['selected_vintages'],
               'observations': len(normalized['observations']), 'replay_network_access': False,
               'response_freshness': [{'sha256': e['sha256'], 'retrieved_at': e['retrieved_at'],
                                       'cache_status': e.get('cache_status', 'saved snapshot'),
                                       'used_by_replay': args.command == 'replay'} for e in responses]}
        if normalized.get('schema_version')==3:
            run.update(analysis=normalized['analysis'],source_query=normalized['source_query'],
                       source_observations=len(normalized['source_observations']),
                       derived_observations=len(normalized['derived_observations']),derived_sha256=normalized['derived_sha256'])
        result = export_outputs(normalized, run, args.output, xlsx=not args.csv_only, render=args.render_workbook)
        print(json.dumps({'status': 'success', 'evidence_kind': result['evidence_kind'], 'snapshot': str(snapshot.resolve()),
                          'snapshot_id': snapshot_id, 'output': str(args.output.resolve()),
                          'selected_vintages': normalized['selected_vintages'], 'observations': len(normalized['observations']),
                          'normalized_sha256': payload['normalized_sha256'], 'command': args.command}, indent=2))
        return 0
    except (ResearchError, OSError) as exc:
        message = str(exc) if isinstance(exc, ResearchError) else 'Local file or export runtime operation failed'
        print(json.dumps({'status': 'failed', 'message': message}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
