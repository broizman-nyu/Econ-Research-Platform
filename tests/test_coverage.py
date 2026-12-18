"""Coverage-specific synthetic isolation checks; never evidence of live access."""
import unittest
from copy import deepcopy
from test_bea import fixture, change
from econ_research import bea
from econ_research.fred import ResearchError
from econ_research.catalog import indicators
from econ_research.learning import learning_records

NEW = {'BEA_GOV': ('22','A822RX'), 'BEA_EXPORTS': ('16','A020RX'),
       'BEA_IMPORTS': ('19','A021RX'), 'BEA_DURABLES': ('4','DDURRX'),
       'BEA_NONDURABLES': ('5','DNDGRX'), 'BEA_SERVICES': ('6','DSERRX'),
       'BEA_NONRES': ('9','A008RX'), 'BEA_RESIDENTIAL': ('13','A011RX')}

class CoverageTests(unittest.TestCase):
    def test_individual_identity_and_other_line_isolation(self):
        for sid,(line,code) in NEW.items():
            with self.subTest(series=sid):
                self.assertEqual((bea.PROFILES[sid]['line'],bea.PROFILES[sid]['series_code']),(line,code))
                p=fixture(sid)
                def add_other(data):
                    row=deepcopy(data['Data'][0]);row.update(LineNumber='999',SeriesCode='OTHER',DataValue='999,999')
                    data['Data'].append(row)
                p=change(p,add_other)
                d=bea.normalize(p)
                self.assertEqual(d['observations'][-1]['value'],1245.125)
                self.assertEqual(d['observations'][0]['original_value'],'1,234.500')
                e=learning_records(d)
                self.assertEqual(e[0]['economic_meaning'],bea.PROFILES[sid]['meaning'])
                self.assertIn('missing_source_period',e[2]['unavailable_reason'])
                self.assertEqual(e[0]['inputs'][0]['date'],'2025-01-01')
                self.assertIsNone(e[0]['vintage'])
    def test_line_cannot_be_substituted_by_same_concept_or_code(self):
        for sid in NEW:
            with self.subTest(series=sid):
                p=change(fixture(sid),lambda d:d['Data'][0].update(SeriesCode='A191RX'))
                with self.assertRaisesRegex(ResearchError,'identity'):bea.normalize(p)
                p=change(fixture(sid),lambda d:d['Data'].append(deepcopy(d['Data'][0])))
                with self.assertRaisesRegex(ResearchError,'Duplicate'):bea.normalize(p)
    def test_no_unreviewed_transformations(self):
        c={r['id']:r for r in indicators()}
        for sid in NEW:
            self.assertTrue(c[sid]['analysis_supported'])
            self.assertEqual(c[sid]['calculations'],[dict(id='level',label='Original level')])
            self.assertIn(NEW[sid][1],c[sid]['source_id'])
        self.assertFalse(c['PAYEMS']['analysis_supported'])

