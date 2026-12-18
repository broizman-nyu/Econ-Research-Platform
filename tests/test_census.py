"""Synthetic Census contracts; these examples are not live observations."""
import base64
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from econ_research import census as c
from econ_research.fred import ResearchError,canonical,digest
from econ_research.storage import save_snapshot,replay
from econ_research.learning import learning_records

KEY='a'*40
def envelope(base,params,raw):
    return dict(request=dict(base_url=base,method='GET',parameters=params),retrieved_at='2026-09-13T12:00:00+00:00',sha256=digest(raw),body_base64=base64.b64encode(raw).decode())

def fixture(sid='CENSUS_PERMITS'):
    p=c.PROFILES[sid];b=io.BytesIO();program=p.get('program','RESCONST');api=c.endpoint(p)
    text='\n'.join(['CATEGORIES','cat_idx,cat_code,cat_desc,cat_indent',f"1,{p['category_code']},{p['category_description']},0",'DATA TYPES','dt_idx,dt_code,dt_desc,dt_unit',f"1,{p.get('data_type_code','TOTAL')},{p.get('data_type_description','Total Units')},{p.get('unit_code','K')}",'ERROR TYPES','et_idx,err_code,err_desc,err_unit','GEO LEVELS','geo_idx,geo_code,geo_desc',f"1,US,{p.get('geography_description','United States')}",'TIME PERIODS','per_idx,per_name','1,Jan-2026','NOTES','Synthetic source notes','DATA UPDATED ON','Synthetic update','DATA','per_idx,cat_idx,dt_idx,et_idx,geo_idx,is_adj,val'])
    if program=='M3':text=text.replace('ERROR TYPES\net_idx,err_code,err_desc,err_unit\n','')
    with zipfile.ZipFile(b,'w') as z:z.writestr(program+'-mf.csv',text);z.writestr('/README',p.get('unit_code','K')+'   '+p['units'])
    names=c.FIELDS.split(',')+['time','us'];rows=[]
    for month,value in [('01','1,234'),('02','(S)'),('04','1200')]:
        import datetime
        day=f'2026-{month}-01'
        d=dict(cell_value=value,time_slot_id='0',time_slot_date=day+' 00:00:00.0',time_slot_name=datetime.date.fromisoformat(day).strftime('%b%Y'),error_data='no',category_code=p['category_code'],data_type_code=p.get('data_type_code','TOTAL'),seasonally_adj='yes',geo_level_code='US',program_code=program,time=day[:7],us='1')
        rows.append([d[k] for k in names])
    return dict(schema_version=7,provider='Census',series_id=sid,evidence_kind='synthetic fixture',created_at='2026-09-13T12:00:00+00:00',query=dict(start='2026-01-01',end='2026-04-30',as_of=None),profile=deepcopy(p),
        metadata_responses=dict(variables=envelope(api+'/variables.json',{},canonical({'variables':{k:{} for k in c.FIELDS.split(',')+['time','for']}})),bulk=envelope(c.BULK,{'programCode':program},b.getvalue())),response=envelope(api,c.parameters(sid,'2026-01-01','2026-04-30'),canonical([names]+rows)))

def mutate(p,fn):
    e=p['response'];d=json.loads(c.decode(e));fn(d);raw=canonical(d);e.update(sha256=digest(raw),body_base64=base64.b64encode(raw).decode())

