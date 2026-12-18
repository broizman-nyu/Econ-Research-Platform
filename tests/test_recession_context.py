"""Offline NBER chronology and saved-chart overlay checks."""
from copy import deepcopy
from datetime import date
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.recession_context import CHRONOLOGY, period_in_recession, recession_bands
from econ_research.saved_pair import saved_pair_data
from test_saved_pair import selection


class RecessionContextTests(unittest.TestCase):
    def test_official_boundaries_and_static_provenance(self):
        self.assertEqual(CHRONOLOGY['source_updated'],'2023-03-14')
        self.assertEqual(CHRONOLOGY['checked_date'],'2026-09-27')
        self.assertEqual(len(CHRONOLOGY['periods']),34)
        for day,expected in [('2020-02-01',False),('2020-03-01',True),('2020-04-01',True),('2020-05-01',False),
                             ('2007-12-01',False),('2008-01-01',True),('2009-06-01',True),('2009-07-01',False)]:
            self.assertEqual(period_in_recession(day,'Monthly'),expected,day)

    def test_quarterly_uses_separate_nber_chronology(self):
        for day,expected in [('2019-10-01',False),('2020-01-01',True),('2020-04-01',True),('2020-07-01',False)]:
            self.assertEqual(period_in_recession(day,'Quarterly'),expected,day)
        bands=recession_bands('2019-10-01','2020-07-01','Quarterly')
        self.assertEqual(len(bands),1)
        self.assertIn('2019Q4 peak; 2020Q2 trough',bands[0]['label'])
        self.assertEqual(bands[0]['start_ordinal'],(date(2019,10,1).toordinal()+date(2020,1,1).toordinal())/2)
        self.assertEqual(bands[0]['end_ordinal'],(date(2020,4,1).toordinal()+date(2020,7,1).toordinal())/2)

    def test_monthly_and_weekly_alignment(self):
        monthly=recession_bands('2020-01-01','2020-06-01','Monthly')
        self.assertEqual(len(monthly),1)
        self.assertEqual(monthly[0]['start_ordinal'],(date(2020,2,1).toordinal()+date(2020,3,1).toordinal())/2)
        self.assertEqual(monthly[0]['end_ordinal'],(date(2020,4,1).toordinal()+date(2020,5,1).toordinal())/2)
        self.assertFalse(period_in_recession('2020-02-27','Weekly'))
        self.assertTrue(period_in_recession('2020-03-05','Weekly'))
        weekly=recession_bands('2020-02-27','2020-05-07','Weekly')
        self.assertEqual((weekly[0]['start_ordinal'],weekly[0]['end_ordinal']),
                         (date(2020,3,1).toordinal(),date(2020,5,1).toordinal()))

    def test_overlay_is_optional_and_preserves_saved_values_and_scatter(self):
        a=selection('A','Percent','Monthly',[('2020-02-01',2),('2020-03-01',None),('2020-04-01',4),('2020-05-01',5)])
        b=selection('B','Percent','Monthly',[('2020-02-01',3),('2020-03-01',4),('2020-04-01',5),('2020-05-01',6)])
        before=deepcopy([a,b])
        plain=saved_pair_data([a,b],'2020-02-01','2020-05-01','2020-02-01')
        shaded=saved_pair_data([a,b],'2020-02-01','2020-05-01','2020-02-01',True)
        self.assertEqual([a,b],before)
        self.assertEqual(plain['rows'],shaded['rows'])
        self.assertEqual(plain['series'],shaded['series'])
        self.assertEqual(plain['scatter'],shaded['scatter'])
        self.assertNotIn('recession-band',plain['charts'][0]['svg'])
        self.assertIn('recession-band',shaded['charts'][0]['svg'])
        self.assertIn('recession-band',shaded['rebasing']['svg'])
        self.assertNotIn('recession-band',shaded['scatter']['svg'])
        self.assertEqual(shaded['charts'][0]['recession_context']['shaded_observation_dates'],['2020-03-01','2020-04-01'])
        self.assertEqual(shaded['rows'][1]['statuses']['A'],'missing source value')

    def test_mixed_frequency_shared_chart_is_explicitly_unshaded(self):
        q=selection('Q','Percent','Quarterly',[('2020-01-01',2),('2020-04-01',4)])
        m=selection('M','Percent','Monthly',[('2020-01-01',3),('2020-02-01',4),('2020-03-01',5),('2020-04-01',6)])
        data=saved_pair_data([q,m],'2020-01-01','2020-04-01',show_recessions=True)
        self.assertEqual(data['charts'][0]['recession_context']['status'],'unavailable')
        self.assertNotIn('recession-band',data['charts'][0]['svg'])
        self.assertEqual(data['scatter']['paired_count'],0)
        m['units']='Index'
        separate=saved_pair_data([q,m],'2020-01-01','2020-04-01',show_recessions=True)
        self.assertEqual([chart['recession_context']['frequency'] for chart in separate['charts']],['Quarterly','Monthly'])
        self.assertTrue(all('recession-band' in chart['svg'] for chart in separate['charts']))


if __name__=='__main__':
    unittest.main()
