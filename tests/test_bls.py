"""Synthetic BLS boundary checks; these do not establish live provider support."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research import bls
from econ_research.fred import ResearchError,canonical,digest
from econ_research.storage import save_snapshot,replay
from econ_research.learning import learning_records
from econ_research.catalog import indicators
from econ_research.local_app import ResearchApp

def row(month,value,**kw):
    import calendar
    return dict(year='2025',period=f'M{month:02}',periodName=calendar.month_name[month],value=value,footnotes=[],**kw)
def payload(rows=None,sid='LNS14000000'):
    obj=dict(status='REQUEST_SUCCEEDED',message=[],Results=dict(series=[dict(seriesID=sid,data=rows or [row(1,'4.1'),row(2,'-'),row(4,'4.2')])]))
    with tempfile.TemporaryDirectory() as tmp:
        p=bls.fetch(sid,'2025-01-01','2025-12-31',Path(tmp),transport=lambda _:canonical(obj))
    p['evidence_kind']='synthetic fixture';return p

def modify(p,fn):
    p=deepcopy(p);obj=json.loads(base64.b64decode(p['response']['body_base64']));fn(obj)
    raw=canonical(obj);p['response'].update(body_base64=base64.b64encode(raw).decode(),sha256=digest(raw));return p

class BLSTests(unittest.TestCase):
    def test_native_values_missing_marker_and_omitted_period(self):
        d=bls.normalize(payload());r=d['observations']
        self.assertEqual([x['value'] for x in r],[4.1,None,None,4.2])
        self.assertEqual([x['original_value'] for x in r],['4.1','-',None,'4.2'])
        self.assertEqual(r[2]['status'],'missing_source_period')
        self.assertEqual(d['selected_vintages'],[])
        self.assertTrue(all(x['vintage_date'] is None and x['publication_timestamp'] is None for x in r))
    def test_source_identity_duplicate_period_and_month_label(self):
        for fn in [lambda o:o['Results']['series'][0].update(seriesID='WRONG'),lambda o:o['Results']['series'][0]['data'].append(row(1,'4')),lambda o:o['Results']['series'][0]['data'][0].update(periodName='February'),lambda o:o.update(message=['warning'])]:
            with self.assertRaises(ResearchError):bls.normalize(modify(payload(),fn))
    def test_numeric_domain_and_original_text(self):
        for val in ['NaN','Infinity','1e999','-1','101','abc']:
            with self.assertRaises(ResearchError):payload([row(1,val)])
        d=bls.normalize(payload([row(1,'159,075')],sid='CES0000000001'))
        self.assertEqual(d['observations'][0]['value'],159075)
        self.assertEqual(d['observations'][0]['original_value'],'159,075')
    def test_annual_average_excluded_and_footnotes_preserved(self):
        r=row(1,'4.1');r['footnotes']=[dict(code='P',text='Preliminary')]
        p=payload([r,dict(year='2025',period='M13',periodName='Annual',value='4.2',footnotes=[])])
        d=bls.normalize(p);self.assertEqual(len(d['observations']),1)
        self.assertEqual(len(d['excluded_annual_averages']),1)
        self.assertEqual(d['observations'][0]['footnotes'],r['footnotes'])
    def test_snapshot_replay_without_network_or_key(self):
        p=payload()
        with tempfile.TemporaryDirectory() as t,patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('network')),patch('econ_research.local_app.load_key',side_effect=AssertionError('key')):
            path,d=save_snapshot(p,Path(t));self.assertEqual(replay(path)[2],d)
            self.assertEqual(learning_records(replay(path)[2]),learning_records(d))
    def test_tampered_profile_hash_request_and_timestamp(self):
        p=payload()
        for target,key,value in [('profile','units','wrong'),('response','sha256','wrong'),('response','retrieved_at','2025-01-01')]:
            q=deepcopy(p);q[target][key]=value
            with self.assertRaises(ResearchError):bls.normalize(q)
        p['response']['request']['parameters']['registrationkey']='PRIVATE'
        with self.assertRaises(ResearchError):bls.normalize(p)
    def test_dates_year_limits_and_saved_bounds(self):
        for start,end in [('2015-01-01','2025-12-31'),('2025-01-02','2025-12-31'),('2026-01-01','2025-12-31')]:
            with self.assertRaises(ResearchError):bls.validate_query('LNS14000000',start,end)
        p=payload();p['view']=dict(start='2024-01-01',end='2025-12-31')
        with self.assertRaisesRegex(ResearchError,'no online fallback'):bls.normalize(p)
        p['view']=dict(start='2025-02-01',end='2025-04-01')
        self.assertEqual(len(bls.normalize(p)['observations']),3)
        p['view']=dict(start='2025-02-01',end='2025-03-01')
        with self.assertRaisesRegex(ResearchError,'No usable'):bls.normalize(p)
    def test_bounded_retry_and_sanitized_error(self):
        calls=[]
        def transport(req):calls.append(req);raise urllib.error.URLError('PRIVATE')
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ResearchError,'three bounded attempts') as cm:bls.fetch('LNS14000000','2025-01-01','2025-12-31',Path(t),transport=transport,sleeper=lambda _:None)
        self.assertNotIn('PRIVATE',str(cm.exception));self.assertEqual(len(calls),3)
    def test_catalog_capabilities_and_rejected_calculations(self):
        c={r['id']:r for r in indicators()};self.assertGreaterEqual(len(c),11)
        for r in c.values():
            for key in ['name','category','definition','units','frequency','seasonal_adjustment','methodology_url']:self.assertTrue(r[key])
        self.assertFalse(c['PAYEMS']['analysis_supported']);self.assertEqual(c['PAYEMS']['calculations'],[])
        app=ResearchApp(offline=True)
        try:
            for sid,calc,vintage in [('PAYEMS','level','latest'),('LNS14000000','yoy_pp','snapshot'),('LNS14000000','level','latest'),('LNS14000000','level','snapshot')]:
                with self.assertRaises(ResearchError):app.analyze(dict(series_id=sid,calculation=calc,vintage=vintage,mode='fresh',start='2025-01-01',end='2025-12-31'))
        finally:app.executor.shutdown()
    def test_learning_exact_native_inputs_and_missing_explanation(self):
        d=bls.normalize(payload());e=learning_records(d)
        self.assertEqual(e[0]['result_decimal'],'4.1');self.assertEqual(e[0]['inputs'][0]['original_value'],'4.1')
        for i in (1,2):self.assertIsNone(e[i]['result_decimal']);self.assertIn(d['observations'][i]['status'],e[i]['unavailable_reason'])
