"""Synthetic reviewed native calendars/domains; not live economic evidence."""
import sys,tempfile,unittest,copy
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from test_fred_series import synthetic,rewrite
from econ_research.native import normalize_native,PROFILES,validate_native_range
from econ_research.fred_coverage import PROFILES as COVERAGE
from econ_research.fred import ResearchError
from econ_research.storage import save_snapshot,replay
from econ_research.learning import learning_records
from econ_research.transformations import definitions

def fixture(root,sid):
 p=synthetic(root,'UNRATE');profile=PROFILES[sid];freq=profile['frequency_short']
 days=[f'2023-{m:02d}-01' for m in ([1,4,7] if freq=='Q' else range(1,6))]
 if freq=='A':days=[f'{year}-01-01' for year in range(2020,2025)]
 if freq=='W':
  day=date(2023,1,1);day+=timedelta(days=(profile['weekday']-day.weekday())%7);days=[(day+timedelta(days=7*i)).isoformat() for i in range(5)]
 p['series_id']=sid;p['query'].update(start=days[0],end=days[-1])
 entries=p['vintage_pages']+[e for g in p['vintages'].values() for e in [g['metadata'],*g['observations']]]
 for e in entries:e['request']['parameters']['series_id']=sid
 for n,g in enumerate(p['vintages'].values()):
  def meta(o):o['seriess'][0].update({k:profile[k] for k in ('title','frequency','frequency_short','seasonal_adjustment','seasonal_adjustment_short','units')},id=sid,observation_start=days[0],observation_end=days[-1])
  rewrite(g['metadata'],meta);e=g['observations'][0];e['request']['parameters'].update(observation_start=days[0],observation_end=days[-1])
  def rows(o):
   o.update(observation_start=days[0],observation_end=days[-1],count=len(days));o['observations']=o['observations'][:len(days)]
   for i,(r,d) in enumerate(zip(o['observations'],days)):r.update(date=d,value='.' if i==2 else str(100+i+n*10))
  rewrite(e,rows)
 return p

class FredCoverageTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
 def test_m3_metadata_native_levels_missingness_and_replay(self):
  from econ_research.catalog import indicators
  ids=('DGORDER','NEWORDER','ANXAVS')
  catalog={entry['id']:entry for entry in indicators()}
  for sid in ids:
   profile=PROFILES[sid]
   self.assertTrue(catalog[sid]['analysis_supported'])
   self.assertEqual(catalog[sid]['default_start'],'2019-01-01')
   self.assertEqual(catalog[sid]['default_calculation'],'mom_pct')
   self.assertEqual(profile['units'],'Millions of Dollars')
   self.assertEqual(profile['frequency'],'Monthly')
   self.assertEqual(profile['seasonal_adjustment'],'Seasonally Adjusted')
   self.assertEqual(set(definitions(sid)),{'mom_pct'})
   payload=fixture(self.root/sid,sid)
   with patch('socket.socket',side_effect=AssertionError('network forbidden')):
    snapshot,data=save_snapshot(payload,self.root/'snapshots')
    self.assertEqual(replay(snapshot)[2],data)
   rows=[row for row in data['observations'] if row['vintage_date']==data['selected_vintages'][0]]
   self.assertEqual(rows[0]['observation_date'],'2023-01-01')
   self.assertEqual(rows[0]['original_value'],'100')
   self.assertEqual(rows[0]['value'],100)
   self.assertEqual(rows[2]['original_value'],'.')
   self.assertIsNone(rows[2]['value'])
 def test_bea_investment_rates_keep_native_values_and_saved_vintages(self):
  ids=('A008RL1Q225SBEA','Y033RL1Q225SBEA','A009RL1Q225SBEA','Y001RL1Q225SBEA')
  from econ_research.catalog import indicators
  catalog={entry['id']:entry for entry in indicators()}
  for sid in ids:
   profile=PROFILES[sid]
   self.assertTrue(catalog[sid]['analysis_supported'])
   self.assertEqual(catalog[sid]['default_start'],'2019-01-01')
   self.assertEqual(profile['units'],'Percent Change from Preceding Period')
   self.assertEqual(profile['seasonal_adjustment'],'Seasonally Adjusted Annual Rate')
   self.assertEqual(set(definitions(sid)),set())
   payload=fixture(self.root/sid,sid)
   for group in payload['vintages'].values():
    rewrite(group['observations'][0],lambda o:o['observations'][0].update(value='-9.4'))
   with patch('socket.socket',side_effect=AssertionError('network forbidden')):
    snapshot,data=save_snapshot(payload,self.root/'snapshots')
    self.assertEqual(replay(snapshot)[2],data)
   rows=[r for r in data['observations'] if r['vintage_date']==data['selected_vintages'][0]]
   self.assertEqual(rows[0]['value'],-9.4)
   self.assertEqual(rows[0]['original_value'],'-9.4')
   self.assertIsNone(rows[2]['value'])
   self.assertEqual(rows[2]['original_value'],'.')
   self.assertEqual([r['observation_date'] for r in rows],['2023-01-01','2023-04-01','2023-07-01'])
 def test_each_profile_and_vintage_learning(self):
  for sid in COVERAGE:
   p=fixture(self.root/sid,sid);d=normalize_native(p);examples=learning_records(d)
   self.assertEqual(len(examples),len(d['observations']))
   self.assertEqual(set(definitions(sid)), {'yoy_pct'} if sid in ('PCEPI','PCEPILFE','PCEC96') else {'mom_pct'} if sid in ('DGORDER','NEWORDER','ANXAVS') else set())
   for r,e in zip(d['observations'],examples):
    self.assertEqual(e['vintage'],r['vintage_date']);self.assertEqual(e['inputs'][0]['original_value'],r['original_value']);self.assertEqual(e['units'],PROFILES[sid]['units'])
    self.assertIsNone(e['substituted_arithmetic'])
   vintages=d['selected_vintages'];a=next(r for r in d['observations'] if r['vintage_date']==vintages[0]);b=next(r for r in d['observations'] if r['vintage_date']==vintages[1]);self.assertEqual(b['value']-a['value'],10)
 def test_weekly_exact_dates_gaps_and_missing(self):
  p=fixture(self.root,'ICSA');g=next(iter(p['vintages'].values()))
  rewrite(g['observations'][0],lambda o:(o['observations'].pop(1),o.update(count=4)))
  d=normalize_native(p);rows=[r for r in d['observations'] if r['vintage_date']==d['selected_vintages'][0]]
  self.assertEqual(rows[1]['observation_date'],'2023-01-14');self.assertIsNone(rows[1]['value']);self.assertIsNone(rows[1]['original_value']);self.assertEqual(rows[1]['status'],'missing_source_period');self.assertIsNone(rows[1]['response_sha256'])
  self.assertEqual(rows[2]['original_value'],'.');self.assertIsNone(rows[2]['value']);self.assertEqual(rows[0]['period'],'2023-01-07')
 def test_wrong_weekday_duplicate_and_units_rejected(self):
  for mode in ['weekday','duplicate','units']:
   p=fixture(self.root/mode,'ICSA');g=next(iter(p['vintages'].values()))
   if mode=='units':rewrite(g['metadata'],lambda o:o['seriess'][0].update(units='Thousands'))
   else:rewrite(g['observations'][0],lambda o:o['observations'][1].update(date='2023-01-15' if mode=='weekday' else o['observations'][0]['date']))
   with self.assertRaises(ResearchError):normalize_native(p)
 def test_domain_zero_negative_and_range(self):
  for sid,value,valid in [('ICSA','0',True),('ICSA','-1',False),('INDPRO','0',False),('TCU','110',True)]:
   p=fixture(self.root/(sid+str(valid)),sid);g=next(iter(p['vintages'].values()));rewrite(g['observations'][0],lambda o:o['observations'][0].update(value=value))
   if valid:normalize_native(p)
   else:
    with self.assertRaises(ResearchError):normalize_native(p)
  with self.assertRaises(ResearchError):validate_native_range('ICSA','2000-01-01','2026-01-01')
 def test_saved_replay_without_socket(self):
  p=fixture(self.root,'CCSA')
  with patch('socket.socket',side_effect=AssertionError('network forbidden')):
   path,d=save_snapshot(p,self.root/'snapshots');self.assertEqual(replay(path)[2],d);self.assertEqual(learning_records(replay(path)[2]),learning_records(d))

 def test_native_export_persists_learning(self):
  import json
  from econ_research.outputs import export_outputs
  d=normalize_native(fixture(self.root,'ICSA'));out=self.root/'export'
  export_outputs(d,{},out,xlsx=False)
  self.assertEqual(json.loads((out/'learning.json').read_bytes()),learning_records(d))

 def test_financial_quotations_and_mortgage_bounds(self):
  if 'MORTGAGE30US' not in COVERAGE:self.skipTest('Financial batch not enabled')
  self.assertEqual(PROFILES['MORTGAGE30US']['weekday'],3)
  with self.assertRaises(ResearchError):validate_native_range('MORTGAGE30US','2019-01-01','2020-01-01')
  p=fixture(self.root,'GS2');g=next(iter(p['vintages'].values()));rewrite(g['observations'][0],lambda o:o['observations'][0].update(value='-0.05'))
  self.assertEqual(normalize_native(p)['observations'][0]['value'],-.05)
  self.assertEqual(PROFILES['GS2']['annual_rate_convention'],'quoted annual interest rate')
  self.assertIn('Citation Required',PROFILES['MORTGAGE30US']['terms'])

 def test_pmms_holiday_source_dates(self):
  from econ_research.native import weekly_source_date
  p=PROFILES['MORTGAGE30US']
  for actual,anchor in [('2024-07-03','2024-07-04'),('2024-11-27','2024-11-28'),('2025-06-18','2025-06-19'),('2025-11-26','2025-11-27'),('2025-12-24','2025-12-25'),('2025-12-31','2026-01-01')]:self.assertEqual(weekly_source_date(date.fromisoformat(anchor),p).isoformat(),actual)
  self.assertEqual(weekly_source_date(date(2026,12,24),p),date(2026,12,24))

 def test_pmms_holiday_boundary_has_no_invented_thursday(self):
  p=fixture(self.root,'MORTGAGE30US');days=['2022-11-17','2022-11-23'];p['query'].update(start=days[0],end=days[-1])
  for g in p['vintages'].values():
   rewrite(g['metadata'],lambda o:o['seriess'][0].update(observation_start=days[0],observation_end=days[-1]))
   e=g['observations'][0];e['request']['parameters'].update(observation_start=days[0],observation_end=days[-1])
   def change(o):
    o.update(observation_start=days[0],observation_end=days[-1],count=2);o['observations']=o['observations'][:2]
    for r,day in zip(o['observations'],days):r['date']=day
   rewrite(e,change)
  d=normalize_native(p)
  for v in d['selected_vintages']:self.assertEqual([r['observation_date'] for r in d['observations'] if r['vintage_date']==v],days)

 def test_balances_keep_negative_and_zero_source_values(self):
  for sid in ['MTSDS133FMS','BOPGSTB']:
   for value in ['-1234.567','0']:
    p=fixture(self.root/(sid+value),sid)
    for g in p['vintages'].values():rewrite(g['observations'][0],lambda o:o['observations'][0].update(value=value))
    d=normalize_native(p);r=d['observations'][0]
    self.assertEqual(r['value'],float(value));self.assertEqual(r['original_value'],value)
    self.assertEqual(learning_records(d)[0]['inputs'][0]['original_value'],value)
 def test_quarter_end_stock_retains_source_quarter_label(self):
  d=normalize_native(fixture(self.root,'GFDEBTN'))
  self.assertEqual(d['observations'][0]['observation_date'],'2023-01-01')
  self.assertEqual(next(iter(d['metadata'].values()))['frequency'],'Quarterly, End of Period')
  for sid in ['TWEXBGSMTH','USSTHPI']:
   p=fixture(self.root/sid,sid)
   for g in p['vintages'].values():rewrite(g['observations'][0],lambda o:o['observations'][0].update(value='-1'))
   with self.assertRaises(ResearchError):normalize_native(p)
