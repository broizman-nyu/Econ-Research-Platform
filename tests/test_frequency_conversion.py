"""Offline saved monthly-to-quarterly conversion checks."""
from copy import deepcopy
from decimal import Decimal, localcontext
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.frequency_conversion import aggregate_three, quarterly_pair
from econ_research.local_app import ResearchApp
from econ_research.saved_pair import saved_pair_data
from test_saved_pair import selection


class FrequencyConversionTests(unittest.TestCase):
    def test_calendar_quarter_assignment_and_sum(self):
        a=selection('A','Dollars','Monthly',[('2024-01-01',1),('2024-02-01',2),('2024-03-01',3),
                                               ('2024-04-01',4),('2024-05-01',5),('2024-06-01',6)],end='2024-06-01')
        b=selection('B','Dollars','Monthly',[('2024-01-01',10),('2024-02-01',20),('2024-03-01',30),
                                               ('2024-04-01',40),('2024-05-01',50),('2024-06-01',60)],end='2024-06-01')
        data=saved_pair_data([a,b],'2024-01-01','2024-06-01',conversion_methods=['sum','sum'])
        converted=data['conversion']
        self.assertEqual([row['period'] for row in converted['rows']],['2024Q1','2024Q2'])
        self.assertEqual([row['observation_date'] for row in converted['rows']],['2024-01-01','2024-04-01'])
        self.assertEqual(converted['rows'][0]['display'],{'A':'6.000000','B':'60.000000'})
        self.assertEqual(converted['rows'][1]['display'],{'A':'15.000000','B':'150.000000'})
        self.assertEqual(converted['series'][0]['units'],'Sum of monthly Dollars')
        self.assertIn('2024-03-01=3',converted['rows'][0]['math']['A'])
        self.assertEqual(data['rows'][2]['values']['A'],3)

    def test_average_and_last_use_one_decimal_engine(self):
        self.assertEqual(aggregate_three([1,2,2],'average'),('1.6666666666666666666666666666666666666666666666667','1.666667'))
        with localcontext() as context:
            context.prec=50
            independent=(Decimal(1)+Decimal(2)+Decimal(2))/Decimal(3)
        self.assertEqual(Decimal(aggregate_three([1,2,2],'average')[0]),independent)
        a=selection('A','Percent','Monthly',[('2024-01-01',1),('2024-02-01',2),('2024-03-01',2)])
        b=selection('B','Index','Monthly',[('2024-01-01',10),('2024-02-01',20),('2024-03-01',30)])
        result=saved_pair_data([a,b],'2024-01-01','2024-03-01',conversion_methods=['average','last'])['conversion']
        self.assertEqual(result['rows'][0]['display'],{'A':'1.666667','B':'30.000000'})
        self.assertIn('/ 3',result['rows'][0]['math']['A'])
        self.assertIn('2024-03-01=30',result['rows'][0]['math']['B'])
        self.assertEqual(result['series'][0]['units'],'Percent')
        self.assertEqual(result['series'][1]['units'],'Index')
        self.assertEqual(result['chart_mode'],'separate panels')

    def test_incomplete_quarters_are_missing_even_for_last(self):
        a=selection('A','Percent','Monthly',[('2024-01-01',1),('2024-03-01',3),
                                               ('2024-04-01',4),('2024-05-01',None),('2024-06-01',6)],end='2024-06-01')
        b=selection('B','Percent','Monthly',[('2024-01-01',10),('2024-02-01',20),('2024-03-01',30),
                                               ('2024-04-01',40),('2024-05-01',50),('2024-06-01',60)],end='2024-06-01')
        result=saved_pair_data([a,b],'2024-01-01','2024-06-01',conversion_methods=['last','average'])['conversion']
        self.assertEqual([row['values']['A'] for row in result['rows']],[None,None])
        self.assertIn('2024-02-01: no saved observation',result['rows'][0]['statuses']['A'])
        self.assertIn('2024-05-01: missing source value',result['rows'][1]['statuses']['A'])
        self.assertEqual(result['rows'][0]['display']['B'],'20.000000')
        partial=saved_pair_data([a,b],'2024-02-01','2024-03-01',conversion_methods=['last','average'])['conversion']
        self.assertIn('2024-01-01: outside selected date range',partial['rows'][0]['statuses']['B'])

    def test_unselected_or_unsupported_methods_leave_native_view_usable(self):
        a=selection('A','Percent','Monthly',[('2024-01-01',1),('2024-02-01',2),('2024-03-01',3)])
        b=selection('B','Percent','Monthly',[('2024-01-01',2),('2024-02-01',3),('2024-03-01',4)])
        before=deepcopy([a,b])
        data=saved_pair_data([a,b],'2024-01-01','2024-03-01',conversion_methods=['sum','none'])
        self.assertEqual(data['conversion']['status'],'unavailable')
        self.assertIn('Choose sum',data['conversion']['reason'])
        self.assertEqual([a,b],before)
        self.assertEqual(data['rows'][0]['values'],{'A':1,'B':2})
        weekly=selection('W','Percent','Weekly',[('2024-01-04',4)])
        unsupported=saved_pair_data([a,weekly],'2024-01-01','2024-03-01',conversion_methods=['sum','none'])
        self.assertIn('weekly, daily',unsupported['conversion']['reason'])
        self.assertEqual(unsupported['series'][1]['frequency'],'Weekly')
        daily=selection('D','Percent','Daily',[('2024-01-02',4)])
        self.assertIn('weekly, daily',quarterly_pair([], [a,daily], '2024-01-01','2024-03-01',['sum','none'])['reason'])
        quarterly=selection('Q','Percent','Quarterly',[('2024-01-01',4)])
        self.assertIn('quarterly-to-monthly',quarterly_pair([], [a,quarterly], '2024-01-01','2024-03-01',['sum','last'])['reason'])

    def test_native_quarterly_and_converted_monthly_keep_vintages_isolated(self):
        app=ResearchApp(ROOT,offline=True)
        try:
            catalog=app.catalog()
            gdp=next(r for r in catalog['runs'] if r['name']=='baseline-GDPC1')
            cpi=next(r for r in catalog['runs'] if r['name']=='baseline-CPIAUCSL')
            request=dict(selections=[dict(run_id=gdp['id'],vintage='2026-07-30'),
                                     dict(run_id=cpi['id'],vintage='2026-09-11')],
                         start='2026-01-01',end='2026-06-01',conversion_methods=['native','average'])
            with patch.object(app,'client',side_effect=AssertionError('provider request')):
                earlier=app.compare_saved_pair(request)
                request['selections'][0]['vintage']='2026-08-26'
                later=app.compare_saved_pair(request)
            first,second=earlier['conversion'],later['conversion']
            self.assertEqual(first['status'],'available')
            self.assertEqual([row['period'] for row in first['rows']],['2026Q1','2026Q2'])
            self.assertNotEqual(first['rows'][1]['values']['GDPC1'],second['rows'][1]['values']['GDPC1'])
            self.assertEqual(first['rows'][1]['values']['CPIAUCSL'],second['rows'][1]['values']['CPIAUCSL'])
            self.assertEqual(second['series'][0]['vintage'],'2026-08-26')
            self.assertEqual(second['series'][1]['vintage'],'2026-09-11')
            self.assertEqual(second['series'][1]['snapshot_id'],later['series'][1]['snapshot_id'])
        finally:
            app.executor.shutdown()


if __name__=='__main__':
    unittest.main()
