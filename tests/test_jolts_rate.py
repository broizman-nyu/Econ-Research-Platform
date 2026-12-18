"""JOLTS openings rate keeps its reviewed FRED identity through saved replay."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from test_fred_coverage import fixture
from test_fred_series import rewrite
from econ_research.catalog import indicators
from econ_research.comparison import comparison_data
from econ_research.fred import ResearchError
from econ_research.native import PROFILES, normalize_native
from econ_research.outputs import export_outputs
from econ_research.storage import replay, save_snapshot


class JoltsRateTests(unittest.TestCase):
    def test_catalog_profile_and_offline_replay_export(self):
        profile = PROFILES['JTSJOR']
        listed = [item for item in indicators() if item['id'] == 'JTSJOR']
        self.assertEqual(len(listed), 1)
        self.assertTrue(listed[0]['analysis_supported'])
        self.assertEqual((profile['title'], profile['units'], profile['frequency'],
                          profile['seasonal_adjustment']),
                         ('Job Openings: Total Nonfarm', 'Rate', 'Monthly', 'Seasonally Adjusted'))
        self.assertEqual(listed[0]['units'], 'Rate')
        self.assertEqual(profile['minimum_reviewed_date'], '2000-12-01')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = fixture(root, 'JTSJOR')
            with patch('socket.socket', side_effect=AssertionError('network forbidden')):
                path, normalized = save_snapshot(payload, root / 'snapshots')
                self.assertEqual(replay(path)[2], normalized)
                export_outputs(normalized, {}, root / 'export', xlsx=False)
            meta = normalized['metadata'][normalized['selected_vintages'][0]]
            self.assertEqual((meta['source_agency'], meta['dataset'], meta['units']),
                             ('U.S. Bureau of Labor Statistics',
                              'Job Openings and Labor Turnover Survey', 'Rate'))
            with (root / 'export/observations.csv').open(encoding='utf-8-sig') as file:
                exported = list(csv.DictReader(file))
            self.assertEqual(exported[0]['series_id'], 'JTSJOR')
            self.assertEqual(exported[0]['original_value'], normalized['observations'][0]['original_value'])
            exported_meta = json.loads((root / 'export/metadata.json').read_bytes())
            self.assertEqual(exported_meta[normalized['selected_vintages'][0]]['id'], 'JTSJOR')

    def test_metadata_rejects_count_units_and_rate_count_comparison(self):
        with tempfile.TemporaryDirectory() as temp:
            payload = fixture(Path(temp), 'JTSJOR')
            group = next(iter(payload['vintages'].values()))
            rewrite(group['metadata'], lambda data: data['seriess'][0].update(units='Level in Thousands'))
            with self.assertRaisesRegex(ResearchError, 'Unreviewed units'):
                normalize_native(payload)
        rate = dict(series_id='JTSJOR', title='Job Openings: Total Nonfarm', provider='FRED',
                    calculation='level', concept_group='JOLTS total nonfarm job openings rate',
                    units='Rate', frequency='Monthly', seasonal_adjustment='Seasonally Adjusted',
                    annual_rate_convention='not annualized', rows=[dict(observation_date='2026-08-01', value=4.3)])
        count = dict(rate, series_id='JTS000000000000000JOL', units='Level in thousands')
        with self.assertRaisesRegex(ResearchError, 'units'):
            comparison_data([rate, count])


if __name__ == '__main__':
    unittest.main()