class PublishedBEACoverageTests(unittest.TestCase):
    def fixture(self,sid):
        from test_bea import envelope
        p=fixture('BEA_GDP');profile=bea.PROFILES[sid];p['series_id']=sid;p['profile']=deepcopy(profile)
        table=profile['table_name']
        meta=bea.decode(p['metadata_responses']['tables']);meta['ParamValue']=[dict(TableName=table,Description=profile['table_description'])]
        p['metadata_responses']['tables']=envelope(meta,dict(Method='GetParameterValues',DatasetName='NIPA',ParameterName='TableName'))
        data=bea.decode(p['response']);data['Notes']=[dict(NoteRef=table,NoteText=profile['title_unit_marker'])]
        for row in data['Data']:
            if profile.get('frequency_short')=='M':row['TimePeriod']=row['TimePeriod'].replace('Q','M0')
            row.update(TableName=table,LineNumber=profile['line'],SeriesCode=profile['series_code'],LineDescription=profile['line_description'],METRIC_NAME=profile['metric_name'],CL_UNIT=profile['cl_unit'],UNIT_MULT=profile['unit_multiplier'],NoteRef=table)
        p['response']=envelope(data,bea.data_parameters('2025-01-01','2025-12-31',sid))
        return p
    def test_every_published_profile_preserves_units_and_missingness(self):
        for sid in bea.COVERAGE_PROFILES:
            with self.subTest(series=sid):
                d=bea.normalize(self.fixture(sid));m=d['metadata']['snapshot']
                self.assertEqual(m['table_name'],bea.PROFILES[sid]['table_name'])
                self.assertEqual(m['units'],bea.PROFILES[sid]['units'])
                self.assertEqual(d['observations'][0]['value'],1234.5)
                self.assertEqual(d['observations'][0]['original_value'],'1,234.500')
                e=learning_records(d);self.assertIsNone(e[1]['result_decimal']);self.assertIn('missing_source_period',e[2]['unavailable_reason'])
                self.assertEqual(e[0]['economic_meaning'],bea.PROFILES[sid]['meaning'])
                self.assertIsNone(e[0]['substituted_arithmetic'])
    def test_nominal_growth_contribution_not_interchangeable(self):
        from test_bea import envelope
        expected={'BEA_NGDP':('Current Dollars','Level','6','Millions of current dollars'),
                  'BEA_GDP_GROWTH':('Fisher Quantity Index','Percent change, annual rate','0','Percent at annual rate'),
                  'BEA_PCE_CONTRIB':('Quantity Contributions','Level','0','Percentage points at annual rate')}
        for sid,values in expected.items():
            with self.subTest(series=sid):
                p=self.fixture(sid);d=bea.normalize(p);m=d['metadata']['snapshot']
                self.assertEqual(tuple(m[k] for k in ['metric_name','cl_unit','unit_multiplier','units']),values)
                data=bea.decode(p['response']);data['Data'][0]['UNIT_MULT']='9'
                p['response']=envelope(data,bea.data_parameters('2025-01-01','2025-12-31',sid))
                with self.assertRaises(ResearchError):bea.normalize(p)
    def test_published_negative_rate_is_not_recalculated(self):
        from test_bea import envelope
        p=self.fixture('BEA_GDP_GROWTH');data=bea.decode(p['response']);data['Data'][0]['DataValue']='-0.6'
        p['response']=envelope(data,bea.data_parameters('2025-01-01','2025-12-31','BEA_GDP_GROWTH'))
        d=bea.normalize(p);self.assertEqual(d['observations'][-1]['value'],-0.6)
        self.assertEqual(learning_records(d)[-1]['result_decimal'],'-0.6')

class OutputLockTests(unittest.TestCase):
    def test_hash_read_recovers_only_bounded_permission_failures(self):
        from unittest.mock import Mock,patch
        from econ_research.outputs import completed_output_bytes
        path=Mock();path.read_bytes.side_effect=[PermissionError(),b'exact bytes']
        with patch('econ_research.outputs.time.sleep'):
            self.assertEqual(completed_output_bytes(path),b'exact bytes')
        self.assertEqual(path.read_bytes.call_count,2)
        path.read_bytes.reset_mock();path.read_bytes.side_effect=PermissionError()
        with patch('econ_research.outputs.time.sleep'):
            with self.assertRaisesRegex(ResearchError,'temporarily locked'):completed_output_bytes(path)
        self.assertEqual(path.read_bytes.call_count,4)

class MonthlyBEACoverageTests(unittest.TestCase):
    fixture=PublishedBEACoverageTests.fixture
    def test_monthly_calendar_and_annualization_are_not_quarterly(self):
        from test_bea import envelope
        for sid in ['BEA_PI','BEA_SAVING_RATE','BEA_PCE_PRICE','BEA_CORE_PCE_PRICE','BEA_REAL_DPI']:
            p=self.fixture(sid);d=bea.normalize(p);m=d['metadata']['snapshot']
            self.assertEqual(m['frequency'],'Monthly');self.assertEqual(m['frequency_short'],'M')
            self.assertEqual([x['period'] for x in d['observations']],['2025M01','2025M02','2025M03','2025M04'])
            self.assertIsNone(d['observations'][2]['value'])
            annual=sid in ['BEA_PI','BEA_REAL_DPI']
            self.assertEqual(m['annual_rate_convention'],'annual rate' if annual else 'not annualized')
            self.assertEqual(m['seasonal_adjustment_short'],'SAAR' if annual else 'SA')
            data=bea.decode(p['response']);data['Data'][0]['TimePeriod']='2025Q4'
            p['response']=envelope(data,bea.data_parameters('2025-01-01','2025-12-31',sid))
            with self.assertRaisesRegex(ResearchError,'frequency'):bea.normalize(p)

