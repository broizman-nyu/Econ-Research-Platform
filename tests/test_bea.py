"""Synthetic BEA boundary checks; fixture arithmetic is not live verification."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from econ_research import bea
from econ_research.fred import ResearchError, canonical, digest
from econ_research.learning import learning_records
from econ_research.storage import save_snapshot, replay

KEY='00000000-0000-0000-0000-000000000000'
def envelope(result,params):
    raw=canonical({'BEAAPI':{'Request':{'RequestParam':[{'ParameterName':'USERID','ParameterValue':'[REDACTED]'}]},'Results':result}})
    return dict(request=dict(base_url=bea.API,method='GET',parameters={**params,'ResultFormat':'JSON'}),retrieved_at='2026-09-13T12:00:00+00:00',
                sha256=digest(raw),wire_sha256=digest(raw),redaction=bea.REDACTION,body_base64=base64.b64encode(raw).decode())

def fixture(sid='BEA_GDP'):
    p=bea.PROFILES[sid]
    rows=[dict(TableName=bea.TABLE,SeriesCode=p['series_code'],LineNumber=p['line'],LineDescription=p['line_description'],
               TimePeriod=period,METRIC_NAME='Chained Dollars',CL_UNIT='Level',UNIT_MULT='6',DataValue=value,NoteRef='T10106')
          for period,value in [('2025Q4','1,245.125'),('2025Q1','1,234.500'),('2025Q2','---')]]
    data=dict(Data=rows,Notes=[dict(NoteRef='T10106',NoteText='Table 1.1.6. Real Gross Domestic Product, Chained Dollars [Billions of chained (2017) dollars]')])
    return dict(schema_version=6,provider='BEA',series_id=sid,evidence_kind='synthetic fixture',created_at='2026-09-13T12:00:00+00:00',
      query=dict(start='2025-01-01',end='2025-12-31',as_of=None),profile=deepcopy(p),
      metadata_responses=dict(parameters=envelope(dict(Parameter=[dict(ParameterName=x) for x in ['Frequency','Year','TableName','ShowMillions']]),dict(Method='GetParameterList',DatasetName='NIPA')),
        tables=envelope(dict(ParamValue=[dict(TableName=bea.TABLE,Description=bea.TABLE_DESCRIPTION)]),dict(Method='GetParameterValues',DatasetName='NIPA',ParameterName='TableName'))),
      response=envelope(data,bea.data_parameters('2025-01-01','2025-12-31')))

def change(p,fn):
    result=bea.decode(p['response']);fn(result)
    p['response']=envelope(result,bea.data_parameters('2025-01-01','2025-12-31'))
    return p

class BEATests(unittest.TestCase):
    def test_original_values_units_sorting_missing_and_gap(self):
        d=bea.normalize(fixture());r=d['observations']
        self.assertEqual([x['period'] for x in r],['2025Q1','2025Q2','2025Q3','2025Q4'])
        self.assertEqual(r[0]['value'],1234.5);self.assertEqual(r[0]['original_value'],'1,234.500')
        self.assertEqual(r[3]['value'],1245.125)
        self.assertEqual(r[0]['units'],'Millions of chained (2017) dollars')
        self.assertEqual(r[1]['status'],'missing_source_value');self.assertEqual(r[2]['status'],'missing_source_period')
        self.assertIsNone(r[2]['original_value']);self.assertIsNone(r[1]['value']);self.assertIsNone(r[0]['vintage_date'])
    def test_all_three_identities_and_learning(self):
        for sid in [sid for sid,p in bea.PROFILES.items() if not p.get('coverage_version')]:
            d=bea.normalize(fixture(sid));e=learning_records(d)
            self.assertEqual(e[0]['result_decimal'],'1234.500');self.assertEqual(e[0]['inputs'][0]['original_value'],'1,234.500')
            self.assertIsNone(e[1]['result_decimal']);self.assertIn('missing_source_value',e[1]['unavailable_reason'])
            self.assertIn('cannot be added',' '.join(e[0]['assumptions']))
            self.assertIn('financial assets',e[0]['economic_meaning']) if sid=='BEA_GPDI' else None
    def test_duplicate_period_rejected(self):
        p=change(fixture(),lambda d:d['Data'].append(d['Data'][0]))
        with self.assertRaisesRegex(ResearchError,'Duplicate'):bea.normalize(p)
    def test_identity_units_frequency_and_note_validation(self):
        for key,value in [('TableName','T10105'),('SeriesCode','WRONG'),('LineDescription','Nominal GDP'),('METRIC_NAME','Current Dollars'),('UNIT_MULT','3'),('TimePeriod','2025M01'),('NoteRef','missing')]:
            with self.subTest(key=key):
                p=change(fixture(),lambda d:d['Data'][0].update({key:value}))
                with self.assertRaises(ResearchError):bea.normalize(p)
    def test_invalid_numbers(self):
        for value in ['NaN','Infinity','1,2','one',12]:
            with self.subTest(value=value):
                p=change(fixture(),lambda d:d['Data'][0].update(DataValue=value))
                with self.assertRaises(ResearchError):bea.normalize(p)
    def test_missing_markers_zero_negative_not_coerced(self):
        for value in ['(NA)','(D)','(L)','---','...']:
            p=change(fixture(),lambda d:d['Data'][0].update(DataValue=value));self.assertIsNone(bea.normalize(p)['observations'][-1]['value'])
        for value in ['0','-50.5']:
            p=change(fixture('BEA_GPDI'),lambda d:d['Data'][0].update(DataValue=value));self.assertEqual(bea.normalize(p)['observations'][-1]['value'],float(value))
    def test_date_range_empty_and_saved_bounds(self):
        for start,end in [('2025-02-01','2025-12-31'),('2025-01-02','2025-12-31'),('2026-01-01','2025-12-31'),('2000-01-01','2025-12-31')]:
            with self.assertRaises(ResearchError):bea.validate_query('BEA_GDP',start,end)
        p=fixture();p['view']=dict(start='2025-04-01',end='2025-09-30')
        with self.assertRaisesRegex(ResearchError,'No usable'):bea.normalize(p)
        p['view']=dict(start='2024-01-01',end='2025-12-31')
        with self.assertRaisesRegex(ResearchError,'exceed'):bea.normalize(p)
    def test_hash_integrity_and_network_free_replay(self):
        with tempfile.TemporaryDirectory() as t:
            path,d=save_snapshot(fixture(),Path(t))
            with patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('network')):
                self.assertEqual(replay(path)[2],d)
        p=fixture();p['response']['sha256']='wrong'
        with self.assertRaisesRegex(ResearchError,'hash'):bea.normalize(p)
    def test_error_payload_http_success(self):
        for code in ('1','3','7','99'):
            raw=canonical({'BEAAPI':{'Results':{'Error':{'APIErrorCode':code,'APIErrorDescription':KEY}}}})
            with self.assertRaises(ResearchError) as c:bea.api_result(raw)
            self.assertNotIn(KEY,str(c.exception))
    def test_credential_redaction_and_no_secret_persistence(self):
        raw=canonical({'BEAAPI':{'Request':{'RequestParam':[{'ParameterName':'USERID','ParameterValue':KEY}]},'Results':{'Data':[]}}})
        with tempfile.TemporaryDirectory() as t:
            e=bea.request(dict(Method='GetData'),KEY,Path(t),transport=lambda _:raw)
            self.assertNotIn(KEY,canonical(e).decode());self.assertEqual(e['wire_sha256'],digest(raw))
            self.assertIn('[REDACTED]',base64.b64decode(e['body_base64']).decode())
            for p in Path(t).rglob('*'):
                if p.is_file():self.assertNotIn(KEY.encode(),p.read_bytes())
    def test_retry_bound_and_error_sanitization(self):
        calls=[]
        def fail(req):calls.append(1);raise urllib.error.URLError(KEY)
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ResearchError) as c:bea.request(dict(Method='GetData'),KEY,Path(t),transport=fail,sleeper=lambda _:None)
        self.assertEqual(len(calls),3);self.assertNotIn(KEY,str(c.exception))
    def test_secure_configuration(self):
        with patch.dict('os.environ',{},clear=True),tempfile.TemporaryDirectory() as t:
            p=Path(t)/'.env';p.write_text('BEA_API_KEY='+KEY)
            self.assertEqual(bea.load_key(p),KEY)
            p.write_text('BEA_API_KEY='+KEY+'\nBEA_API_KEY='+KEY)
            with self.assertRaisesRegex(ResearchError,'Duplicate'):bea.load_key(p)
            p.write_text('BEA_API_KEY=')
            with self.assertRaisesRegex(ResearchError,'missing'):bea.load_key(p)

    def test_throttle_honors_long_retry_after_without_request_storm(self):
        calls=[]
        def fail(req):
            calls.append(1)
            raise urllib.error.HTTPError('https://example.invalid/?UserID='+KEY,429,KEY,{'Retry-After':'120'},None)
        with tempfile.TemporaryDirectory() as t,patch.object(bea,'_blocked_until',0):
            with self.assertRaisesRegex(ResearchError,'120 seconds') as c:bea.request(dict(Method='GetData'),KEY,Path(t),transport=fail)
            self.assertEqual(len(calls),1);self.assertNotIn(KEY,str(c.exception))
            with self.assertRaisesRegex(ResearchError,'cooldown'):bea.request(dict(Method='GetData'),KEY,Path(t))

    def test_transient_download_lock_is_bounded_and_safe(self):
        from econ_research.local_app import read_export
        with patch.object(Path,'read_bytes',side_effect=[PermissionError(KEY),b'export']) as reader,patch('econ_research.local_app.time.sleep'):
            self.assertEqual(read_export(Path('file')),b'export');self.assertEqual(reader.call_count,2)
        with patch.object(Path,'read_bytes',side_effect=PermissionError(KEY)) as reader,patch('econ_research.local_app.time.sleep'):
            with self.assertRaisesRegex(ResearchError,'temporarily unavailable') as c:read_export(Path('file'))
            self.assertEqual(reader.call_count,3);self.assertNotIn(KEY,str(c.exception))
