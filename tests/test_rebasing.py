"""Offline base-100 checks over independently saved native observations."""
from decimal import Decimal, localcontext
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from econ_research.local_app import ResearchApp
from econ_research.rebasing import indexed_value, rebase_pair
from econ_research.saved_pair import saved_pair_data
from test_saved_pair import selection


class RebasingTests(unittest.TestCase):
    def test_decimal_calculation_and_selected_observation_math(self):
        a = selection('A','Dollars','Monthly',[('2024-01-01',3),('2024-02-01',4)])
        b = selection('B','Percent','Monthly',[('2024-01-01',2),('2024-02-01',3)])
        data = saved_pair_data([a,b],'2024-01-01','2024-02-01','2024-01-01')
        rebased = data['rebasing']
        self.assertEqual(rebased['status'],'available')
        self.assertEqual(rebased['rows'][0]['display'],{'A':'100.000000','B':'100.000000'})
        with localcontext() as context:
            context.prec = 50
            independent = Decimal(100)*Decimal(4)/Decimal(3)
        self.assertEqual(Decimal(indexed_value(4,3)[0]),independent)
        self.assertEqual(rebased['rows'][1]['display']['A'],'133.333333')
        self.assertEqual(rebased['rows'][1]['display']['B'],'150.000000')
        self.assertIn('4 Dollars / 3 Dollars',rebased['rows'][1]['math']['A'])
        self.assertIn('not a comparison',rebased['meaning'])
        self.assertIn('Index (selected base = 100)',rebased['svg'])
        self.assertEqual(data['rows'][1]['values'],{'A':4,'B':3})

    def test_base_date_requires_exact_observations_and_compatible_frequency(self):
        a=selection('A','Dollars','Monthly',[('2024-01-01',10),('2024-02-01',11)])
        b=selection('B','Percent','Monthly',[('2024-01-01',2),('2024-02-01',3)])
        self.assertIn('within the selected range',saved_pair_data([a,b],'2024-01-01','2024-02-01','2024-03-01')['rebasing']['reason'])
        self.assertIn('exact base date',saved_pair_data([a,b],'2024-01-01','2024-02-01','2024-01-15')['rebasing']['reason'])
        self.assertIn('invalid',saved_pair_data([a,b],'2024-01-01','2024-02-01','2024-02-30')['rebasing']['reason'])
        quarterly=selection('Q','Dollars','Quarterly',[('2024-01-01',100)])
        self.assertIn('Native frequencies differ',saved_pair_data([quarterly,b],'2024-01-01','2024-02-01','2024-01-01')['rebasing']['reason'])

    def test_missing_zero_negative_and_nonfinite_base_reasons(self):
        a=selection('A','Dollars','Monthly',[('2024-01-01',10),('2024-02-01',11)])
        for value,expected in ((None,'missing source value'),(0,'greater than zero'),(-1,'greater than zero')):
            b=selection('B','Dollars','Monthly',[('2024-01-01',value),('2024-02-01',3)])
            rebased=saved_pair_data([a,b],'2024-01-01','2024-02-01','2024-01-01')['rebasing']
            self.assertEqual(rebased['status'],'unavailable')
            self.assertIn(expected,rebased['reason'])
            self.assertIsNone(rebased['svg'])
        rows=[dict(observation_date='2024-01-01',statuses={'A':'observed','B':'observed'},
                   values={'A':10,'B':float('inf')},present=['A','B'])]
        series=[{'series_id':'A','frequency':'Monthly'},{'series_id':'B','frequency':'Monthly'}]
        self.assertIn('finite',rebase_pair(rows,series,'2024-01-01','2024-01-01','2024-01-01')['reason'])

    def test_union_dates_keep_missing_and_nonnative_periods(self):
        a=selection('A','Dollars','Monthly',[('2024-01-01',10),('2024-03-01',15)],end='2024-03-01')
        b=selection('B','Percent','Monthly',[('2024-01-01',2),('2024-02-01',None),('2024-03-01',3)],end='2024-03-01')
        data=saved_pair_data([a,b],'2024-01-01','2024-04-01','2024-01-01')
        rows=data['rebasing']['rows']
        self.assertEqual([r['observation_date'] for r in rows],['2024-01-01','2024-02-01','2024-03-01','2024-04-01'])
        self.assertEqual(rows[1]['statuses'],{'A':'no saved observation','B':'missing source value'})
        self.assertEqual(rows[1]['values'],{'A':None,'B':None})
        self.assertEqual(rows[2]['display'],{'A':'150.000000','B':'150.000000'})
        self.assertEqual(rows[3]['statuses'],{'A':'outside saved range','B':'outside saved range'})
        self.assertEqual(data['rows'][2]['values'],{'A':15,'B':3})

    def test_replayed_vintage_isolation_without_provider_request(self):
        app=ResearchApp(ROOT,offline=True)
        try:
            catalog=app.catalog()
            gdp=next(r for r in catalog['runs'] if r['name']=='baseline-GDPC1')
            bea=next(r for r in catalog['runs'] if r['name']=='baseline-BEA_GDP')
            request=dict(selections=[dict(run_id=gdp['id'],vintage='2026-07-30'),
                                     dict(run_id=bea['id'],vintage='snapshot')],
                         start='2026-01-01',end='2026-04-01',base_date='2026-01-01')
            with patch.object(app,'client',side_effect=AssertionError('provider access')):
                earlier=app.compare_saved_pair(request)
                request['selections'][0]['vintage']='2026-08-26'
                later=app.compare_saved_pair(request)
            self.assertEqual(earlier['rebasing']['status'],'available')
            self.assertEqual(later['rebasing']['status'],'available')
            self.assertNotEqual(earlier['rebasing']['rows'][1]['display']['GDPC1'],later['rebasing']['rows'][1]['display']['GDPC1'])
            self.assertEqual(earlier['rebasing']['rows'][1]['display']['BEA_GDP'],later['rebasing']['rows'][1]['display']['BEA_GDP'])
            self.assertEqual(later['series'][0]['vintage'],'2026-08-26')
            self.assertIsNone(later['series'][1]['vintage'])
            self.assertNotEqual(later['series'][0]['snapshot_id'],later['series'][1]['snapshot_id'])
        finally:
            app.executor.shutdown()


if __name__ == '__main__':
    unittest.main()
