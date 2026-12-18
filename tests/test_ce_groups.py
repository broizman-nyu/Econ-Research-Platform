"""Annual CE group mappings, comparison boundaries, export, and offline replay."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from test_fred_coverage import fixture
from econ_research.ce_groups import PROFILES
from econ_research.catalog import indicators
from econ_research.comparison import comparison_data, export_comparison
from econ_research.fred import ResearchError
from econ_research.native import normalize_native, period_index
from econ_research.storage import replay, save_snapshot
from econ_research.transformations import shift_period


def result(sid, value, year='2023-01-01'):
    p = PROFILES[sid]
    return dict(series_id=sid, title=p['title'], provider='FRED', calculation='level',
        concept_group=p['concept_group'], measure_kind='native level', label='Original level',
        units=p['units'], frequency=p['frequency'], seasonal_adjustment=p['seasonal_adjustment'],
        annual_rate_convention=p['annual_rate_convention'], population=p['population'],
        group_scheme=p['group_scheme'], group_label=p['group_label'], group_reference=p['group_reference'],
        source_agency=p['source_agency'], source_url='https://fred.stlouisfed.org/series/' + sid,
        details={'snapshot_id': 'synthetic-' + sid}, rows=[dict(observation_date=year, value=value)])


class CeGroupTests(unittest.TestCase):
    def test_unique_verified_group_family_and_catalog_labels(self):
        self.assertEqual(len(PROFILES), 18)
        catalog = {row['id']: row for row in indicators()}
        records = {row['identifier']: row for row in json.loads((ROOT / 'metadata/SERIES_REGISTRY.json').read_bytes())['records']}
        for sid, profile in PROFILES.items():
            self.assertEqual(catalog[sid]['group_label'], profile['group_label'])
            self.assertTrue(catalog[sid]['analysis_supported'])
            self.assertEqual(records[sid]['units'], 'U.S. Dollars')
            self.assertEqual(records[sid]['frequency'], 'Annual')
        self.assertEqual(period_index('2023-01-01', 'A'), period_index('2022-01-01', 'A') + 1)
        self.assertEqual(shift_period('2023-01-01', 'A', -1), '2022-01-01')
        with self.assertRaises(ResearchError): period_index('2023-02-01', 'A')

    def test_annual_native_mapping_and_offline_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            sid = 'CXUINCAFTTXLB0102M'
            payload = fixture(Path(temp), sid)
            native = normalize_native(payload)
            self.assertEqual(native['metadata'][native['selected_vintages'][0]]['group_label'], 'lowest 20%')
            self.assertEqual(native['observations'][0]['period'], '2020')
            with patch('socket.socket', side_effect=AssertionError('network forbidden')):
                path, saved = save_snapshot(payload, Path(temp) / 'snapshots')
                self.assertEqual(replay(path)[2], saved)

    def test_group_comparison_all_six_and_selected_point(self):
        ids = ['CXUTOTALEXPLB01' + code + 'M' for code in ('01','02','03','04','05','06')]
        selected = [result(sid, 100 + index * 10) for index, sid in enumerate(ids)]
        data = comparison_data(selected, selected_date='2023-01-01')
        self.assertEqual(len(data['series']), 6)
        self.assertEqual(data['selected_point']['values'][ids[-1]], 150)
        self.assertEqual(data['overlap_dates'], 1)
        self.assertIn('not the arithmetic mean', data['note'])
        with tempfile.TemporaryDirectory() as temp:
            export_comparison(data, Path(temp) / 'comparison')
            exported = json.loads((Path(temp) / 'comparison/comparison.json').read_bytes())
            self.assertEqual(exported['series'][1]['group_label'], 'lowest 20%')
            with (Path(temp) / 'comparison/comparison.csv').open(encoding='utf-8-sig', newline='') as file:
                self.assertEqual(next(csv.reader(file)), ['Observation date', *ids])
            book = load_workbook(Path(temp) / 'comparison/comparison.xlsx', read_only=True)
            header = [cell.value for cell in next(book['Series metadata'].iter_rows())]
            self.assertIn('group_label', header)
            self.assertIn('group_scheme', header)
            self.assertEqual(book['Series metadata'].cell(3, header.index('group_label') + 1).value, 'lowest 20%')
            book.close()
        other = dict(selected[1], group_scheme='income range')
        with self.assertRaisesRegex(ResearchError, 'group scheme'):
            comparison_data([selected[0], other])
        with self.assertRaisesRegex(ResearchError, 'no shared date'):
            comparison_data([selected[0], result(ids[1], 100, '2022-01-01')], selected_date='2023-01-01')

    def test_annual_growth_and_common_base_retain_native_values(self):
        ids = ('CXUINCBEFTXLB0102M', 'CXUINCBEFTXLB0103M')
        pair = [result(sid, 110 + index * 100) for index, sid in enumerate(ids)]
        for index, item in enumerate(pair):
            item['rows'].insert(0, dict(observation_date='2022-01-01', value=100 + index * 100))
        growth = comparison_data(pair, view='yoy_pct', selected_date='2023-01-01')
        self.assertEqual(growth['rows'][1]['values'][ids[0]], 10)
        self.assertEqual(growth['native_rows'][1]['values'][ids[0]], 110)
        self.assertEqual(growth['rows'][0]['statuses'][ids[0]], 'missing comparison input')
        indexed = comparison_data(pair, view='indexed', base_date='2022-01-01')
        self.assertEqual(indexed['rows'][0]['values'][ids[1]], 100)
        self.assertEqual(indexed['rows'][1]['values'][ids[1]], 105)
        with tempfile.TemporaryDirectory() as temp:
            export_comparison(indexed, Path(temp) / 'indexed')
            with (Path(temp) / 'indexed/comparison-native.csv').open(encoding='utf-8-sig', newline='') as file:
                native = list(csv.reader(file))
            self.assertEqual(native[1][1:], ['100', '200'])
            book = load_workbook(Path(temp) / 'indexed/comparison.xlsx', read_only=True)
            self.assertIn('Native values', book.sheetnames)
            book.close()
        with self.assertRaisesRegex(ResearchError, 'common base period'):
            comparison_data(pair, view='indexed', base_date='2020-01-01')


if __name__ == '__main__': unittest.main()