class BLSCoverageTests(unittest.TestCase):
    def test_each_labor_profile_missingness_and_learning(self):
        from test_bls import payload
        from econ_research import bls
        for sid in bls.COVERAGE_PROFILES:
            with self.subTest(series=sid):
                d=bls.normalize(payload(sid=sid));e=learning_records(d)
                self.assertEqual(d['observations'][0]['original_value'],'4.1')
                self.assertIsNone(d['observations'][2]['value'])
                self.assertIn('missing_source_period',e[2]['unavailable_reason'])
                self.assertEqual(e[0]['economic_meaning'],bls.PROFILES[sid]['meaning'])
                self.assertEqual(e[0]['units'],bls.PROFILES[sid]['units'])
    def test_jolts_catalog_warning_is_specific_and_preserved(self):
        from test_bls import payload,modify
        from econ_research import bls
        sid='JTS000000000000000JOL';warning='Unable to get Catalog Data for series '+sid
        p=modify(payload(sid=sid),lambda o:o.update(message=[warning]))
        self.assertEqual(bls.normalize(p)['metadata']['snapshot']['api_messages'],[warning])
        for message in ['REQUEST_FAILED','Unable to get Catalog Data for series WRONG']:
            bad=modify(p,lambda o:o.update(message=[warning,message]))
            with self.assertRaises(ResearchError):bls.normalize(bad)
    def test_numeric_grouping_percent_bounds_and_series_isolation(self):
        from test_bls import payload,modify
        from econ_research import bls
        for sid in bls.COVERAGE_PROFILES:
            p=payload(sid=sid)
            for change in [lambda o:o['Results']['series'][0]['data'][0].update(value='1,2'),lambda o:o['Results']['series'][0].update(seriesID='CES0000000001')]:
                with self.assertRaises(ResearchError):bls.normalize(modify(p,change))
        for sid in ['LNS11300000','LNS12300000']:
            p=modify(payload(sid=sid),lambda o:o['Results']['series'][0]['data'][0].update(value='100.1'))
            with self.assertRaises(ResearchError):bls.normalize(p)

class PriceCoverageTests(unittest.TestCase):
    def test_index_bases_adjustment_and_no_automatic_inflation(self):
        from test_bls import payload
        from econ_research import bls
        expected={'CUSR0000SA0':('Index 1982-1984=100','SA','U.S. city average'),
                  'WPSFD4':('Index Nov 2009=100','SA','United States'),
                  'EIUIR':('Index 2000=100','NSA','United States'),
                  'EIUIQ':('Index 2000=100','NSA','United States')}
        c={x['id']:x for x in indicators()}
        for sid,values in expected.items():
            m=bls.normalize(payload(sid=sid))['metadata']['snapshot']
            self.assertEqual((m['units'],m['seasonal_adjustment_short'],m['geography']),values)
            self.assertEqual(c[sid]['category'],'Inflation and prices')
            self.assertEqual(c[sid]['calculations'],[dict(id='level',label='Original level')])
        self.assertEqual(c['CPIAUCSL']['category'],c['CUSR0000SA0']['category'])
        self.assertEqual(c['BEA_PCE_PRICE']['category'],c['CUSR0000SA0']['category'])

class CatalogVariantsTests(unittest.TestCase):
 def test_related_provider_variants_are_adjacent_and_searchable(self):
  from econ_research.catalog import indicators
  rows=indicators()
  for first,second in [('GDPC1','BEA_GDP'),('UNRATE','LNS14000000'),('CPIAUCSL','CUSR0000SA0')]:
   a=next(i for i,r in enumerate(rows) if r['id']==first);b=next(i for i,r in enumerate(rows) if r['id']==second)
   self.assertEqual(b,a+1);self.assertEqual(rows[a]['concept_group'],rows[b]['concept_group'])
   self.assertIn(rows[a]['concept_group'],rows[a]['aliases']);self.assertIn('Not automatically interchangeable',rows[b]['variant_note'])
  for sid in ['PAYEMS','BAA10YM']:
   r=next(r for r in rows if r['id']==sid);self.assertFalse(r['analysis_supported']);self.assertEqual(r['calculations'],[])
  self.assertEqual(len({r['category'].lower() for r in rows}),len({r['category'] for r in rows}))
