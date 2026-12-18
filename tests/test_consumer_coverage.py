"""Focused mapping, identity and replay checks for expanded consumer coverage."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from test_fred_coverage import fixture
from test_fred_series import rewrite
from test_bls import payload as bls_payload
from econ_research import bls
from econ_research.catalog import indicators
from econ_research.consumer_coverage import PROFILES as FRED
from econ_research.bls_consumer import PROFILES as BLS
from econ_research.fred import ResearchError
from econ_research.native import normalize_native, validate_native_range
from econ_research.storage import save_snapshot, replay


class ConsumerCoverageTests(unittest.TestCase):
    def test_catalog_registry_and_provider_mappings_are_unique(self):
        catalog = indicators()
        records = json.loads((ROOT/'metadata/SERIES_REGISTRY.json').read_bytes())['records']
        self.assertEqual(len({r['id'] for r in catalog}), len(catalog))
        self.assertEqual(len({r['identifier'] for r in records}), len(records))
        self.assertEqual({r['identifier'] for r in records},
            {r['id'] for r in catalog if r['analysis_supported']})
        lookup = {r['id']:r for r in catalog}
        for provider, profiles in (('FRED',FRED),('BLS',BLS)):
            for sid, profile in profiles.items():
                with self.subTest(sid=sid):
                    self.assertTrue(lookup[sid]['analysis_supported'])
                    self.assertEqual(lookup[sid]['provider'], provider)
                    self.assertEqual(lookup[sid]['units'], profile['units'])
                    self.assertEqual(lookup[sid]['frequency'], profile.get('frequency','Monthly'))
                    self.assertEqual([c['id'] for c in lookup[sid]['calculations']], ['level'])
        self.assertEqual(FRED['TERMCBCCINTNS']['frequency_short'],'M')
        self.assertEqual(FRED['BOGZ1FL192090005Q']['frequency'],'Quarterly, End of Period')
        self.assertEqual(FRED['PCEDGC96']['annual_rate_convention'],'annual rate')
        self.assertIn('nonprofit',FRED['HMLBSHNO']['meaning'].lower())
        for sid in ('MVLOASM','SLOASM'):
            with self.subTest(sid=sid):
                self.assertEqual(FRED[sid]['dataset'],'G.19 Consumer Credit')
                self.assertEqual(FRED[sid]['frequency_short'],'M')
                self.assertEqual(FRED[sid]['seasonal_adjustment_short'],'NSA')
                self.assertEqual(FRED[sid]['units'],'Millions of U.S. Dollars')
                self.assertIn('intervening months are missing',FRED[sid]['meaning'])

    def test_fred_native_values_validation_and_offline_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for sid in FRED:
                with self.subTest(sid=sid):
                    payload = fixture(root/sid,sid)
                    normalized = normalize_native(payload)
                    self.assertEqual(normalized['series_id'],sid)
                    self.assertTrue(any(x['status']=='missing_source_value' for x in normalized['observations']))
                    path, saved = save_snapshot(payload,root/sid/'snapshots')
                    with patch('socket.socket',side_effect=AssertionError('network forbidden')):
                        self.assertEqual(replay(path)[2],saved)
                    first = next(iter(payload['vintages'].values()))['metadata']
                    rewrite(first,lambda body: body['seriess'][0].update(units='Wrong units'))
                    with self.assertRaises(ResearchError): normalize_native(payload)

    def test_sparse_borrowing_rate_and_stock_bounds(self):
        with self.assertRaisesRegex(ResearchError,'reviewed dates'):
            validate_native_range('MDSP','2004-01-01','2005-01-01')
        with tempfile.TemporaryDirectory() as tmp:
            p=fixture(Path(tmp),'TERMCBCCINTNS')
            for group in p['vintages'].values():
                rewrite(group['observations'][0],lambda body: (body['observations'].pop(1),body.update(count=4)))
            normalized=normalize_native(p)
            self.assertTrue(any(x['status']=='missing_source_period' for x in normalized['observations']))

    def test_bls_direct_published_measures_and_replay(self):
        for sid in BLS:
            with self.subTest(sid=sid), tempfile.TemporaryDirectory() as tmp:
                p=bls_payload(sid=sid)
                d=bls.normalize(p)
                self.assertEqual(d['series_id'],sid)
                self.assertEqual(d['metadata']['snapshot']['units'],BLS[sid]['units'])
                path,saved=save_snapshot(p,Path(tmp))
                with patch('socket.socket',side_effect=AssertionError('network forbidden')):
                    self.assertEqual(replay(path)[2],saved)
                self.assertIsNone(d['observations'][1]['value'])


if __name__=='__main__': unittest.main()
