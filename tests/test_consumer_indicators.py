"""Focused offline checks for six reviewed consumer series."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from test_fred_coverage import fixture
from test_fred_series import rewrite
from econ_research.catalog import indicators
from econ_research.fred import ResearchError
from econ_research.native import PROFILES, normalize_native, validate_native_range
from econ_research.storage import save_snapshot, replay

IDS = ('PCEC96', 'DGDSRX1', 'PCESC96', 'TOTALSL', 'REVOLSL', 'TDSP')

class ConsumerIndicatorTests(unittest.TestCase):
    def test_catalog_and_registry_have_six_supported_ids(self):
        catalog_entries = indicators()
        catalog = {entry['id']: entry for entry in catalog_entries}
        records = json.loads((ROOT/'metadata/SERIES_REGISTRY.json').read_bytes())['records']
        registry_ids = [record['identifier'] for record in records]
        self.assertEqual(len(registry_ids), len(set(registry_ids)))
        self.assertEqual(set(registry_ids), {
            entry['id'] for entry in catalog_entries if entry['analysis_supported']
        })
        for sid in IDS:
            with self.subTest(sid=sid):
                self.assertTrue(catalog[sid]['analysis_supported'])
                self.assertEqual(catalog[sid]['units'], PROFILES[sid]['units'])
                expected = ['level', 'yoy_pct'] if sid == 'PCEC96' else ['level']
                self.assertEqual([c['id'] for c in catalog[sid]['calculations']], expected)
        self.assertEqual(PROFILES['TDSP']['display_label'], 'Source-published ratio')
        self.assertEqual(PROFILES['PCEC96']['annual_rate_convention'], 'annual rate')
        self.assertEqual(PROFILES['TOTALSL']['annual_rate_convention'], 'not annualized')
        with self.assertRaisesRegex(ResearchError, 'reviewed dates'):
            validate_native_range('TDSP', '2004-01-01', '2005-01-01')

    def test_each_native_calendar_value_and_network_denied_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for sid in IDS:
                with self.subTest(sid=sid):
                    payload = fixture(root/sid, sid)
                    data = normalize_native(payload)
                    self.assertEqual(data['series_id'], sid)
                    self.assertEqual(data['metadata'][data['selected_vintages'][0]]['units'], PROFILES[sid]['units'])
                    self.assertTrue(any(row['original_value'] == '.' and row['value'] is None for row in data['observations']))
                    path, saved = save_snapshot(payload, root/sid/'snapshots')
                    with patch('socket.socket', side_effect=AssertionError('network forbidden')):
                        self.assertEqual(replay(path)[2], saved)

    def test_wrong_units_and_adjustment_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for sid in ('PCEC96', 'TDSP'):
                with self.subTest(sid=sid):
                    payload = fixture(Path(tmp)/sid, sid)
                    first = next(iter(payload['vintages'].values()))['metadata']
                    rewrite(first, lambda body: body['seriess'][0].update(units='Index 2017=100'))
                    with self.assertRaises(ResearchError):
                        normalize_native(payload)

if __name__ == '__main__':
    unittest.main()