class CensusTests(unittest.TestCase):
    def test_values_missing_gap_order_both(self):
        for sid in c.PROFILES:
            p=fixture(sid);mutate(p,lambda d:d.__setitem__(slice(1,None),list(reversed(d[1:]))));d=c.normalize(p)
            self.assertEqual([r['value'] for r in d['observations']],[1234.,None,None,1200.])
            self.assertEqual([r['original_value'] for r in d['observations']],['1,234','(S)',None,'1200'])
            self.assertEqual(d['observations'][2]['status'],'missing_source_period')
            self.assertEqual(d['metadata']['snapshot']['unit_code'],c.PROFILES[sid].get('unit_code','K'));self.assertEqual(d['available_vintages'],[])
    def test_reviewed_structure_types_and_learning(self):
        for sid,p in c.PROFILES.items():
            if not p.get('structure_scope'):continue
            data=c.normalize(fixture(sid));meta=data['metadata']['snapshot']
            self.assertEqual(meta['data_type_code'],p['data_type_code'])
            self.assertIn(p['structure_scope'],' '.join(learning_records(data)[0]['assumptions']))
            if sid.endswith('_MULTI5'):self.assertIn('not all multifamily',p['meaning'])
            wrong=fixture(sid)
            mutate(wrong,lambda a:a[1].__setitem__(a[0].index('data_type_code'),'SINGLE' if p['data_type_code']!='SINGLE' else 'MULTI'))
            with self.assertRaises(ResearchError):c.normalize(wrong)

    def test_business_dimensions_units_and_conventions(self):
        for sid,p in c.COVERAGE_PROFILES.items():
            data=c.normalize(fixture(sid));meta=data['metadata']['snapshot']
            self.assertEqual(meta['dataset'],'timeseries/eits/'+p['program'].lower())
            self.assertEqual(meta['annual_rate_convention'],p['annual_rate_convention'])
            self.assertEqual(meta['seasonal_adjustment'],p['seasonal_adjustment'])
            self.assertEqual(learning_records(data)[0]['units'],p['units'])
            wrong=fixture(sid);mutate(wrong,lambda a:a[1].__setitem__(a[0].index('program_code'),'RESCONST'))
            with self.assertRaises(ResearchError):c.normalize(wrong)
        self.assertIn('stock',c.PROFILES['CENSUS_BUSINESS_INVENTORIES']['meaning'])
        self.assertEqual(c.PROFILES['CENSUS_RETAIL']['annual_rate_convention'],'not annualized')

    def test_dimension_isolation(self):
        for key,value in {'category_code':'PERMITS','data_type_code':'SINGLE','seasonally_adj':'no','error_data':'yes','geo_level_code':'NO','us':'2','program_code':'OTHER','time_slot_id':'1'}.items():
            p=fixture();mutate(p,lambda d:d[1].__setitem__(d[0].index(key),value))
            with self.assertRaisesRegex(ResearchError,'dimension'):c.normalize(p)
    def test_duplicates_rejected(self):
        p=fixture();mutate(p,lambda d:d.append(d[1]))
        with self.assertRaisesRegex(ResearchError,'Duplicate'):c.normalize(p)
    def test_period_consistency(self):
        for key,value in [('time','2026-Q1'),('time','2026-13'),('time_slot_date','2026-02-01 00:00:00.0'),('time_slot_name','Feb2026')]:
            p=fixture();mutate(p,lambda d:d[1].__setitem__(d[0].index(key),value))
            with self.assertRaises(ResearchError):c.normalize(p)
    def test_invalid_numbers(self):
        for value in ('1,23','NaN','Infinity','-2','1e3','unreviewed',{},123):
            p=fixture();mutate(p,lambda d:d[1].__setitem__(0,value))
            with self.assertRaises(ResearchError):c.normalize(p)
    def test_missing_tokens_and_zero(self):
        for value in (None,'','(D)','(NA)','N','--','.'):
            p=fixture();mutate(p,lambda d:d[1].__setitem__(0,value));r=c.normalize(p)['observations'][0];self.assertIsNone(r['value']);self.assertEqual(r['original_value'],value)
        p=fixture();mutate(p,lambda d:d[1].__setitem__(0,'0'));self.assertEqual(c.normalize(p)['observations'][0]['value'],0)
    def test_empty_ranges_and_unavailable(self):
        for view in [dict(start='2026-02-01',end='2026-03-31'),dict(start='2026-05-01',end='2026-05-31')]:
            p=fixture();p['view']=view
            with self.assertRaises(ResearchError):c.normalize(p)
        p=fixture();mutate(p,lambda d:d.__delitem__(slice(1,None)))
        with self.assertRaisesRegex(ResearchError,'No Census'):c.normalize(p)
    def test_metadata_request_and_hash(self):
        p=fixture();p['profile']['units']='Units'
        with self.assertRaises(ResearchError):c.normalize(p)
        p=fixture();p['response']['request']['parameters']['seasonally_adj']='no'
        with self.assertRaises(ResearchError):c.normalize(p)
        p=fixture();p['response']['sha256']='0'*64
        with self.assertRaisesRegex(ResearchError,'hash'):c.normalize(p)
    def test_replay_and_learning_no_network(self):
        with tempfile.TemporaryDirectory() as temp,patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('network denied')):
            for sid in c.PROFILES:
                path,d=save_snapshot(fixture(sid),Path(temp));_,_,again=replay(path);self.assertEqual(d,again)
                records=learning_records(d);self.assertEqual(records,learning_records(again));self.assertEqual(records[0]['result_decimal'],'1234')
                self.assertEqual(records[0]['inputs'][0]['original_value'],'1,234');self.assertIsNone(records[0]['vintage']);self.assertIn('(S)',records[1]['unavailable_reason']);self.assertIn('missing_source_period',records[2]['unavailable_reason'])
    def test_secure_configuration(self):
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,{},clear=True):
            path=Path(temp)/'.env';path.write_text('CENSUS_API_KEY='+KEY);self.assertEqual(c.load_key(path),KEY)
            path.write_text('CENSUS_API_KEY='+KEY+'\nCENSUS_API_KEY='+KEY)
            with self.assertRaisesRegex(ResearchError,'Duplicate'):c.load_key(path)
            with self.assertRaisesRegex(ResearchError,'missing'):c.load_key()
    def test_api_errors_and_credentials_never_saved(self):
        for body in (b'{"error":"bad key"}',b'<html>error</html>',b'null',b'[]',KEY.encode()):
            with tempfile.TemporaryDirectory() as temp:
                with self.assertRaises(ResearchError) as raised:c.request(c.API,{},Path(temp),key=KEY,transport=lambda r:body)
                self.assertNotIn(KEY,str(raised.exception));self.assertEqual(list(Path(temp).rglob('*')),[])
    def test_bounded_retry_and_rate_limit(self):
        p=fixture();raw=c.decode(p['response']);calls=[]
        def transport(req):
            calls.append(1)
            if len(calls)<3:raise urllib.error.URLError('private '+KEY)
            return raw
        with tempfile.TemporaryDirectory() as temp:
            e=c.request(c.API,{},Path(temp),key=KEY,transport=transport,sleeper=lambda t:None);self.assertEqual(len(calls),3);self.assertNotIn(KEY,json.dumps(e))
            def throttle(req):raise urllib.error.HTTPError('private '+KEY,429,'quota',{'Retry-After':'120'},None)
            with self.assertRaisesRegex(ResearchError,'120'):c.request(c.API,{},Path(temp),key=KEY,transport=throttle)
        c._blocked=0
    def test_query_bounds_and_forbidden_credentials(self):
        for sid,start,end in [('OTHER','2026-01-01','2026-02-01'),('CENSUS_STARTS','2026-01-02','2026-02-01'),('CENSUS_STARTS','2026-02-01','2026-01-01'),('CENSUS_STARTS','2000-01-01','2026-01-01')]:
            with self.assertRaises(ResearchError):c.validate_query(sid,start,end)
        with self.assertRaises(ResearchError):c.request(c.API,{'key':KEY},Path('.'),transport=lambda r:b'')

if __name__=='__main__':unittest.main()
