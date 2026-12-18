"""Same-unit chart comparison and downloadable evidence checks."""
import csv
import json
from datetime import date
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from econ_research.comparison import comparison_data, comparison_svg, export_comparison, QUARTERLY_GROWTH_KEY
from econ_research.catalog import indicators
from econ_research.fred import ResearchError, canonical
from econ_research.local_app import ResearchApp
from econ_research.native import PROFILES as FRED_PROFILES


def selected(sid, units, dates, *, frequency='Monthly'):
    return dict(series_id=sid, title=sid+' title', provider='BLS', calculation='level',
        concept_group='Test shared rate', measure_kind='native level',
        label='Original level', units=units, frequency=frequency, seasonal_adjustment='Seasonally Adjusted',
        vintage=None, start='2024-01-01', end='2024-03-01', origin='saved',
        retrieved_at=['2026-09-01T00:00:00Z'], source_agency='Test agency',
        source_url='https://example.org/source', methodology_url='https://example.org/method',
        details={'snapshot_id':'test-'+sid},
        rows=[{'observation_date': day, 'value': value} for day, value in dates])


class ComparisonTests(unittest.TestCase):
    def test_import_export_price_levels_and_browser_pins(self):
        results = []
        for sid, values in [('EIUIR', [139.4, None, 140.5]), ('EIUIQ', [148.0, 148.4, 149.0])]:
            result = selected(sid, 'Index 2000=100', list(zip(
                ['2024-01-01', '2024-02-01', '2024-03-01'], values)))
            result.update(concept_group=None, seasonal_adjustment='Not Seasonally Adjusted',
                          annual_rate_convention='not annualized',
                          comparison_measure_key=['native level', sid])  # Older saved selection.
            results.append(result)
        original = json.loads(json.dumps(results))
        data = comparison_data(results)
        self.assertEqual(data['rows'][0]['values'], {'EIUIR': 139.4, 'EIUIQ': 148.0})
        self.assertIsNone(data['rows'][1]['values']['EIUIR'])
        self.assertEqual(data['series'][0]['snapshot_id'], 'test-EIUIR')
        self.assertIn('EIUIQ', comparison_svg(data))
        self.assertEqual(results, original)
        for field, value in [('units', 'Index 2010=100'), ('frequency', 'Quarterly'),
                             ('seasonal_adjustment', 'Seasonally Adjusted'),
                             ('annual_rate_convention', 'annual rate'),
                             ('calculation', 'yoy_pct'), ('measure_kind', 'source-published calculation'),
                             ('series_id', 'OTHER'), ('provider', 'FRED')]:
            with self.subTest(field=field), self.assertRaises(ResearchError):
                comparison_data([results[0], {**results[1], field: value}])
        script = r'''
const fs=require('node:fs'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8');
const functions=source.slice(source.indexOf('function measureKey('),source.indexOf('function renderComparison('));
const {measureKey,comparisonMismatch}=new Function(functions+';return {measureKey,comparisonMismatch};')();
const results=JSON.parse(process.argv[2]);
for(const [a,b] of [results,[...results].reverse()]){
  const pin={...a,measure_key:measureKey(a)};
  assert.equal(comparisonMismatch(pin,b),null);
  for(const [field,value] of [['units','Index 2010=100'],['frequency','Quarterly'],
      ['seasonal_adjustment','Seasonally Adjusted'],['annual_rate_convention','annual rate'],
      ['calculation','yoy_pct'],['measure_kind','source-published calculation'],
      ['series_id','OTHER'],['provider','FRED']]){
    assert.ok(comparisonMismatch(pin,{...b,[field]:value}),field);
  }
}
'''
        checked = subprocess.run(['node', '-e', script, str(ROOT/'apps/local/app.js'), json.dumps(results)],
                                 capture_output=True, text=True)
        self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_shared_base_across_units_frequencies_and_signed_balances(self):
        monthly=selected('M','Number',[('2024-01-01',10),('2024-02-01',None),('2024-03-01',15),('2024-04-01',20)])
        quarterly=selected('Q','Dollars',[('2024-01-01',200),('2024-04-01',300)],frequency='Quarterly')
        quarterly['concept_group']='Different economic measure'
        original=json.loads(json.dumps([monthly,quarterly]))
        indexed=comparison_data([monthly,quarterly],view='indexed',base_date='2024-01-01')
        self.assertEqual(indexed['rows'][0]['values'],{'M':100,'Q':100})
        self.assertEqual(indexed['rows'][-1]['values'],{'M':200,'Q':150})
        self.assertIsNone(indexed['rows'][1]['values']['M'])
        self.assertIsNone(indexed['rows'][1]['values']['Q'])
        self.assertIn('Mixed units',indexed['native_units'])
        self.assertEqual([monthly,quarterly],original)
        self.assertEqual(indexed['series'][1]['units'],'Dollars')
        signed=selected('S','Dollars',[('2024-01-01',-100),('2024-04-01',-50)])
        with self.assertRaises(ResearchError):
            comparison_data([monthly,signed],view='indexed',base_date='2024-01-01')
        change=comparison_data([monthly,signed],view='base_change',base_date='2024-01-01')
        self.assertEqual(change['rows'][-1]['values'],{'M':100,'S':50})
        self.assertEqual(change['base_date'],'2024-01-01')
        self.assertIn('not a growth rate',change['note'])
        with self.assertRaises(ResearchError):
            comparison_data([monthly,quarterly],view='level')
        with self.assertRaises(ResearchError):
            comparison_data([monthly,quarterly],view='indexed',base_date='2024-02-01')

    def test_m3_browser_pin_guard_accepts_peer_growth_and_blocks_unrelated_growth(self):
        script=r'''
const fs=require('node:fs'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8');
const functions=source.slice(source.indexOf('function measureKey('),source.indexOf('function renderComparison('));
const {measureKey,comparisonMismatch}=new Function(functions+';return {measureKey,comparisonMismatch};')();
const base={series_id:'DGORDER',title:'Durable goods orders',calculation:'mom_pct',label:'Monthly growth',
  units:'percent',frequency:'Monthly',seasonal_adjustment:'Seasonally Adjusted',annual_rate_convention:'not annualized',
  comparison_measure_key:['derived calculation','Census M3 nominal orders and shipments month-over-month percent change']};
const pin={...base,measure_key:measureKey(base)};
assert.equal(comparisonMismatch(pin,{...base,series_id:'NEWORDER'}),null);
assert.match(comparisonMismatch(pin,{...base,series_id:'CPIAUCSL',comparison_measure_key:['derived calculation','mom_pct']}),/measure type/);
assert.match(comparisonMismatch(pin,{...base,series_id:'ANXAVS',calculation:'level',units:'Millions of Dollars',comparison_measure_key:['native level','ANXAVS']}),/output units/);
'''
        checked=subprocess.run(['node','-e',script,str(ROOT/'apps/local/app.js')],capture_output=True,text=True)
        self.assertEqual(checked.returncode,0,checked.stderr)

    def test_m3_monthly_growth_chart_and_incompatible_measures(self):
        ids=('DGORDER','NEWORDER','ANXAVS')
        catalog={item['id']:item for item in indicators()}
        results=[]
        for index,sid in enumerate(ids):
            entry=catalog[sid]
            self.assertTrue(entry['analysis_supported'])
            self.assertIn(FRED_PROFILES[sid]['title'],entry['aliases'])
            result=selected(sid,'percent',[('2019-01-01',1.0+index),('2019-02-01',None),('2019-03-01',2.0+index),('2026-09-01',3.0+index)],frequency='Monthly')
            result.update(provider='FRED',title=entry['name'],calculation='mom_pct',label=entry['calculations'][1]['label'],
                          concept_group=entry['concept_group'],source_agency='U.S. Census Bureau',
                          annual_rate_convention='not annualized')
            results.append(result)
        data=comparison_data(results)
        self.assertEqual(data['title'],'US Durable Goods and Business Capital Investment')
        self.assertEqual(data['units'],'percent')
        self.assertEqual(data['rows'][-1]['observation_date'],'2026-09-01')
        self.assertTrue(all(data['rows'][1]['values'][sid] is None for sid in ids))
        svg=comparison_svg(data)
        self.assertIn(data['title'],svg)
        for sid in ids:self.assertIn(sid,svg)
        self.assertIn('nominal, not inflation-adjusted',data['note'])
        with self.assertRaisesRegex(ResearchError,'measure types'):
            comparison_data([results[0],dict(results[1],calculation='level',units='percent')])
        with self.assertRaisesRegex(ResearchError,'measure types'):
            comparison_data([results[0],dict(results[1],series_id='CPIAUCSL',source_agency='U.S. Bureau of Labor Statistics')])
        with self.assertRaisesRegex(ResearchError,'output units'):
            comparison_data([results[0],dict(results[1],units='Millions of Dollars')])

    def test_m3_comparison_saved_and_reopened_after_restart_offline(self):
        from unittest.mock import patch
        ids=('DGORDER','NEWORDER','ANXAVS')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            app=ResearchApp(root,offline=True)
            try:
                result_ids=[]
                for index,sid in enumerate(ids):
                    result_id=str(index+1)*32
                    folder=root/'exports'/sid
                    folder.mkdir(parents=True)
                    result=selected(sid,'percent',[('2019-01-01',1.0+index),('2020-04-01',2.0+index)],frequency='Monthly')
                    result.update(calculation='mom_pct',concept_group='Census M3 nominal manufacturing orders and shipments',
                                  source_agency='U.S. Census Bureau',annual_rate_convention='not annualized')
                    (folder/'app-selection.json').write_bytes(canonical(result))
                    app.results[result_id]=folder
                    result_ids.append(result_id)
                saved=app.compare({'result_ids':result_ids})
                self.assertIn('recession-band',saved['svg'])
                self.assertTrue((app.comparisons[saved['id']]/'comparison.json').is_file())
            finally:
                app.executor.shutdown()
            reopened_app=ResearchApp(root,offline=True)
            try:
                with patch('socket.socket',side_effect=AssertionError('network forbidden')):
                    listing=reopened_app.catalog()['saved_comparisons']
                    self.assertEqual([item['id'] for item in listing],[saved['id']])
                    reopened=reopened_app.open_comparison({'comparison_id':saved['id']})
                    self.assertEqual(reopened['rows'],saved['rows'])
                    self.assertEqual(reopened['svg'].replace('\r\n','\n'),saved['svg'])
            finally:
                reopened_app.executor.shutdown()

    def test_four_bea_investment_growth_rates_share_native_chart(self):
        ids=('A008RL1Q225SBEA','Y033RL1Q225SBEA','A009RL1Q225SBEA','Y001RL1Q225SBEA')
        catalog={entry['id']:entry for entry in indicators()}
        results=[]
        for index,sid in enumerate(ids):
            entry=catalog[sid]
            self.assertTrue(entry['analysis_supported'])
            self.assertIn('investment growth',entry['name'])
            result=selected(sid,entry['units'],[('2019-01-01',1.0+index),('2019-04-01',None),('2019-07-01',-2.0-index),('2026-04-01',9.0+index)],frequency='Quarterly')
            result.update(provider='FRED',title=FRED_PROFILES[sid]['title'],concept_group=entry['concept_group'],
                          measure_kind='source-published calculation',seasonal_adjustment=entry['seasonal_adjustment'],
                          annual_rate_convention=FRED_PROFILES[sid]['annual_rate_convention'])
            results.append(result)
        data=comparison_data(results)
        self.assertEqual(len(data['series']),4)
        self.assertEqual(data['measure_type'],('source-published calculation',catalog[ids[0]]['concept_group']))
        self.assertTrue(all(data['rows'][1]['values'][sid] is None for sid in ids))
        self.assertEqual(data['rows'][-1]['observation_date'],'2026-04-01')
        svg=comparison_svg(data)
        for sid in ids:self.assertIn(sid,svg)
        with self.assertRaisesRegex(ResearchError,'matching native frequencies'):
            comparison_data([results[0],dict(results[1],frequency='Monthly')])
        with self.assertRaisesRegex(ResearchError,'output units'):
            comparison_data([results[0],dict(results[1],units='Percent')])
        with self.assertRaisesRegex(ResearchError,'measure types'):
            comparison_data([results[0],dict(results[1],measure_kind='native level')])

    def test_browser_guard_accepts_older_saved_debt_service_keys_only(self):
        script = r'''
const fs = require('node:fs');
const assert = require('node:assert/strict');
const source = fs.readFileSync(process.argv[1], 'utf8');
const functionSource = source.slice(source.indexOf('function measureKey('), source.indexOf('function unitKey('));
const measureKey = new Function(functionSource + '; return measureKey;')();
const base = {calculation:'level', measure_kind:'source-published calculation',
  source_agency:'Board of Governors of the Federal Reserve System (US)', units:'Percent',
  frequency:'Quarterly', seasonal_adjustment:'Seasonally Adjusted',
  annual_rate_convention:'not annualized'};
const keys = ['TDSP','MDSP','CDSP'].map(series_id => measureKey({...base,series_id,
  comparison_measure_key:['source-published calculation',series_id]}));
assert.equal(new Set(keys).size, 1);
assert.notEqual(measureKey({...base,series_id:'DRCCLACBS',comparison_measure_key:['source-published calculation','DRCCLACBS']}),keys[0]);
assert.notEqual(measureKey({...base,series_id:'MDSP',units:'Index',comparison_measure_key:['source-published calculation','MDSP']}),keys[0]);
'''
        subprocess.run(['node', '-e', script, str(ROOT/'apps/local/app.js')], check=True, capture_output=True)

    def test_household_debt_service_ratios_chart_and_exports_keep_source_values(self):
        results = []
        for sid, values in (('TDSP', (11.2, 11.4)), ('MDSP', (5.9, 6.0)), ('CDSP', (5.3, 5.4))):
            profile = FRED_PROFILES[sid]
            result = selected(sid, profile['units'], [('2024-01-01', values[0]), ('2024-04-01', values[1])],
                              frequency=profile['frequency'])
            result.update(title=profile['title'], measure_kind=profile['measure_kind'],
                          concept_group=None, label=profile['display_label'],
                          seasonal_adjustment=profile['seasonal_adjustment'],
                          annual_rate_convention=profile['annual_rate_convention'],
                          source_agency=profile['source_agency'],
                          source_url='https://fred.stlouisfed.org/series/'+sid,
                          methodology_url=profile['methodology_url'], vintage='2026-09-22')
            results.append(result)
        data = comparison_data(results)
        self.assertEqual(data['measure_type'], ('source-published calculation', 'Federal Reserve household debt-service ratio'))
        self.assertEqual(data['units'], 'Percent')
        self.assertEqual(data['rows'][1]['values'], {'TDSP': 11.4, 'MDSP': 6.0, 'CDSP': 5.4})
        self.assertIn('no ratios are added', data['note'])
        svg = comparison_svg(data)
        for sid in ('TDSP', 'MDSP', 'CDSP'):
            self.assertIn(sid + ': ' + FRED_PROFILES[sid]['title'], svg)
        self.assertEqual(svg.count('<circle '), 6)
        unrelated = dict(results[2], series_id='DRCCLACBS')
        with self.assertRaisesRegex(ResearchError, 'different measure types or economic concepts'):
            comparison_data([results[0], unrelated])
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)/'comparison'
            export_comparison(data, output)
            with (output/'comparison.csv').open(encoding='utf-8-sig', newline='') as file:
                self.assertEqual(list(csv.reader(file)), [
                    ['Observation date', 'TDSP', 'MDSP', 'CDSP'],
                    ['2024-01-01', '11.2', '5.9', '5.3'],
                    ['2024-04-01', '11.4', '6.0', '5.4']])
            exported = json.loads((output/'comparison.json').read_text(encoding='utf-8'))
            self.assertEqual(exported['rows'], data['rows'])
            self.assertEqual([s['snapshot_id'] for s in exported['series']],
                             ['test-TDSP', 'test-MDSP', 'test-CDSP'])
            workbook = load_workbook(output/'comparison.xlsx', read_only=True, data_only=True)
            self.assertEqual([workbook['Chart data'].cell(5, col).value for col in range(2, 5)],
                             [11.2, 5.9, 5.3])
            meta = workbook['Series metadata']
            headers = [cell.value for cell in meta[1]]
            for row, sid in enumerate(('TDSP', 'MDSP', 'CDSP'), start=2):
                self.assertEqual(meta.cell(row, headers.index('series_id')+1).value, sid)
                self.assertEqual(meta.cell(row, headers.index('snapshot_id')+1).value, 'test-'+sid)
                self.assertEqual(meta.cell(row, headers.index('source_agency')+1).value,
                                 'Board of Governors of the Federal Reserve System (US)')
            workbook.close()

    def test_verified_real_gdp_and_component_levels_share_a_graph(self):
        catalog = {entry['id']: entry for entry in indicators()}
        pair = []
        for sid in ('BEA_GDP', 'BEA_PCE'):
            entry = catalog[sid]
            result = selected(sid, entry['units'], [('2024-01-01', 100), ('2024-04-01', None), ('2024-07-01', 105)], frequency=entry['frequency'])
            result.update(provider=entry['provider'], label=entry['calculations'][0]['label'],
                          concept_group=entry.get('concept_group'), seasonal_adjustment=entry['seasonal_adjustment'],
                          annual_rate_convention='annual rate', vintage=None)
            pair.append(result)
        data = comparison_data(pair)
        self.assertEqual(data['measure_type'], ('native level', 'BEA real chained-2017-dollar NIPA quarterly flow'))
        self.assertEqual(data['rows'][1]['values'], {'BEA_GDP': None, 'BEA_PCE': None})
        self.assertIn('not additive', data['note'])
        self.assertIn('BEA_PCE', comparison_svg(data))

        growth = dict(pair[1], calculation='qoq_pct', label='Quarter-over-quarter growth (%)', units='percent')
        with self.assertRaisesRegex(ResearchError, 'output units'):
            comparison_data([pair[0], growth])
        same_unit_growth = dict(growth, units=pair[0]['units'])
        with self.assertRaisesRegex(ResearchError, 'measure types'):
            comparison_data([pair[0], same_unit_growth])
        wrong_basis = dict(pair[1], seasonal_adjustment='Not Seasonally Adjusted')
        with self.assertRaisesRegex(ResearchError, 'measure types'):
            comparison_data([pair[0], wrong_basis])

    def test_reviewed_quarterly_growth_shares_scale_without_changing_values_or_provenance(self):
        from econ_research.bea import selected_profile

        gdp = selected('GDPC1', 'percent at annual rate',
                       [('2025-01-01', None), ('2025-04-01', 2.1234)], frequency='Quarterly')
        gdp.update(provider=None, calculation='qoq_annualized_pct',
                   seasonal_adjustment='Seasonally Adjusted Annual Rate',
                   annual_rate_convention='annual rate',  # Legacy displayed metadata.
                   comparison_measure_key=['derived calculation', 'qoq_annualized_pct'],
                   vintage='2025-12-31')
        published = []
        for sid in ('BEA_CORE_PCE_INFLATION', 'BEA_GDP_GROWTH', 'BEA_PCE_INFLATION', 'BEA_GDP_PRICE_GROWTH'):
            profile = selected_profile(sid, 'Q')
            rate = selected(sid, profile['units'], [('2025-01-01', 2.8), ('2025-04-01', 2.1)], frequency='Quarterly')
            rate.update({key: profile[key] for key in ('measure_kind', 'seasonal_adjustment', 'annual_rate_convention')})
            rate.update(provider='BEA', label='Source-published calculation',
                        comparison_measure_key=['source-published calculation', sid])
            published.append(rate)
        core = published[0]
        annual_profile = dict(frequency='Annual', units='Percent change from preceding year',
                              annual_rate_convention='annual observation; not annualized',
                              seasonal_adjustment='Not applicable (annual)')
        invalid = [
            [gdp, dict(core, **annual_profile)],
            [gdp, dict(core, frequency='Monthly')],
            [gdp, dict(core, seasonal_adjustment='Not Seasonally Adjusted')],
            [gdp, dict(core, annual_rate_convention='not annualized')],
            [gdp, dict(core, calculation='qoq_annualized_pct')],
            [gdp, dict(core, measure_kind='native level')],
            [gdp, dict(core, provider='FRED/ALFRED')],
            [gdp, dict(core, series_id='BEA_PCE_CONTRIB', units='Percentage points at annual rate')],
            [gdp, dict(core, series_id='UNREVIEWED', comparison_measure_key=list(QUARTERLY_GROWTH_KEY))],
            [dict(gdp, calculation='qoq_pct', units='percent'), core],
            [dict(gdp, calculation='yoy_pct', units='percent'), core],
            [dict(gdp, calculation='level', units='Billions of Chained 2017 Dollars'), core],
        ]
        pairs = [[gdp, rate] for rate in published] + [
            [dict(gdp, annual_rate_convention='annualized quarterly growth'), core], published]
        before = canonical(pairs)
        for results in pairs:
            for order in (results, results[::-1]):
                data = comparison_data(order)
                self.assertEqual(data['units'], 'Percent at annual rate')
                self.assertEqual(data['measure_type'], QUARTERLY_GROWTH_KEY)
                self.assertIn('No rate is recalculated or annualized again', data['note'])
        data = comparison_data([gdp, core])
        self.assertEqual(data['overlap_dates'], 1)
        self.assertEqual(data['rows'][0]['values'], {'GDPC1': None, core['series_id']: 2.8})
        self.assertEqual(data['rows'][1]['values'], {'GDPC1': 2.1234, core['series_id']: 2.1})
        self.assertEqual([series['snapshot_id'] for series in data['series']],
                         [gdp['details']['snapshot_id'], core['details']['snapshot_id']])
        self.assertEqual([series['vintage'] for series in data['series']], ['2025-12-31', None])
        self.assertEqual(canonical(pairs), before)
        for first, second in invalid:
            with self.subTest(first=first['series_id'], second=second['series_id']), self.assertRaises(ResearchError):
                comparison_data([first, second])

        script = r'''
const fs=require('node:fs'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8');
const functions=source.slice(source.indexOf('function measureKey('),source.indexOf('function renderComparison('));
const {measureKey,comparisonMismatch}=new Function(functions+';return {measureKey,comparisonMismatch};')();
const {valid,invalid}=JSON.parse(fs.readFileSync(0,'utf8'));
for(const [inputs,expected] of [[valid,null],[invalid,'rejected']]){
  for(const pair of inputs)for(const [a,b] of [pair,[...pair].reverse()]){
    const mismatch=comparisonMismatch({...a,measure_key:measureKey(a)},b);
    assert.equal(mismatch&&'rejected',expected,mismatch);
  }
}
'''
        checked = subprocess.run(['node', '-e', script, str(ROOT/'apps/local/app.js')],
                                 input=json.dumps(dict(valid=[pair[:2] for pair in pairs], invalid=invalid)),
                                 capture_output=True, text=True)
        self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_same_units_outer_dates_and_missing_values(self):
        first = selected('ONE','Percent',[('2024-01-01',4.1),('2024-02-01',None),('2024-03-01',4.3)])
        second = selected('TWO','Percent',[('2024-02-01',3.2),('2024-03-01',3.4)])
        data = comparison_data([first,second])
        self.assertEqual([r['observation_date'] for r in data['rows']],['2024-01-01','2024-02-01','2024-03-01'])
        self.assertEqual(data['rows'][0]['values'],{'ONE':4.1,'TWO':None})
        self.assertEqual(data['rows'][1]['values'],{'ONE':None,'TWO':3.2})
        self.assertEqual([s['snapshot_id'] for s in data['series']],['test-ONE','test-TWO'])

    def test_other_series_dates_do_not_break_a_line(self):
        data = comparison_data([selected('ONE','Percent',[('2024-01-01',4.1),('2024-03-01',4.3)]),
                                selected('TWO','Percent',[('2024-02-01',3.2)])])
        self.assertEqual(comparison_svg(data).count('fill="none" stroke="#245a92"'),2)

    def test_mismatched_units_and_duplicate_indicator_rejected(self):
        first = selected('ONE','Percent',[('2024-01-01',4.1)])
        with self.assertRaisesRegex(ResearchError,'output units'):
            comparison_data([first,selected('TWO','Index',[('2024-01-01',100)])])
        with self.assertRaisesRegex(ResearchError,'once'):
            comparison_data([first,first])

    def test_displayed_measure_type_blocks_percent_label_shortcuts(self):
        rate=selected('RATE','Percent',[('2024-01-01',4.1)])
        other=selected('OTHER','Percent',[('2024-01-01',5.0)])
        other['concept_group']='Different rate concept'
        with self.assertRaisesRegex(ResearchError,'measure types'):
            comparison_data([rate,other])
        growth=selected('GROWTH','Percent',[('2024-01-01',2.0)])
        growth.update(calculation='yoy_pct',label='Year-over-year growth')
        with self.assertRaisesRegex(ResearchError,'measure types'):
            comparison_data([rate,growth])
        growth['units']='percent'
        with self.assertRaisesRegex(ResearchError,'measure types'):
            comparison_data([rate,growth])
        growth['units']='Percent'
        other_growth=selected('OTHER','Percent',[('2024-01-01',3.0)])
        other_growth.update(calculation='qoq_pct',label='Quarter-over-quarter growth')
        with self.assertRaisesRegex(ResearchError,'measure types'):
            comparison_data([growth,other_growth])
        other_growth['calculation']='yoy_pct'
        self.assertEqual(comparison_data([growth,other_growth])['measure_type'],('derived calculation','yoy_pct'))

    def test_missing_statuses_and_chart_gap(self):
        first=selected('ONE','Percent',[('2024-01-01',1),('2024-03-01',3)])
        second=selected('TWO','Percent',[('2024-01-01',2),('2024-03-01',4)])
        data=comparison_data([first,second])
        self.assertEqual([r['observation_date'] for r in data['rows']],['2024-01-01','2024-02-01','2024-03-01'])
        self.assertEqual(data['rows'][1]['statuses']['ONE'],'no observation on this date')
        self.assertEqual(comparison_svg(data).count('fill="none" stroke="#245a92"'),2)

    def test_combined_csv_and_excel_keep_dates_values_and_provenance(self):
        data = comparison_data([selected('ONE','Percent',[('2024-01-01',4.1),('2024-02-01',None)]),
                                selected('TWO','Percent',[('2024-02-01',3.2)],frequency='Weekly')])
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)/'comparison'
            export_comparison(data,output)
            with (output/'comparison.csv').open(encoding='utf-8-sig',newline='') as file:
                self.assertEqual(list(csv.reader(file)),[['Observation date','ONE','TWO'],['2024-01-01','4.1',''],['2024-02-01','','3.2']])
            workbook = load_workbook(output/'comparison.xlsx',read_only=True,data_only=True)
            self.assertEqual(workbook.sheetnames,['Chart data','Series metadata'])
            chart = workbook['Chart data']
            self.assertEqual([chart.cell(4,i).value for i in range(1,4)],['Observation date','ONE','TWO'])
            self.assertEqual(chart.cell(5,1).value.date(),date(2024,1,1))
            self.assertEqual(chart.cell(5,2).value,4.1)
            self.assertIsNone(chart.cell(5,3).value)
            self.assertEqual(chart.cell(6,3).value,3.2)
            self.assertEqual(workbook['Series metadata'].cell(3,6).value,'Weekly')
            workbook.close()

    def test_app_only_compares_its_completed_result_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = ResearchApp(root,offline=True)
            try:
                with self.assertRaisesRegex(ResearchError,'unavailable'):
                    app.compare({'result_ids':['a'*32,'b'*32]})
                for index, sid in enumerate(('ONE','TWO')):
                    result_id = str(index+1)*32
                    folder = root/'exports'/sid
                    folder.mkdir(parents=True)
                    (folder/'app-selection.json').write_bytes(canonical(selected(sid,'Percent',[('2024-01-01',index+1)])))
                    app.results[result_id] = folder
                result = app.compare({'result_ids':['1'*32,'2'*32]})
                self.assertEqual(len(result['series']),2)
                self.assertTrue((app.comparisons[result['id']]/'comparison.xlsx').is_file())
            finally:
                app.executor.shutdown()


if __name__ == '__main__':
    unittest.main()
