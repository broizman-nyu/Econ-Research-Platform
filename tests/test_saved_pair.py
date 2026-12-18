"""Offline alignment and provenance checks for two saved series."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from econ_research.fred import ResearchError
from econ_research.local_app import ResearchApp
from econ_research.saved_pair import saved_pair_data


def selection(sid, units, frequency, values, *, start='2024-01-01', end='2024-04-01', vintage='2026-01-01'):
    return dict(series_id=sid,title=sid+' name',units=units,frequency=frequency,vintage=vintage,
                vintage_kind='ALFRED series change date',snapshot_id='snapshot-'+sid,
                retrieved_at=['2026-09-11T00:00:00+00:00'],source_agency='Official agency',
                source_url='https://example.org/'+sid,saved_start=start,saved_end=end,
                rows=[dict(observation_date=day,value=value) for day,value in values])


class SavedPairTests(unittest.TestCase):
    def test_monthly_calendar_grid_exposes_both_missing_and_excluded_periods(self):
        a = selection('A','Percent','Monthly',[('2024-01-01',1.0),('2024-03-01',3.0)])
        b = selection('B','Percent','Monthly',[('2024-01-01',2.0),('2024-02-01',None)],end='2024-02-01')
        result = saved_pair_data([a,b],'2024-01-01','2024-04-01')
        self.assertEqual([r['observation_date'] for r in result['rows']],
                         ['2024-01-01','2024-02-01','2024-03-01','2024-04-01'])
        self.assertEqual(result['rows'][1]['statuses'],{'A':'no saved observation','B':'missing source value'})
        self.assertEqual(result['rows'][2]['statuses']['B'],'outside saved range')
        self.assertIsNone(result['rows'][1]['values']['A'])

    def test_quarterly_monthly_alignment_uses_dates_without_conversion(self):
        q = selection('GDP','Billions','Quarterly',[('2024-01-01',100.0),('2024-04-01',102.0)])
        m = selection('CPI','Index','Monthly',[('2024-01-01',300.0),('2024-02-01',301.0),('2024-03-01',302.0),('2024-04-01',303.0)])
        result = saved_pair_data([q,m],'2024-01-01','2024-04-01')
        self.assertEqual(len(result['rows']),4)
        self.assertEqual(result['rows'][1]['statuses']['GDP'],'not an observed native date')
        self.assertIsNone(result['rows'][1]['values']['GDP'])
        self.assertEqual(result['rows'][3]['values'],{'GDP':102.0,'CPI':303.0})

    def test_units_choose_shared_axis_or_independent_panels(self):
        a = selection('A','Percent','Monthly',[('2024-01-01',1.0)])
        same = saved_pair_data([a,selection('B','Percent','Monthly',[('2024-01-01',2.0)])],
                               '2024-01-01','2024-01-01')
        mixed = saved_pair_data([a,selection('B','Index','Monthly',[('2024-01-01',200.0)])],
                                '2024-01-01','2024-01-01')
        self.assertEqual((same['chart_mode'],len(same['charts'])),('shared axis',1))
        self.assertEqual((mixed['chart_mode'],len(mixed['charts'])),('separate panels',2))
        self.assertEqual([c['units'] for c in mixed['charts']],['Percent','Index'])

    def test_missing_expected_period_breaks_chart_line(self):
        a=selection('A','Percent','Monthly',[('2024-01-01',1.0),('2024-03-01',3.0)])
        b=selection('B','Percent','Monthly',[('2024-01-01',2.0),('2024-02-01',2.5),('2024-03-01',3.0)])
        result=saved_pair_data([a,b],'2024-01-01','2024-03-01')
        self.assertEqual(result['charts'][0]['svg'].count('fill="none" stroke="#245a92"'),2)

    def test_replayed_vintage_isolation_and_no_provider_client(self):
        app=ResearchApp(ROOT,offline=True)
        try:
            catalog=app.catalog()
            gdp=next(r for r in catalog['runs'] if r['name']=='baseline-GDPC1')
            unemployment=next(r for r in catalog['runs'] if r['name']=='baseline-UNRATE')
            request=dict(selections=[dict(run_id=gdp['id'],vintage='2026-07-30'),
                                     dict(run_id=unemployment['id'],vintage='2026-09-04')],
                         start='2026-01-01',end='2026-04-01')
            with patch.object(app,'client',side_effect=AssertionError('provider access')):
                earlier=app.compare_saved_pair(request)
                request['selections'][0]['vintage']='2026-08-26'
                later=app.compare_saved_pair(request)
            self.assertEqual((earlier['series'][0]['vintage'],later['series'][0]['vintage']),
                             ('2026-07-30','2026-08-26'))
            self.assertNotEqual(earlier['rows'][-1]['values']['GDPC1'],later['rows'][-1]['values']['GDPC1'])
            self.assertEqual(earlier['rows'][-1]['values']['UNRATE'],later['rows'][-1]['values']['UNRATE'])
            self.assertEqual(earlier['series'][0]['snapshot_id'],later['series'][0]['snapshot_id'])
            with self.assertRaisesRegex(ResearchError,'no saved observations'):
                app.compare_saved_pair(dict(request,selections=[dict(run_id=gdp['id'],vintage='2020-01-01'),request['selections'][1]]))
        finally:
            app.executor.shutdown()


if __name__ == '__main__':
    unittest.main()
