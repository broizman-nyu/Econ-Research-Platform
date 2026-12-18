"""Focused exact-date scatter checks over saved-pair alignment."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.local_app import ResearchApp
from econ_research.saved_pair import saved_pair_data
from test_saved_pair import selection


class ScatterTests(unittest.TestCase):
    def test_exact_date_pairs_only(self):
        first=selection('A','Percent','Monthly',[('2024-01-01',1.0),('2024-02-01',2.0),('2024-03-01',3.0)])
        second=selection('B','Index','Monthly',[('2024-01-01',10.0),('2024-03-01',30.0)])
        data=saved_pair_data([first,second],'2024-01-01','2024-03-01')
        self.assertEqual(data['scatter']['points'],[
            {'observation_date':'2024-01-01','x':1.0,'y':10.0},
            {'observation_date':'2024-03-01','x':3.0,'y':30.0}])
        self.assertEqual(data['scatter']['excluded_count'],1)
        self.assertEqual(data['rows'][1]['scatter_status'],'B: no saved observation')
        self.assertEqual(data['scatter']['svg'].count('<circle '),2)
        self.assertNotIn('<line ',data['scatter']['svg'].split('<circle ')[-1])

    def test_missing_and_outside_range_remain_visible(self):
        first=selection('A','Percent','Monthly',[('2024-01-01',1.0),('2024-02-01',None)],end='2024-02-01')
        second=selection('B','Percent','Monthly',[('2024-01-01',2.0),('2024-02-01',2.5),('2024-03-01',3.0)])
        data=saved_pair_data([first,second],'2024-01-01','2024-03-01')
        self.assertEqual(data['scatter']['paired_count'],1)
        self.assertEqual(data['rows'][1]['scatter_status'],'A: missing source value')
        self.assertEqual(data['rows'][2]['scatter_status'],'A: outside saved range')
        self.assertEqual(data['scatter']['excluded_count'],2)

    def test_incompatible_frequencies_block_even_matching_dates(self):
        quarterly=selection('GDP','Billions','Quarterly',[('2024-01-01',100.0)])
        monthly=selection('CPI','Index','Monthly',[('2024-01-01',300.0),('2024-02-01',301.0)])
        data=saved_pair_data([quarterly,monthly],'2024-01-01','2024-02-01')
        self.assertEqual(data['scatter']['paired_count'],0)
        self.assertFalse(data['scatter']['compatible_frequencies'])
        self.assertIsNone(data['scatter']['svg'])
        self.assertTrue(all(row['scatter_status']=='incompatible frequencies' for row in data['rows']))
        self.assertEqual(data['rows'][0]['values'],{'GDP':100.0,'CPI':300.0})

    def test_saved_vintage_and_snapshot_provenance_without_provider(self):
        app=ResearchApp(ROOT,offline=True)
        try:
            catalog=app.catalog()
            fred=next(r for r in catalog['runs'] if r['name']=='baseline-UNRATE')
            bls=next(r for r in catalog['runs'] if r['name']=='baseline-CES0000000001')
            request=dict(selections=[dict(run_id=fred['id'],vintage='2026-09-04'),
                                     dict(run_id=bls['id'],vintage='snapshot')],
                         start='2026-01-01',end='2026-04-01')
            with patch.object(app,'client',side_effect=AssertionError('provider request')):
                data=app.compare_saved_pair(request)
            self.assertEqual(data['scatter']['paired_count'],4)
            self.assertEqual(data['scatter']['x_series_id'],'UNRATE')
            self.assertEqual(data['scatter']['y_series_id'],'CES0000000001')
            self.assertEqual(data['series'][0]['vintage'],'2026-09-04')
            self.assertIsNone(data['series'][1]['vintage'])
            self.assertIn('retrieval snapshot',data['series'][1]['vintage_kind'])
            self.assertNotEqual(data['series'][0]['snapshot_id'],data['series'][1]['snapshot_id'])
            self.assertTrue(all(row['scatter_status']=='paired' for row in data['rows']))
        finally:
            app.executor.shutdown()


if __name__=='__main__':
    unittest.main()
