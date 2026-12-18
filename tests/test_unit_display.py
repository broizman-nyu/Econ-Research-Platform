"""Offline checks for reviewed display scaling over immutable saved observations."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.fred import ResearchError
from econ_research.saved_pair import saved_pair_data
from econ_research.unit_rules import BILLIONS, MILLIONS, display_choices
from tests.test_saved_pair import selection


class UnitDisplayTests(unittest.TestCase):
    def test_reviewed_gdp_scale_and_preserved_native_rebasing(self):
        fred=selection('GDPC1',BILLIONS,'Quarterly',[('2024-01-01',100.0),('2024-04-01',110.0)])
        bea=selection('BEA_GDP',MILLIONS,'Quarterly',[('2024-01-01',100000.0),('2024-04-01',112000.0)])
        before=deepcopy([fred,bea])
        native=saved_pair_data([fred,bea],'2024-01-01','2024-04-01',base_date='2024-01-01')
        scaled=saved_pair_data([fred,bea],'2024-01-01','2024-04-01',base_date='2024-01-01',
                               display_units=[MILLIONS,MILLIONS])
        self.assertEqual(native['chart_mode'],'separate panels')
        self.assertEqual(scaled['chart_mode'],'shared axis')
        self.assertEqual(scaled['series'][0]['source_units'],BILLIONS)
        self.assertEqual(scaled['series'][0]['units'],MILLIONS)
        self.assertEqual(scaled['rows'][1]['values']['GDPC1'],110000.0)
        self.assertEqual(scaled['rows'][1]['values']['BEA_GDP'],112000.0)
        self.assertEqual(scaled['rebasing']['rows'],native['rebasing']['rows'])
        self.assertEqual([fred,bea],before)
        reverse=saved_pair_data([fred,bea],'2024-01-01','2024-04-01',display_units=[BILLIONS,BILLIONS])
        self.assertEqual(reverse['rows'][0]['values']['BEA_GDP'],100.0)

    def test_unsupported_or_ambiguous_units_rejected(self):
        self.assertEqual(len(display_choices('UNRATE','Percent')),1)
        self.assertEqual(len(display_choices('GDPC1','Billions of Chained 2022 Dollars')),1)
        fred=selection('GDPC1',BILLIONS,'Quarterly',[('2024-01-01',100.0)])
        other=selection('UNRATE','Percent','Monthly',[('2024-01-01',4.0)])
        with self.assertRaisesRegex(ResearchError,'Unsupported display-unit'):
            saved_pair_data([fred,other],'2024-01-01','2024-01-01',display_units=[MILLIONS,BILLIONS])
        other=selection('OTHER','Percent','Monthly',[('2024-01-01',5.0)])
        rate=selection('RATE','Percent','Monthly',[('2024-01-01',4.0)])
        rate['concept_group']='Unemployment rate';other['concept_group']='Savings rate'
        self.assertEqual(saved_pair_data([rate,other],'2024-01-01','2024-01-01')['chart_mode'],'separate panels')

    def test_monthly_quarterly_derivation_uses_native_inputs(self):
        monthly=selection('UNRATE','Percent','Monthly',[('2024-01-01',4.0),('2024-02-01',5.0),('2024-03-01',6.0)],end='2024-03-01')
        quarterly=selection('GDPC1',BILLIONS,'Quarterly',[('2024-01-01',100.0)],end='2024-03-01')
        result=saved_pair_data([monthly,quarterly],'2024-01-01','2024-03-01',
                               conversion_methods=['average','native'],display_units=['Percent',MILLIONS])
        self.assertEqual(result['conversion']['series'][1]['source_units'],BILLIONS)
        self.assertEqual(result['conversion']['rows'][0]['values']['GDPC1'],100.0)
        self.assertEqual(result['rows'][0]['values']['GDPC1'],100000.0)
        self.assertEqual(monthly['rows'][0]['value'],4.0)


if __name__=='__main__':unittest.main()
