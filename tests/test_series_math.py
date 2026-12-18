"""Independent arithmetic, calendar, missingness, metadata and comparison checks."""
from copy import deepcopy
from datetime import date, timedelta
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from econ_research.series_math import convert_frequency, transform_rows, measurement_metadata
from econ_research.frequency_comparison import configured_comparison, configured_svg
from econ_research.fred import ResearchError


def rows(values): return [dict(observation_date=d,value=v) for d,v in values]


class SeriesMathTests(unittest.TestCase):
    def test_convert_before_annualized_inflation(self):
        source=rows([('2024-01-31',100),('2024-02-29',101),('2024-03-31',102),('2024-04-30',103),('2024-05-31',104),('2024-06-30',105)])
        converted=convert_frequency(source,'M','Q','automatic',metadata={'indicator_type':'index'},as_of='2025-01-01')
        self.assertEqual([r['value'] for r in converted],[101,104])
        result,units=transform_rows(converted,'Q','qoq_annualized_pct',metadata={'units':'Index'})
        self.assertIsNone(result[0]['value']);self.assertAlmostEqual(result[1]['value'],100*((104/101)**4-1))
        self.assertEqual(units,'Percent at annual rate');self.assertEqual(source[0]['observation_date'],'2024-01-31')

    def test_all_methods_and_automatic_metadata(self):
        source=rows([('2024-01-01',3),('2024-02-01',1),('2024-03-01',5)])
        for method,expected in [('average',3),('sum',9),('first',3),('last',5),('minimum',1),('maximum',5)]:
            self.assertEqual(convert_frequency(source,'M','Q',method,as_of='2025-01-01')[0]['value'],expected)
        for kind,annual,expected in [('index','not annualized',3),('rate','not annualized',3),('stock','not annualized',5),('flow','not annualized',9),('flow','annual rate',3)]:
            self.assertEqual(convert_frequency(source,'M','Q',metadata={'indicator_type':kind,'annual_rate_convention':annual},as_of='2025-01-01')[0]['value'],expected)
        with self.assertRaises(ResearchError):convert_frequency(source,'M','Q',metadata={})
        with self.assertRaisesRegex(ResearchError,'underlying level/index'):
            convert_frequency(source,'M','Q','average',metadata={'already_percentage_change':True})
        with self.assertRaisesRegex(ResearchError,'underlying level/index'):
            convert_frequency(source,'M','Q','average',metadata={'indicator_type':'growth rate'})

    def test_incomplete_and_preliminary_propagation(self):
        source=rows([('2024-01-01',1),('2024-03-01',3)])
        self.assertIsNone(convert_frequency(source,'M','Q','average',as_of='2025-01-01')[0]['value'])
        result=convert_frequency(source,'M','Q','average',partial_periods=True,as_of='2025-01-01')
        self.assertEqual(result[0]['value'],2);self.assertTrue(result[0]['preliminary'])
        self.assertIn('preliminary',transform_rows(result,'Q')[0][0]['status'])
        full=rows([('2024-01-01',1),('2024-02-01',2),('2024-03-01',3)])
        self.assertIsNone(convert_frequency(full,'M','Q','last',as_of='2024-03-15')[0]['value'])

    def test_daily_weekly_monthly_quarterly_annual(self):
        start=date(2024,1,1);daily=rows([((start+timedelta(days=i)).isoformat(),1) for i in range(366)])
        for target,count in [('M',12),('Q',4),('A',1)]:
            result=convert_frequency(daily,'D',target,'sum',as_of='2025-01-01');self.assertEqual(len(result),count);self.assertEqual(sum(r['value'] for r in result),366)
        weekly=rows([((date(2023,12,29)+timedelta(days=7*i)).isoformat(),1) for i in range(54)])
        for target in ('M','Q','A'):
            result=convert_frequency(weekly,'W',target,'average',as_of='2026-01-01');self.assertEqual(next(r for r in result if r['observation_date']=='2024-01-01')['value'],1)
        monthly=rows([(f'2024-{i:02d}-28',i) for i in range(1,13)])
        self.assertEqual(convert_frequency(monthly,'M','A','sum',as_of='2025-01-01')[0]['value'],78)
        quarterly=rows([(f'2024-{i:02d}-30',i) for i in (3,6,9,12)])
        self.assertEqual(convert_frequency(quarterly,'Q','A','sum',as_of='2025-01-01')[0]['value'],30)
        with self.assertRaisesRegex(ResearchError,'interpolation'):convert_frequency(quarterly,'Q','M')

    def test_transformations_and_calendar_gaps(self):
        source=[dict(observation_date=f'2024-{i:02d}-01',value=v,status='observed',preliminary=False) for i,v in enumerate([100,110,121],1)]
        for name,expected in [('change',11),('pct_change',10),('mom_pct',10),('mom_annualized_pct',100*(1.1**12-1)),('rolling_average',115.5)]:
            actual,_=transform_rows(source,'M',name,metadata={'units':'Index'},window=2);self.assertAlmostEqual(actual[-1]['value'],expected)
        self.assertAlmostEqual(transform_rows(source,'M','rolling_std',window=2)[0][-1]['value'],(60.5)**.5)
        self.assertEqual(transform_rows(source,'M','index',base_period='2024-02-01')[0][1]['value'],100)
        self.assertAlmostEqual(transform_rows(source,'M','log')[0][0]['value'],4.605170185988092)
        self.assertEqual(transform_rows(source,'M','pp_change',metadata={'units':'Percent'})[0][-1]['value'],11)
        with self.assertRaises(ResearchError):transform_rows(source,'M','qoq_pct')
        with self.assertRaises(ResearchError):transform_rows(source,'M','pp_change',metadata={'units':'Dollars'})
        with self.assertRaises(ResearchError):transform_rows(source,'M','pp_change',metadata={'units':'Dollars per hour','indicator_type':'rate'})
        gapped=[source[0],source[2]];self.assertIsNone(transform_rows(gapped,'M','pct_change')[0][-1]['value'])
        annual=[{**source[0],'observation_date':'2023-01-01'},{**source[1],'observation_date':'2024-01-01'}]
        self.assertAlmostEqual(transform_rows(annual,'A','yoy_pct')[0][-1]['value'],10)
        with self.assertRaises(ResearchError):transform_rows(source,'M','pct_change',metadata={'already_percentage_change':True})
        with self.assertRaises(ResearchError):transform_rows(source,'M','rolling_std',window=1)
        self.assertIsNone(transform_rows([{**source[0],'value':0}],'M','log')[0][0]['value'])

    def test_normalized_quarter_alignment_dual_axis_and_input_preservation(self):
        def selection(sid,frequency,units,values):return dict(series_id=sid,title=sid,frequency=frequency,units=units,calculation='level',rows=rows(values),details={'snapshot_id':'saved-'+sid,'metadata':{'indicator_type':'index' if 'Index' in units else 'flow','annual_rate_convention':'annual rate'}})
        a=selection('X','Monthly','Index',[('2024-01-31',100),('2024-02-29',101),('2024-03-31',102)])
        b=selection('Y','Quarterly','Billions of Dollars',[('2024-03-31',1000)])
        before=deepcopy([a,b]);options=[{'aggregation':'average'},{'axis':'secondary'}]
        data=configured_comparison([a,b],options,'Q')
        self.assertEqual(data['rows'][0]['observation_date'],'2024-01-01');self.assertEqual(data['rows'][0]['values'],{'X':101,'Y':1000})
        self.assertEqual([a,b],before);self.assertIn('secondary',configured_svg(data));self.assertEqual(data['series'][0]['snapshot_id'],'saved-X')
        with self.assertRaisesRegex(ResearchError,'Y-axis'):configured_comparison([a,b],[{},{}],'Q')

    def test_registry_level_and_published_growth_guards(self):
        import json
        records={r['identifier']:r for r in json.loads((Path(__file__).resolve().parents[1]/'metadata/SERIES_REGISTRY.json').read_bytes())['records']}
        for sid in ('BEA_GDP','BEA_CORE_PCE_PRICE','BEA_PCE_MONTHLY','GDPC1'):
            self.assertFalse(records[sid]['already_percentage_change'],sid)
        self.assertEqual(records['BEA_GDP']['default_aggregation_method'],'average')
        for sid in ('BEA_GDP_GROWTH','BEA_CORE_PCE_INFLATION','BEA_GDP_PRICE_GROWTH'):
            self.assertTrue(records[sid]['already_percentage_change'],sid)
        self.assertEqual(records['REVOLSL']['default_aggregation_method'],'last')

    def test_exact_monthly_and_quarterly_year_over_year(self):
        source=[dict(observation_date=day,value=value,status='observed') for day,value in [('2023-01-01',100),('2024-01-01',110)]]
        for frequency in ('M','Q'):
            self.assertAlmostEqual(transform_rows(source,frequency,'yoy_pct')[0][-1]['value'],10)
        shifted=[source[0],{**source[1],'observation_date':'2024-04-01'}]
        self.assertIsNone(transform_rows(shifted,'Q','yoy_pct')[0][-1]['value'])


if __name__=='__main__':unittest.main()
