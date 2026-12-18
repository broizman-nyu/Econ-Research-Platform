"""Frequency contracts using sanitized, frozen official metadata as fixture inputs."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from econ_research import bea
from econ_research.storage import save_snapshot,replay
from econ_research.fred import ResearchError
from test_bea import envelope

ROOT=Path(__file__).resolve().parents[1]


def fixture(sid,freq):
    evidence=json.loads((ROOT/'tests/fixtures/bea_frequency_discovery.json').read_bytes())
    p=bea.selected_profile(sid,freq);table=p.get('table_name','T10106')
    result=deepcopy(bea.decode(evidence['data'][table]))
    result['Data']=[r for r in result['Data'] if (len(r['TimePeriod'])==4 if freq=='A' else freq in r['TimePeriod'])]
    return dict(schema_version=6,provider='BEA',series_id=sid,evidence_kind='synthetic fixture',created_at='2026-11-25T12:00:00+00:00',
                query=dict(start='2025-01-01',end='2025-12-31',as_of=None),profile=deepcopy(bea.PROFILES[sid]),native_frequency=freq,native_frequency_version=2,
                metadata_responses=dict(tables=evidence['tables'],parameters=envelope({'Parameter':[{'ParameterName':n} for n in ['Frequency','TableName','Year','ShowMillions']]},dict(Method='GetParameterList',DatasetName='NIPA'))),
                response=envelope(result,bea.data_parameters('2025-01-01','2025-12-31',sid,freq)))


class BEAFrequencyTests(unittest.TestCase):
    def test_verified_rows_frequencies_units_and_replay(self):
        cases={'BEA_GDP':'A191RX','BEA_GDP_GROWTH':'A191RL','BEA_PCE_PRICE_QUARTERLY':'DPCERG','BEA_CORE_PCE_PRICE_QUARTERLY':'DPCCRG','BEA_PCE_INFLATION':'DPCERV','BEA_CORE_PCE_INFLATION':'DPCCRV','BEA_GDP_PRICE_GROWTH':'A191RV'}
        for sid,code in cases.items():
            for freq in ('Q','A'):
                with self.subTest(sid=sid,freq=freq):
                    p=fixture(sid,freq);data=bea.normalize(p)
                    self.assertEqual(data['metadata']['snapshot']['series_code'],code)
                    self.assertEqual(len(data['observations']),4 if freq=='Q' else 1)
                    if freq=='A':
                        self.assertEqual(data['metadata']['snapshot']['annual_rate_convention'],'annual observation; not annualized')
                        self.assertEqual(data['observations'][0]['period'],'2025')
                    with tempfile.TemporaryDirectory() as tmp:
                        path,saved=save_snapshot(p,Path(tmp));self.assertEqual(saved,replay(path)[2])

    def test_monthly_selection_prefers_equivalent_native_quarterly_table(self):
        for sid in ('BEA_PCE_PRICE','BEA_CORE_PCE_PRICE'):
            self.assertEqual(bea.supported_frequencies(sid),['M','Q','A'])
            self.assertEqual(bea.data_parameters('2025-01-01','2025-12-31',sid,'M')['TableName'],'T20804')
            self.assertEqual(bea.data_parameters('2025-01-01','2025-12-31',sid,'Q')['TableName'],'T20304')
            data=bea.normalize(fixture(sid,'Q'))
            self.assertEqual(data['metadata']['snapshot']['frequency'],'Quarterly')
            self.assertEqual(data['metadata']['snapshot']['table_name'],'T20304')
            self.assertEqual(data['metadata']['snapshot']['line'],'25' if 'CORE' in sid else '1')

    def test_unsupported_frequency_and_separate_snapshot_identity(self):
        with self.assertRaises(ResearchError):bea.validate_query('BEA_GDP','2025-01-01','2025-12-31','M')
        with tempfile.TemporaryDirectory() as tmp:
            q,_=save_snapshot(fixture('BEA_GDP','Q'),Path(tmp));a,_=save_snapshot(fixture('BEA_GDP','A'),Path(tmp))
            self.assertNotEqual(q,a)
        self.assertNotEqual(bea.data_parameters('2025-01-01','2025-12-31','BEA_GDP','Q'),bea.data_parameters('2025-01-01','2025-12-31','BEA_GDP','A'))

    def test_versioned_annual_interpretation_and_growth_units(self):
        current=fixture('BEA_GDP_GROWTH','A');legacy=deepcopy(current);legacy.pop('native_frequency_version')
        self.assertEqual(bea.normalize(current)['metadata']['snapshot']['seasonal_adjustment'],'Not applicable (annual)')
        self.assertEqual(bea.normalize(legacy)['metadata']['snapshot']['seasonal_adjustment'],'Not Seasonally Adjusted')
        self.assertEqual(bea.normalize(current)['metadata']['snapshot']['units'],'Percent change from preceding year')
        with tempfile.TemporaryDirectory() as tmp:
            for p in [legacy,current]:
                path,data=save_snapshot(p,Path(tmp));self.assertEqual(replay(path)[2],data)
        current['native_frequency_version']=999
        with self.assertRaisesRegex(ResearchError,'version'):bea.normalize(current)


if __name__=='__main__':unittest.main()
