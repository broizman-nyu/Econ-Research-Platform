"""Synthetic fixtures test behavior; none of these tests verifies live FRED/ALFRED access."""
import base64
import copy
import json
import io
import os
import socket
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from econ_research.fred import FredClient, ResearchError, canonical, choose_vintages, decode_response, digest, load_key
from econ_research.normalize import normalize
from econ_research.outputs import chart_svg, export_outputs
from econ_research.pipeline import fixture_payload
from econ_research.pipeline import main as pipeline_main
from econ_research.storage import replay, save_snapshot


class GDPC1Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.payload = fixture_payload(ROOT/'tests/fixtures/gdpc1_synthetic.json', self.root/'data')
        self.vintage = '2023-11-29'

    def change_response(self, entry, edit):
        obj = decode_response(entry)
        edit(obj)
        raw = canonical(obj)
        entry.update(body_base64=base64.b64encode(raw).decode(), sha256=digest(raw))

    def obs(self):
        return self.payload['vintages'][self.vintage]['observations'][0]

    def test_independent_growth_and_original_values(self):
        data = normalize(self.payload)
        earlier = [r for r in data['observations'] if r['vintage_date']=='2023-10-26']
        # Independently expanded (1.01)^4 = 1.04060401.
        self.assertAlmostEqual(earlier[1]['qoq_annualized_percent'], 4.060401, places=9)
        self.assertEqual(earlier[1]['original_value'], '101.000')
        self.assertEqual(earlier[1]['value'], 101.0)
        self.assertIsNone(earlier[1]['publication_timestamp'])
        self.assertNotEqual(earlier[1]['observation_date'], earlier[1]['vintage_date'])

    def test_missing_preserved_without_growth_bridging(self):
        rows = normalize(self.payload)['observations']
        self.assertEqual(rows[2]['original_value'], '.')
        self.assertIsNone(rows[2]['value'])
        self.assertIsNone(rows[2]['qoq_annualized_percent'])
        self.assertIsNone(rows[3]['qoq_annualized_percent'])
        self.assertFalse(rows[3]['missing'])

    def test_metadata_frequency_units_and_adjustment_fail(self):
        for key, value in [('units','Millions of Dollars'),('frequency_short','M'),('seasonal_adjustment_short','NSA'),('id','GDP')]:
            with self.subTest(key=key):
                payload = copy.deepcopy(self.payload)
                self.change_response(payload['vintages'][self.vintage]['metadata'], lambda obj: obj['seriess'][0].update({key:value}))
                with self.assertRaises(ResearchError):
                    normalize(payload)

    def test_historical_reference_year_retained(self):
        self.change_response(self.payload['vintages'][self.vintage]['metadata'], lambda obj: obj['seriess'][0].update(units='Billions of Chained 2012 Dollars'))
        result = normalize(self.payload)
        self.assertEqual(result['observations'][-1]['units'], 'Billions of Chained 2012 Dollars')
        self.assertEqual(result['observations'][0]['units'], 'Billions of Chained 2017 Dollars')

    def test_duplicate_and_gap_fail(self):
        for new_date in ['2022-01-01','2022-07-01','2022-05-01']:
            with self.subTest(date=new_date):
                payload=copy.deepcopy(self.payload)
                self.change_response(payload['vintages'][self.vintage]['observations'][0],
                                     lambda obj: obj['observations'][1].update(date=new_date))
                with self.assertRaises(ResearchError):
                    normalize(payload)

    def test_numeric_failures(self):
        for value in ['NaN','Infinity','-1','0','not reported','']:
            with self.subTest(value=value):
                payload=copy.deepcopy(self.payload)
                self.change_response(payload['vintages'][self.vintage]['observations'][0],
                                     lambda obj: obj['observations'][0].update(value=value))
                with self.assertRaises(ResearchError):
                    normalize(payload)

    def test_empty_observations_fail(self):
        self.change_response(self.obs(), lambda obj: obj.update(observations=[],count=0))
        with self.assertRaisesRegex(ResearchError,'no usable'):
            normalize(self.payload)

    def test_wrong_vintage_request_fails(self):
        self.obs()['request']['parameters']['realtime_start']='2024-01-01'
        with self.assertRaisesRegex(ResearchError,'pin'):
            normalize(self.payload)

    def test_wrong_observation_vintage_fails(self):
        self.change_response(self.obs(), lambda obj: obj['observations'][0].update(realtime_start='2024-01-01'))
        with self.assertRaisesRegex(ResearchError,'interval'):
            normalize(self.payload)

    def test_transformed_response_fails(self):
        self.change_response(self.obs(), lambda obj: obj.update(units='pc1'))
        with self.assertRaisesRegex(ResearchError,'units'):
            normalize(self.payload)

    def test_vintage_selection_exact_and_no_future_fallback(self):
        dates=['2023-10-26','2023-11-29']
        self.assertEqual(choose_vintages(dates,'previous,latest','2023-11-30'),dates)
        self.assertEqual(choose_vintages(dates,'2023-10-26','2023-11-30'),dates[:1])
        for select,as_of in [('2023-10-27','2023-11-30'),('latest,latest','2023-11-30'),('latest','2023-11-01')]:
            with self.assertRaises(ResearchError):
                choose_vintages(dates,select,as_of)

    def test_truncated_page_fails(self):
        self.change_response(self.obs(),lambda obj: obj.update(count=6))
        with self.assertRaisesRegex(ResearchError,'Truncated'):
            normalize(self.payload)

    def test_omitted_boundary_quarter_fails(self):
        self.change_response(self.obs(),lambda obj: obj.update(observations=obj['observations'][1:],count=4))
        with self.assertRaisesRegex(ResearchError,'leading or trailing'):
            normalize(self.payload)

    def test_provider_errors_and_malformed_json_fail(self):
        for body in (b'{broken',b'[]',b'{"error_code":400,"error_message":"bad"}'):
            with self.subTest(body=body):
                client=FredClient('z'*32,self.root/'malformed',transport=lambda e,p:body)
                with self.assertRaises(ResearchError):
                    client.request('series',{})

    def test_env_file_and_environment_precedence(self):
        env=self.root/'.env'
        env.write_text('FRED_API_KEY='+'a'*32+'\n',encoding='utf-8')
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(load_key(env),'a'*32)
        with patch.dict(os.environ,{'FRED_API_KEY':'b'*32}):
            self.assertEqual(load_key(env),'b'*32)

    def test_checkout_cli_fixture_and_offline_replay(self):
        output=self.root/'cli'
        with patch('sys.stdout',new_callable=io.StringIO):
            code=pipeline_main(['fixture','--data-dir',str(self.root/'cli-data'),'--output',str(output),'--csv-only'])
        self.assertEqual(code,0)
        with patch('socket.socket',side_effect=AssertionError('Network forbidden')), patch('econ_research.pipeline.FredClient',side_effect=AssertionError('Client forbidden')), patch('sys.stdout',new_callable=io.StringIO):
            code=pipeline_main(['replay',str(output/'snapshot.json'),'--output',str(self.root/'cli-replay'),'--csv-only'])
        self.assertEqual(code,0)
        self.assertEqual((output/'normalized.json').read_bytes(),(self.root/'cli-replay/normalized.json').read_bytes())

    def test_replay_exact_with_network_forbidden(self):
        saved, expected=save_snapshot(self.payload,self.root/'snapshots')
        with patch('socket.socket',side_effect=AssertionError('Network forbidden')), patch('urllib.request.build_opener',side_effect=AssertionError('HTTP forbidden')):
            _,_,actual=replay(saved)
            self.assertEqual(canonical(actual),canonical(expected))
            export_outputs(actual,{'evidence_kind':'synthetic fixture'},self.root/'replayed',xlsx=False)
        self.assertEqual((self.root/'replayed/normalized.json').read_bytes(),canonical(expected))

    def test_modified_snapshot_rejected(self):
        saved,_=save_snapshot(self.payload,self.root/'snapshots')
        bundle=json.loads(saved.read_bytes())
        bundle['payload']['query']['start']='2020-01-01'
        saved.write_bytes(canonical(bundle))
        with self.assertRaisesRegex(ResearchError,'Snapshot content hash'):
            replay(saved)

    def test_raw_hash_rejected_even_if_outer_hash_recomputed(self):
        self.obs()['body_base64']=base64.b64encode(b'{}').decode()
        with self.assertRaisesRegex(ResearchError,'Raw response content hash'):
            save_snapshot(self.payload,self.root/'snapshots')

    def test_replay_algorithm_change_refused(self):
        saved,_=save_snapshot(self.payload,self.root/'snapshots')
        with patch('econ_research.storage.normalize',return_value={'changed':True}):
            with self.assertRaisesRegex(ResearchError,'Replay differs'):
                replay(saved)

    def test_immutable_snapshot_and_source_bytes(self):
        first,_=save_snapshot(self.payload,self.root/'snapshots')
        before=first.read_bytes()
        second,_=save_snapshot(self.payload,self.root/'snapshots')
        self.assertEqual(first,second)
        self.assertEqual(first.read_bytes(),before)
        body=base64.b64decode(self.obs()['body_base64'])
        self.assertEqual((self.root/'data/raw'/f"{digest(body)}.json").read_bytes(),body)

    def test_missing_key_message_does_not_echo(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaisesRegex(ResearchError,'missing'):
                load_key()
            env=self.root/'.env'
            env.write_text('FRED_API_KEY=TOP_SECRET_INVALID\n',encoding='utf-8')
            try:
                load_key(env)
            except ResearchError as exc:
                self.assertNotIn('TOP_SECRET_INVALID',str(exc))

    def test_key_not_saved_and_echo_refused(self):
        key='z'*32
        obj=decode_response(self.payload['vintage_pages'][0])
        client=FredClient(key,self.root/'secret-test',transport=lambda endpoint,params:canonical(obj))
        entry=client.request('series/vintagedates',{'realtime_start':'1776-07-04','realtime_end':'2023-11-30'})
        self.assertNotIn(key,canonical(entry).decode())
        for p in (self.root/'secret-test').rglob('*.json'):
            self.assertNotIn(key.encode(),p.read_bytes())
        client.transport=lambda endpoint,params:canonical({'echo':key})
        with self.assertRaisesRegex(ResearchError,'not saved'):
            client.request('series',{})

    def test_cache_reuse_and_force_refresh(self):
        body=canonical(decode_response(self.payload['vintage_pages'][0]))
        transport=Mock(return_value=body)
        client=FredClient('z'*32,self.root/'cache-test',max_age=3600,transport=transport)
        params={'realtime_start':'1776-07-04','realtime_end':'2023-11-30'}
        first=client.request('series/vintagedates',params)
        second=client.request('series/vintagedates',params)
        self.assertEqual(transport.call_count,1)
        self.assertEqual(second['cache_status'],'fresh cache')
        self.assertEqual(first['retrieved_at'],second['retrieved_at'])
        client.force_refresh=True
        client.request('series/vintagedates',params)
        self.assertEqual(transport.call_count,2)

    def test_pagination_aggregates_and_rejects_inconsistent_counts(self):
        def transport(endpoint,params):
            offset=params['offset']
            return canonical({'count':2,'offset':offset,'vintage_dates':[['2023-10-26'],['2023-11-29']][offset]})
        client=FredClient('z'*32,self.root/'pages',transport=transport)
        pages=client.pages('series/vintagedates',{},'vintage_dates')
        self.assertEqual(len(pages),2)
        client.transport=lambda endpoint,params:canonical({'count':2,'offset':0,'vintage_dates':[]})
        with self.assertRaisesRegex(ResearchError,'pagination'):
            client.pages('series/vintagedates',{},'vintage_dates')

    def test_http_errors_retry_bounded_and_sanitized(self):
        key='z'*32
        error=lambda:urllib.error.HTTPError('https://example.invalid?api_key='+key,429,'secret '+key,{},None)
        opener=Mock()
        opener.open.side_effect=[error(),error(),error()]
        sleep=Mock()
        client=FredClient(key,self.root/'http',sleeper=sleep)
        with patch('urllib.request.build_opener',return_value=opener):
            with self.assertRaises(ResearchError) as caught:
                client.request('series',{})
        self.assertEqual(opener.open.call_count,3)
        self.assertEqual(sleep.call_count,2)
        self.assertNotIn(key,str(caught.exception))

    def test_preview_labels_and_no_missing_line_bridge(self):
        svg=chart_svg(normalize(self.payload))
        self.assertIn('SYNTHETIC FIXTURE',svg)
        self.assertIn('Vintage 2023-11-29',svg)
        self.assertIn('Billions of Chained 2017 Dollars',svg)
        self.assertEqual(svg.count('<polyline'),2)


if __name__=='__main__':
    unittest.main()
