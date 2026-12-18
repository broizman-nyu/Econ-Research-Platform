"""Synthetic configurable-series checks; live acceptance evidence is separate."""
import base64
import copy
import json
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from econ_research.fred import FredClient, ResearchError, canonical, decode_response, digest
from econ_research.native import PROFILES, period_index
from econ_research.normalize import normalize
from econ_research.pipeline import fixture_payload, retrieve, main
from econ_research.storage import save_snapshot, replay
from econ_research.outputs import chart_svg


def rewrite(entry, edit):
    obj = decode_response(entry)
    edit(obj)
    raw = canonical(obj)
    entry.update(body_base64=base64.b64encode(raw).decode(), sha256=digest(raw))


def synthetic(root, sid='UNRATE'):
    payload = fixture_payload(ROOT/'tests/fixtures/gdpc1_synthetic.json', root/'legacy')
    payload.update(schema_version=2, series_id=sid)
    if sid == 'GDPC1':
        return payload
    dates = ['2022-01-01','2022-02-01','2022-03-01','2022-04-01','2022-05-01']
    payload['query'].update(start=dates[0], end=dates[-1])
    entries=payload['vintage_pages']+[e for g in payload['vintages'].values() for e in [g['metadata'],*g['observations']]]
    for e in entries:
        e['request']['parameters']['series_id']=sid
    for g in payload['vintages'].values():
        def metadata(obj):
            m=obj['seriess'][0]
            m.update({k:PROFILES[sid][k] for k in ('title','frequency','frequency_short','seasonal_adjustment','seasonal_adjustment_short')})
            m.update(id=sid,units='Percent' if sid=='UNRATE' else 'Index 1982-1984=100',
                     observation_start=dates[0],observation_end=dates[-1])
        rewrite(g['metadata'],metadata)
        e=g['observations'][0]
        e['request']['parameters'].update(observation_start=dates[0],observation_end=dates[-1])
        def observations(obj):
            obj.update(observation_start=dates[0],observation_end=dates[-1])
            for row,day,value in zip(obj['observations'],dates,['0.0','4.20','.','14.8','4.1'] if sid=='UNRATE' else ['100.001','101.002','.','99.000','103.456']):
                row.update(date=day,value=value)
        rewrite(e,observations)
    return payload


class NativeSeriesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.payload=synthetic(self.root)
        self.vintage=self.payload['vintages'][sorted(self.payload['vintages'])[-1]]

    def test_three_native_series_no_transformation(self):
        for sid in ('GDPC1','UNRATE','CPIAUCSL'):
            data=normalize(synthetic(self.root/sid,sid))
            self.assertEqual(data['series_id'],sid)
            for row in data['observations']:
                self.assertNotIn('qoq_annualized_percent',row)
                self.assertNotIn('extreme_growth_flag',row)
                self.assertEqual(row['frequency'],PROFILES[sid]['frequency'])
                self.assertEqual(row['seasonal_adjustment'],PROFILES[sid]['seasonal_adjustment'])
                self.assertEqual(row['value'],None if row['original_value']=='.' else float(row['original_value']))

    def test_monthly_zero_missing_and_extreme_preserved(self):
        rows=normalize(self.payload)['observations']
        self.assertEqual([r['period'] for r in rows[:5]],['2022-01','2022-02','2022-03','2022-04','2022-05'])
        self.assertEqual(rows[0]['value'],0)
        self.assertEqual(rows[1]['original_value'],'4.20')
        self.assertIsNone(rows[2]['value'])
        self.assertEqual(rows[3]['value'],14.8)
        self.assertEqual(rows[0]['annual_rate_convention'],'not annualized')

    def test_calendar_boundaries_and_frequency(self):
        self.assertEqual(period_index('2024-01-01','M')-period_index('2023-12-01','M'),1)
        self.assertEqual(period_index('2024-01-01','Q')-period_index('2023-10-01','Q'),1)
        for day,freq in [('2024-02-02','M'),('2024-02-01','Q'),('2024-01-01','D')]:
            with self.assertRaises(ResearchError): period_index(day,freq)

    def test_monthly_duplicate_gap_and_boundary_omissions(self):
        for variant in ('duplicate','gap','leading','trailing'):
            p=copy.deepcopy(self.payload)
            e=p['vintages'][sorted(p['vintages'])[-1]]['observations'][0]
            def edit(obj):
                rows=obj['observations']
                if variant=='duplicate': rows[1]['date']=rows[0]['date']
                else: rows.pop({'gap':2,'leading':0,'trailing':-1}[variant]); obj['count']-=1
            rewrite(e,edit)
            with self.subTest(variant=variant),self.assertRaises(ResearchError): normalize(p)

    def test_cross_series_request_substitution_rejected(self):
        self.vintage['observations'][0]['request']['parameters']['series_id']='CPIAUCSL'
        with self.assertRaisesRegex(ResearchError,'series mismatch'): normalize(self.payload)

    def test_metadata_identity_units_frequency_adjustment(self):
        for field,value in [('id','CPIAUCSL'),('title','GDP'),('units','Index'),('frequency','Quarterly'),('frequency_short','Q'),('seasonal_adjustment_short','SAAR')]:
            p=copy.deepcopy(self.payload)
            rewrite(p['vintages'][sorted(p['vintages'])[-1]]['metadata'],lambda o:o['seriess'][0].update({field:value}))
            with self.subTest(field=field),self.assertRaises(ResearchError): normalize(p)

    def test_native_requests_reject_transforms_aggregation(self):
        for field,value in [('units','pch'),('frequency','q'),('aggregation_method','avg')]:
            p=copy.deepcopy(self.payload)
            p['vintages'][sorted(p['vintages'])[-1]]['observations'][0]['request']['parameters'][field]=value
            with self.subTest(field=field),self.assertRaises(ResearchError): normalize(p)

    def test_invalid_native_values(self):
        for value in ('NaN','Infinity','-0.1','100.1','bad'):
            p=copy.deepcopy(self.payload)
            rewrite(p['vintages'][sorted(p['vintages'])[-1]]['observations'][0],lambda o:o['observations'][0].update(value=value))
            with self.subTest(value=value),self.assertRaises(ResearchError): normalize(p)

    def test_vintage_scope_and_unavailable_selection(self):
        self.payload['query']['selection']='1900-01-01'
        with self.assertRaisesRegex(ResearchError,'not available'): normalize(self.payload)

    def test_snapshot_replay_without_client_cache_or_network(self):
        saved,data=save_snapshot(self.payload,self.root/'snapshots')
        with patch('socket.socket',side_effect=AssertionError('network forbidden')),patch.object(FredClient,'request',side_effect=AssertionError('client forbidden')):
            self.assertEqual(replay(saved)[2],data)
            self.assertEqual(main(['replay',str(saved),'--output',str(self.root/'out'),'--csv-only']),0)
        self.assertEqual(json.loads((self.root/'out/run.json').read_bytes())['series_id'],'UNRATE')

    def test_series_cache_isolation_and_request_binding(self):
        calls=[]
        def transport(endpoint,params):
            calls.append(params['series_id'])
            return canonical({'marker':params['series_id']})
        for sid in ('GDPC1','UNRATE','GDPC1'):
            c=FredClient('0'*32,self.root/'cache-test',series_id=sid,transport=transport,max_age=3600)
            self.assertEqual(decode_response(c.request('series',{}))['marker'],sid)
        self.assertEqual(calls,['GDPC1','UNRATE'])
        with self.assertRaises(ResearchError): c.request('series',{'series_id':'UNRATE'})

    def test_retrieval_validates_metadata_before_observations(self):
        calls=[]
        def transport(endpoint,params):
            calls.append(endpoint)
            if endpoint=='series/vintagedates': return canonical({'count':1,'offset':0,'vintage_dates':['2023-11-29']})
            if endpoint=='series': return canonical({'seriess':[{'id':'WRONG'}]})
            self.fail('Observations must not be fetched after metadata mismatch')
        c=FredClient('0'*32,self.root/'retrieve',series_id='UNRATE',transport=transport)
        q=dict(start='2022-02-01',end='2022-03-01',as_of='2023-12-01',selection='latest')
        with self.assertRaises(ResearchError): retrieve(c,q,'synthetic fixture',native=True)
        self.assertEqual(calls,['series/vintagedates','series'])

    def test_chart_metadata_and_missing_breaks(self):
        for sid in ('UNRATE','CPIAUCSL'):
            svg=chart_svg(normalize(synthetic(self.root/sid,sid)))
            self.assertIn(PROFILES[sid]['title'],svg)
            self.assertIn('Monthly',svg)
            self.assertNotIn('SAAR',svg)
            self.assertNotIn('GDPC1',svg)
            self.assertEqual(svg.count('<polyline'),2)

    def test_unreviewed_identifier_fails_closed(self):
        self.payload['series_id']='OTHER'
        with self.assertRaisesRegex(ResearchError,'reviewed metadata'): normalize(self.payload)

    def test_constant_zero_rate_chart_is_valid(self):
        for group in self.payload['vintages'].values():
            rewrite(group['observations'][0],lambda o:[r.update(value='0.0') for r in o['observations']])
        svg=chart_svg(normalize(self.payload))
        self.assertEqual(svg.count('<circle'),5)
        self.assertNotIn('nan',svg.lower())

    def test_legacy_snapshot_and_growth_remain_replayable(self):
        # Live M1 snapshot's preexisting fixed hash is independently checked in acceptance.
        legacy=fixture_payload(ROOT/'tests/fixtures/gdpc1_synthetic.json',self.root/'old')
        self.assertIn('qoq_annualized_percent',normalize(legacy)['observations'][0])
        path,data=save_snapshot(legacy,self.root/'legacy-snapshots')
        self.assertEqual(replay(path)[2],data)

    def test_workbook_line_break_and_timestamp_conventions(self):
        from econ_research.excel_export import workbook_text
        self.assertEqual(workbook_text('First\r\n\r\nSecond'),'First\n\nSecond')
        self.assertEqual(workbook_text('2026-09-11T12:00:00+00:00'),'UTC: 2026-09-11T12:00:00+00:00')
        self.assertEqual(workbook_text('4.20'),'4.20')

    def test_native_workbook_replay_values_missingness_notes_and_dimensions(self):
        from econ_research.workbook_verify import verify_series_export
        rewrite(self.vintage['metadata'],lambda o:o['seriess'][0].update(notes='First\r\n\r\nSecond'))
        snapshot,_=save_snapshot(self.payload,self.root/'workbook-snapshots')
        with contextlib.redirect_stdout(io.StringIO()):
            for folder in ('original','repeated'):
                self.assertEqual(main(['replay',str(snapshot),'--output',str(self.root/folder)]),0)
        self.assertEqual(verify_series_export(self.root/'repeated',self.root/'original')['status'],'PASS')

if __name__=='__main__': unittest.main()
