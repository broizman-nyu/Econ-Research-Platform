"""Reviewed consumer group mappings and compatible native comparisons."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from test_fred_coverage import fixture
from test_fred_series import rewrite
from econ_research.catalog import indicators
from econ_research.comparison import comparison_data
from econ_research.consumer_exhibits import PROFILES, RECORDS
from econ_research.fred import ResearchError
from econ_research.native import normalize_native
from econ_research.storage import save_snapshot, replay
from econ_research.transformations import definitions


def selection(sid, values):
    profile = PROFILES[sid]
    return dict(series_id=sid, title=profile['title'], provider='FRED', calculation='level',
                concept_group=profile['concept_group'], measure_kind='native level',
                units=profile['units'], frequency=profile['frequency'],
                seasonal_adjustment=profile['seasonal_adjustment'],
                annual_rate_convention=profile['annual_rate_convention'],
                source_agency=profile['source_agency'],
                source_url='https://fred.stlouisfed.org/series/'+sid,
                details={'snapshot_id':'fixture-'+sid},
                rows=[dict(observation_date=day,value=value) for day,value in values],
                **{key:profile.get(key) for key in ('population','group_scheme','group_label','group_reference')})


class ConsumerExhibitTests(unittest.TestCase):
    def test_reviewed_ids_metadata_and_catalog_are_unique(self):
        self.assertEqual(len(RECORDS),len({r['id'] for r in RECORDS}))
        self.assertEqual(len(PROFILES),len(set(PROFILES)))
        catalog={r['id']:r for r in indicators()}
        registry={r['identifier']:r for r in json.loads((ROOT/'metadata/SERIES_REGISTRY.json').read_bytes())['records']}
        self.assertEqual(len(registry),len(json.loads((ROOT/'metadata/SERIES_REGISTRY.json').read_bytes())['records']))
        for sid,profile in PROFILES.items():
            self.assertTrue(catalog[sid]['analysis_supported'])
            self.assertEqual(catalog[sid]['units'],profile['units'])
            self.assertEqual(registry[sid]['title'],profile['title'])
            self.assertEqual(registry[sid]['seasonal_adjustment'],profile['seasonal_adjustment'].lower())
        self.assertEqual(PROFILES['LEU0252881500Q']['group_label'],'50th percentile')
        self.assertEqual(PROFILES['UNRATENSA']['seasonal_adjustment'],'Not Seasonally Adjusted')
        self.assertEqual(PROFILES['LNU01332183']['seasonal_adjustment'],'Not Seasonally Adjusted')

    def test_offline_replay_and_reject_mismatched_source_metadata(self):
        for sid in ('LNU01332183','LEU0252911200Q','WFRBLB50107','PCEPI'):
            with self.subTest(sid=sid), tempfile.TemporaryDirectory() as temp:
                payload=fixture(Path(temp),sid)
                with patch('socket.socket',side_effect=AssertionError('network forbidden')):
                    path,normalized=save_snapshot(payload,Path(temp)/'snapshots')
                    self.assertEqual(replay(path)[2],normalized)
                self.assertEqual(normalized['metadata'][normalized['selected_vintages'][0]]['title'],PROFILES[sid]['title'])
                group=next(iter(payload['vintages'].values()))
                rewrite(group['metadata'],lambda data:data['seriess'][0].update(units='Wrong units'))
                with self.assertRaisesRegex(ResearchError,'units'):
                    normalize_native(payload)

    def test_earnings_quarterly_index_and_growth_keep_native_values(self):
        ids=('LEU0252911200Q','LEU0252911300Q','LEU0252881500Q','LEU0252911400Q','LEU0252911500Q')
        series=[selection(sid,[('2023-01-01',100+i*50),('2024-01-01',110+i*55)]) for i,sid in enumerate(ids)]
        indexed=comparison_data(series,view='indexed',base_date='2023-01-01')
        self.assertEqual(indexed['rows'][0]['values'][ids[0]],100)
        self.assertEqual(indexed['native_rows'][-1]['values'][ids[-1]],330)
        growth=comparison_data(series,view='yoy_pct')
        self.assertEqual(growth['rows'][-1]['values'][ids[0]],10)
        self.assertEqual(growth['rows'][-1]['values'][ids[-1]],10)

    def test_dfa_groups_and_unrelated_population_guard(self):
        ids=('WFRBLB50107','WFRBLN40080','WFRBLN09053','WFRBLT01026')
        selected=[selection(sid,[('2024-01-01',100+i)]) for i,sid in enumerate(ids)]
        data=comparison_data(selected)
        self.assertEqual(data['overlap_dates'],1)
        self.assertIn('modeled household wealth ranks',data['note'])
        incompatible=selection('LEU0252911200Q',[('2024-01-01',100)])
        with self.assertRaises(ResearchError):comparison_data([selected[0],incompatible])
        with self.assertRaises(ResearchError):comparison_data([selected[0],selection('WFRBLB50081',[('2024-01-01',100)])])
        assets=selection('WFRBLB50081',[('2024-01-01',200)])
        real_estate=selection('WFRBLB50083',[('2024-01-01',90)])
        composition=comparison_data([assets,real_estate])
        self.assertEqual(composition['rows'][0]['values']['WFRBLB50083'],90)

    def test_adjusted_age_groups_accept_only_verified_aggregate(self):
        age=selection('LNS14000012',[('2024-01-01',12.3)])
        total=dict(age,series_id='UNRATE',concept_group='Unemployment rate provider variants',
                   group_scheme=None,group_label=None,population=None,group_reference=None)
        self.assertEqual(comparison_data([age,total])['series'][1]['group_label'],'all persons')
        wrong=dict(total,seasonal_adjustment='Not Seasonally Adjusted')
        with self.assertRaises(ResearchError):comparison_data([age,wrong])

    def test_added_cps_age_rates_retrieve_replay_and_compare(self):
        groups={'LNS14000089':'ages 25-34','LNS14000091':'ages 35-44',
                'LNS14000093':'ages 45-54','LNS14024230':'ages 55 and older'}
        selected=[]
        for sid,label in groups.items():
            with self.subTest(sid=sid),tempfile.TemporaryDirectory() as temp:
                profile=PROFILES[sid]
                self.assertEqual((profile['group_label'],profile['group_scheme']),
                                 (label,'CPS age group'))
                self.assertEqual((profile['units'],profile['frequency'],profile['seasonal_adjustment']),
                                 ('Percent','Monthly','Seasonally Adjusted'))
                self.assertEqual(next(r for r in RECORDS if r['id']==sid)['observation_start'],'1948-01-01')
                payload=fixture(Path(temp),sid)
                with patch('socket.socket',side_effect=AssertionError('network forbidden')):
                    path,normalized=save_snapshot(payload,Path(temp)/'snapshots')
                    self.assertEqual(replay(path)[2],normalized)
                self.assertEqual(normalized['metadata'][normalized['selected_vintages'][0]]['group_label'],label)
                selected.append(selection(sid,[('2024-01-01',3.0),('2024-02-01',3.1)]))
                group=next(iter(payload['vintages'].values()))
                rewrite(group['metadata'],lambda data:data['seriess'][0].update(seasonal_adjustment='Not Seasonally Adjusted'))
                with self.assertRaisesRegex(ResearchError,'adjustment metadata mismatch'):
                    normalize_native(payload)
        compared=comparison_data(selected)
        self.assertEqual(compared['overlap_dates'],2)
        self.assertEqual([s['group_label'] for s in compared['series']],list(groups.values()))
        self.assertEqual(compared['rows'][0]['values'],{sid:3.0 for sid in groups})
        ui=(ROOT/'apps/local/app.js').read_text(encoding='utf-8')
        self.assertTrue(all("'"+sid+"'" in ui.split('const ageIds=',1)[1].split(';',1)[0] for sid in groups))
        aggregate=dict(selected[0],series_id='UNRATE',concept_group='Unemployment rate provider variants',
                       group_scheme=None,group_label=None,population=None,group_reference=None)
        self.assertEqual(comparison_data([selected[0],aggregate])['series'][1]['group_label'],'all persons')

    def test_price_and_real_pce_growth_are_explicit(self):
        for sid in ('PCEPI','PCEPILFE','PCEC96'):
            spec=definitions(sid)['yoy_pct']
            self.assertEqual(spec['lag_periods'],12)
            self.assertEqual(spec['operation'],'percent_change')
            self.assertEqual(spec['units'],'percent')


if __name__=='__main__':unittest.main()
