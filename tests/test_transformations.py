"""Independent arithmetic, calendar, history, provenance and offline export tests.

Fixtures are synthetic. Published BEA/BLS numbers below are methodology examples, not live runs.
"""
import contextlib
import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal, localcontext
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.fred import ResearchError, canonical, digest
from econ_research.native import PROFILES
from econ_research.normalize import normalize
from econ_research.outputs import chart_svg
from econ_research.pipeline import main, retrieve_transformed
from econ_research.storage import replay, save_snapshot
from econ_research.transformations import (VERSION,calculate,definitions,derive,history_start,make_analysis_payload,
                                          period_dates,select_transformations,shift_period,chart_rows)
from test_fred_series import synthetic, rewrite


def source(sid='GDPC1',values=None):
    profile=PROFILES[sid]
    freq=profile['frequency_short']
    values=values or (['100','105','106','107','110'] if freq=='Q' else ['100']*12+['110'])
    dates=[shift_period('2020-01-01',freq,i) for i in range(len(values))]
    vintages=['2022-02-01','2022-03-01']
    metadata={v:dict(id=sid,observation_start=dates[0],observation_end=dates[-1],
        units='Percent' if sid=='UNRATE' else 'Index 1982-1984=100' if sid=='CPIAUCSL' else 'Billions of Chained 2017 Dollars',
        seasonal_adjustment=profile['seasonal_adjustment'],annual_rate_convention=profile['annual_rate_convention'],
        metadata_response_sha256='a'*64,source_url=f'https://fred.stlouisfed.org/series/{sid}') for v in vintages}
    rows=[]
    for v in vintages:
        for day,value in zip(dates,values):
            rows.append(dict(series_id=sid,vintage_date=v,observation_date=day,original_value=value,
                value=None if value=='.' else float(value),units=metadata[v]['units'],frequency=profile['frequency'],
                seasonal_adjustment=profile['seasonal_adjustment'],annual_rate_convention=profile['annual_rate_convention'],
                response_sha256=('b' if v==vintages[0] else 'c')*64,retrieved_at='2026-09-11T00:00:00+00:00'))
    return dict(series_id=sid,observations=rows,metadata=metadata,selected_vintages=vintages,
                query=dict(start=dates[0],end=dates[-1]))


def analysis(src,start=None,end=None,selected=None):
    return dict(version=VERSION,output_start=start or src['query']['start'],output_end=end or src['query']['end'],
                transformations=selected or list(definitions(src['series_id'])))


class TransformationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def test_m3_monthly_growth_uses_original_nominal_levels_and_exact_lag(self):
        for sid in ('DGORDER','NEWORDER','ANXAVS'):
            src=source(sid,['100','110','.','132'])
            for meta in src['metadata'].values():meta['units']='Millions of Dollars'
            for row in src['observations']:row['units']='Millions of Dollars'
            self.assertEqual(history_start(sid,'2020-02-01',['mom_pct']),'2020-01-01')
            rows=derive(src,analysis(src))
            by={row['observation_date']:row for row in rows if row['vintage_date']==src['selected_vintages'][0]}
            self.assertEqual(by['2020-02-01']['value'],10)
            self.assertEqual(by['2020-02-01']['current_original_value'],'110')
            self.assertEqual(by['2020-02-01']['lag_original_value'],'100')
            self.assertEqual(by['2020-03-01']['status'],'missing_current_value')
            self.assertEqual(by['2020-04-01']['status'],'missing_lag_value')
            self.assertIsNone(by['2020-04-01']['value'])
            calculated,status=calculate('88039','87633',definitions(sid)['mom_pct'])
            self.assertEqual(status,'ok')
            self.assertLess(abs(Decimal(calculated)-Decimal(100)*(Decimal(88039)/Decimal(87633)-1)),Decimal('0.00000000000000000001'))

    def test_independent_gdp_growth_examples(self):
        s=source()
        r=derive(s,analysis(s))
        by={(x['observation_date'],x['transformation']):x for x in r}
        self.assertEqual(by['2020-04-01','qoq_pct']['value'],5)
        # Hand expansion: 1.05^4 = 1.21550625, not 1 + 4*0.05.
        self.assertEqual(by['2020-04-01','qoq_annualized_pct']['value'],21.550625)
        self.assertEqual(by['2021-01-01','yoy_pct']['value'],10)
        self.assertEqual(by['2020-01-01','yoy_pct']['status'],'insufficient_history')

    def test_official_bea_method_example(self):
        for name,rounded in [('qoq_pct',Decimal('1.0')),('qoq_annualized_pct',Decimal('4.0'))]:
            value,status=calculate('10597.1','10493.1',definitions('GDPC1')[name])
            self.assertEqual(Decimal(value).quantize(Decimal('.1')),rounded)
            self.assertEqual(status,'ok')

    def test_official_bls_method_examples(self):
        # The published examples use NSA inputs; the same ratio formula is applied to SA CPIAUCSL in this project.
        for name,a,b,rounded in [('mom_pct','278.802','277.948',Decimal('.3')),('yoy_pct','296.797','278.802',Decimal('6.5'))]:
            value,status=calculate(a,b,definitions('CPIAUCSL')[name])
            self.assertEqual(Decimal(value).quantize(Decimal('.1')),rounded)
            self.assertEqual(status,'ok')

    def test_cpi_monthly_and_exact_same_month_yoy(self):
        s=source('CPIAUCSL',['100','102']+['100']*10+['110'])
        rows=derive(s,analysis(s))
        self.assertEqual(next(r for r in rows if r['observation_date']=='2020-02-01' and r['transformation']=='mom_pct')['value'],2)
        yoy=next(r for r in rows if r['observation_date']=='2021-01-01' and r['transformation']=='yoy_pct')
        self.assertEqual(yoy['value'],10)
        self.assertEqual(yoy['lag_input_date'],'2020-01-01')
        self.assertIn('seasonally adjusted CPI',yoy['label'])

    def test_percentage_point_changes_not_percent_growth(self):
        s=source('UNRATE',['5','5.5']+['5']*10+['4'])
        r=derive(s,analysis(s))
        self.assertEqual(next(x for x in r if x['observation_date']=='2020-02-01' and x['transformation']=='mom_pp')['value'],.5)
        self.assertEqual(next(x for x in r if x['observation_date']=='2021-01-01' and x['transformation']=='yoy_pp')['value'],-1)
        self.assertTrue(all(x['units']=='percentage points' for x in r))
        self.assertEqual(calculate('0','0',definitions('UNRATE')['mom_pp']),('0','ok'))

    def test_calendar_year_rollover_leap_year_and_quarters(self):
        self.assertEqual(shift_period('2024-03-01','M',-1),'2024-02-01')
        self.assertEqual(shift_period('2024-01-01','M',-12),'2023-01-01')
        self.assertEqual(shift_period('2024-01-01','Q',-1),'2023-10-01')
        self.assertEqual(shift_period('2024-01-01','Q',-4),'2023-01-01')
        with self.assertRaises(ResearchError): shift_period('2024-02-29','M',-1)

    def test_history_planning_for_selected_methods(self):
        for sid,selection,expected in [('GDPC1',['qoq_pct'],'2018-10-01'),('GDPC1',['yoy_pct'],'2018-01-01'),
            ('CPIAUCSL',['mom_pct'],'2018-12-01'),('CPIAUCSL',['mom_pct','yoy_pct'],'2018-01-01'),
            ('UNRATE',['yoy_pp'],'2018-01-01')]:
            self.assertEqual(history_start(sid,'2019-01-01',selection),expected)

    def test_absent_period_is_missing_not_previous_available_row(self):
        s=source('CPIAUCSL')
        s['observations']=[r for r in s['observations'] if r['observation_date']!='2020-02-01']
        rows=derive(s,analysis(s))
        feb=next(r for r in rows if r['observation_date']=='2020-02-01')
        mar=next(r for r in rows if r['observation_date']=='2020-03-01' and r['transformation']=='mom_pct')
        self.assertEqual(feb['status'],'missing_current_period')
        self.assertIsNone(feb['value'])
        self.assertEqual(mar['status'],'missing_lag_period')
        self.assertIsNone(mar['value'])
        # YoY is an endpoint comparison: February is not an input to January/January.
        self.assertEqual(next(r for r in rows if r['observation_date']=='2021-01-01' and r['transformation']=='yoy_pct')['value'],10)

    def test_missing_values_propagate_to_required_endpoints(self):
        s=source('CPIAUCSL',['100','.']+['100']*11+['110'])
        r=derive(s,analysis(s))
        for day,name,status in [('2020-02-01','mom_pct','missing_current_value'),('2020-03-01','mom_pct','missing_lag_value'),
                                ('2021-02-01','yoy_pct','missing_lag_value')]:
            row=next(x for x in r if x['observation_date']==day and x['transformation']==name)
            self.assertIsNone(row['value'])
            self.assertEqual(row['status'],status)

    def test_invalid_denominators_and_nonfinite_inputs(self):
        for name in definitions('GDPC1'):
            spec=definitions('GDPC1')[name]
            for lag in ('0','-5'):
                self.assertEqual(calculate('100',lag,spec),(None,'invalid_denominator'))
            for bad in ('NaN','Infinity','bad'):
                self.assertEqual(calculate(bad,'100',spec),(None,'invalid_input'))

    def test_vintage_isolation_never_substitutes_other_vintage(self):
        s=source()
        latest=s['selected_vintages'][-1]
        for row in s['observations']:
            if row['vintage_date']==latest and row['observation_date']=='2020-04-01': row.update(original_value='110',value=110)
        rows=derive(s,analysis(s))
        self.assertEqual([r['value'] for r in rows if r['observation_date']=='2020-04-01' and r['transformation']=='qoq_pct'],[5,10])
        s['observations']=[r for r in s['observations'] if not (r['vintage_date']==latest and r['observation_date']=='2020-01-01')]
        rows=derive(s,analysis(s))
        row=next(r for r in rows if r['vintage_date']==latest and r['observation_date']=='2020-04-01' and r['transformation']=='qoq_pct')
        self.assertEqual(row['status'],'missing_lag_period')
        self.assertIsNone(row['value'])

    def test_source_input_unchanged_and_provenance_complete(self):
        s=source()
        before=copy.deepcopy(s)
        rows=derive(s,analysis(s))
        self.assertEqual(s,before)
        row=next(r for r in rows if r['observation_date']=='2020-04-01')
        self.assertEqual(row['current_original_value'],'105')
        self.assertEqual(row['lag_original_value'],'100')
        self.assertEqual(row['current_response_sha256'],row['lag_response_sha256'])
        self.assertEqual(row['transformation_version'],VERSION)
        self.assertIn('formula',row)

    def test_duplicate_series_or_vintage_contamination_fails(self):
        for variant in ('duplicate','series','vintage'):
            s=source()
            if variant=='duplicate': s['observations'].append(copy.deepcopy(s['observations'][0]))
            else: s['observations'][0]['series_id' if variant=='series' else 'vintage_date']='BAD'
            with self.subTest(variant=variant),self.assertRaises(ResearchError): derive(s,analysis(s))

    def test_definition_mismatch_produces_missing(self):
        s=source()
        s['observations'][0]['units']='Other dollar base'
        row=next(r for r in derive(s,analysis(s)) if r['observation_date']=='2020-04-01')
        self.assertEqual(row['status'],'input_definition_mismatch')
        self.assertIsNone(row['value'])

    def test_decimal_context_does_not_change_results(self):
        spec=definitions('CPIAUCSL')['mom_pct']
        expected=calculate('102','99',spec)
        with localcontext() as ctx:
            ctx.prec=6
            self.assertEqual(calculate('102','99',spec),expected)

    def test_selection_requires_explicit_supported_methods(self):
        self.assertEqual(select_transformations('GDPC1','all'),['qoq_pct','qoq_annualized_pct','yoy_pct'])
        for selection in ('','mom_pp','qoq_pct,qoq_pct'):
            with self.assertRaises(ResearchError): select_transformations('GDPC1',selection)

    def test_live_planner_requests_history_and_keeps_output_range(self):
        payload=synthetic(self.root)
        class Client: series_id='UNRATE'
        query=dict(start='2022-02-01',end='2022-05-01',as_of='2023-12-01',selection='previous,latest')
        with patch('econ_research.pipeline.retrieve',return_value=payload) as fetch:
            planned=retrieve_transformed(Client(),query,'all')
            self.assertEqual(fetch.call_args.args[1]['start'],'2021-02-01')
        self.assertEqual(planned['analysis']['output_start'],'2022-02-01')
        self.assertEqual(planned['analysis']['output_end'],'2022-05-01')

    def test_analysis_missing_raw_periods_without_weakening_native_mode(self):
        p=synthetic(self.root)
        for g in p['vintages'].values():
            def edit(o):
                o['observations'].pop(1)
                o['count']-=1
                o['observations'][1]['value']='4.3'
            rewrite(g['observations'][0],edit)
        with self.assertRaises(ResearchError): normalize(p)
        a=make_analysis_payload(p,'2022-01-01','2022-05-01',['mom_pp'])
        data=normalize(a)
        self.assertTrue(any(r['status']=='missing_current_period' for r in data['derived_observations']))
        self.assertTrue(any(r['status']=='missing_lag_period' for r in data['derived_observations']))

    def test_saved_analysis_replay_version_and_hash(self):
        p=synthetic(self.root)
        a=make_analysis_payload(p,'2022-02-01','2022-05-01',['mom_pp','yoy_pp'])
        path,data=save_snapshot(a,self.root/'snapshots')
        with patch('socket.socket',side_effect=AssertionError('network forbidden')):
            self.assertEqual(replay(path)[2],data)
        altered=copy.deepcopy(a)
        altered['analysis']['version']='99'
        with self.assertRaises(ResearchError): normalize(altered)
        altered=copy.deepcopy(a)
        altered['analysis']['definitions']['mom_pp']['units']='percent'
        with self.assertRaisesRegex(ResearchError,'definition'): normalize(altered)
        obj=json.loads(path.read_bytes());obj['payload']['analysis']['preview']='level'
        path.write_bytes(canonical(obj))
        with self.assertRaisesRegex(ResearchError,'hash'): replay(path)

    def test_output_range_does_not_include_warmup(self):
        p=synthetic(self.root)
        a=make_analysis_payload(p,'2022-04-01','2022-05-01',['mom_pp'])
        data=normalize(a)
        self.assertEqual(data['query']['start'],'2022-04-01')
        self.assertEqual(data['source_query']['start'],'2022-01-01')
        self.assertEqual(len(data['observations']),4)
        self.assertEqual(len(data['source_observations']),10)
        self.assertTrue(all(r['observation_date']>='2022-04-01' for r in data['derived_observations']))

    def test_offline_derive_never_fetches_insufficient_history(self):
        path,_=save_snapshot(synthetic(self.root),self.root/'snapshots')
        with patch('econ_research.pipeline.retrieve',side_effect=AssertionError('must not fetch')),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['derive',str(path),'--transformations','all','--output',str(self.root/'derived'),
                                  '--data-dir',str(self.root/'store'),'--csv-only']),0)
        data=json.loads((self.root/'derived/normalized.json').read_bytes())
        self.assertTrue(any(r['status']=='insufficient_history' for r in data['derived_observations']))
        self.assertTrue(all(r['value'] is None for r in data['derived_observations'] if r['transformation']=='yoy_pp'))
        self.assertIn('No computable values',(self.root/'derived/preview-yoy_pp.svg').read_text())

    def test_transformation_workbook_replay_and_precise_labels(self):
        from econ_research.workbook_verify import verify_series_export
        a=make_analysis_payload(synthetic(self.root),'2022-02-01','2022-05-01',['mom_pp','yoy_pp'])
        path,_=save_snapshot(a,self.root/'snapshots')
        with contextlib.redirect_stdout(io.StringIO()):
            for name in ('original','replay'):
                self.assertEqual(main(['replay',str(path),'--output',str(self.root/name)]),0)
        result=verify_series_export(self.root/'replay',self.root/'original')
        self.assertEqual(result['sheets_checked'],7)
        self.assertEqual(result['derived_replay_bytes'],'PASS')

if __name__=='__main__': unittest.main()
