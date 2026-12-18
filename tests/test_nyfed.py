"""Official HHDC column identity, missing values and offline replay."""
import base64
import csv
import json
import subprocess
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.fred import ResearchError, digest
from econ_research.nyfed import PROFILES, SHEETS, COLUMNS, BASE_XLS_DIR, normalize
URL = f'{BASE_XLS_DIR}/hhd_c_report_2003q3.xlsx'
from econ_research.storage import save_snapshot, replay
from econ_research.comparison import comparison_data
from econ_research.outputs import chart_svg, export_outputs


def workbook():
    book=Workbook();book.remove(book.active)
    for kind,(name,title,units) in SHEETS.items():
        sheet=book.create_sheet(name);sheet['A1']=title;sheet['A2']=units
        for label,(col,balance,delinquency) in COLUMNS.items():
            sheet.cell(4,col,balance if kind=='BALANCE' else delinquency)
        for row,period in enumerate(('03:Q1','03:Q2','03:Q3'),5):
            sheet.cell(row,1,period)
            for col in range(2,9):
                if row!=6 or col!=4:sheet.cell(row,col,round((row-4)*col/10,2))
    output=BytesIO();book.save(output);return output.getvalue()


def payload(sid):
    raw=workbook();stamp='2026-10-13T12:00:00+00:00'
    return dict(schema_version=8,provider='NY Fed',series_id=sid,evidence_kind='synthetic fixture',created_at=stamp,
        query=dict(start='2003-01-01',end='2003-07-01',as_of=None),profile={**deepcopy(PROFILES[sid]),'source_url':URL},
        response=dict(request=dict(base_url=URL,method='GET',parameters={}),retrieved_at=stamp,
                      sha256=digest(raw),body_base64=base64.b64encode(raw).decode()))


class NYFedTests(unittest.TestCase):
    def test_browser_selects_retrieval_snapshot_not_alfred_vintage(self):
        script = r'''
const fs=require('node:fs'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8');
const providers=source.match(/const SNAPSHOT_PROVIDERS=\[[^;]+;/)[0];
const chooser=source.slice(source.indexOf('function vintageOptions('),source.indexOf('async function openSaved('));
const nodes={series:{value:'NYFED_HHDC_AUTO_BALANCE'},vintageControls:{},snapshotHint:{},vintage:{replaceChildren(...options){this.options=options;}},vintageHint:{}};
const $=id=>nodes[id],option=(value,label)=>({value,label});
const catalog={series:[{id:'NYFED_HHDC_AUTO_BALANCE',provider:'NY Fed'}]};
const choose=new Function('catalog','$','option',providers+chooser+';return vintageOptions;')(catalog,$,option);
choose([],[]);
assert.equal(nodes.vintageControls.hidden,true);
assert.equal(nodes.snapshotHint.hidden,false);
assert.deepEqual(nodes.vintage.options.map(x=>x.value),['snapshot']);
assert(source.includes('SNAPSHOT_PROVIDERS.includes(source.provider)'));
assert(source.includes('SNAPSHOT_PROVIDERS.includes(result.provider)'));
assert(source.includes('SNAPSHOT_PROVIDERS.includes(entry?.provider)'));
catalog.series[0].provider='FRED';choose([],[]);
assert.equal(nodes.vintageControls.hidden,false);
assert.equal(nodes.vintage.options[0].value,'latest');
'''
        result=subprocess.run(['node','-e',script,str(ROOT/'apps/local/app.js')],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_columns_are_distinct_and_replay_offline(self):
        self.assertEqual(len(PROFILES),14)
        self.assertEqual(len(set(PROFILES)),14)
        for sid in ('NYFED_HHDC_AUTO_BALANCE','NYFED_HHDC_STUDENT_DELINQUENT90'):
            with self.subTest(sid=sid),tempfile.TemporaryDirectory() as tmp:
                p=payload(sid);d=normalize(p)
                self.assertEqual(d['metadata']['snapshot']['column_header'],PROFILES[sid]['column_header'])
                self.assertEqual(d['observations'][0]['source_fields']['cell'], 'D5' if 'AUTO_BALANCE' in sid else 'F5')
                path,saved=save_snapshot(p,Path(tmp))
                with patch('socket.socket',side_effect=AssertionError('offline replay must not access network')):
                    self.assertEqual(replay(path)[2],saved)
    def test_missing_preserved_and_tampering_rejected(self):
        p=payload('NYFED_HHDC_AUTO_BALANCE');d=normalize(p)
        self.assertEqual([r['value'] for r in d['observations']],[0.4,None,1.2])
        self.assertEqual(d['observations'][1]['status'],'missing_source_value')
        changed=deepcopy(p);changed['profile']['column']=6
        with self.assertRaises(ResearchError):normalize(changed)
        changed=deepcopy(p);changed['response']['sha256']='0'*64
        with self.assertRaises(ResearchError):normalize(changed)
        changed=deepcopy(p)
        book=load_workbook(BytesIO(base64.b64decode(changed['response']['body_base64'])))
        book['Page 3 Data']['D4']='Different debt type'
        output=BytesIO();book.save(output);raw=output.getvalue()
        changed['response']['body_base64']=base64.b64encode(raw).decode()
        changed['response']['sha256']=digest(raw)
        with self.assertRaises(ResearchError):normalize(changed)
    def test_balance_and_delinquency_cannot_share_a_chart(self):
        def selection(sid):
            p=PROFILES[sid];d=normalize(payload(sid));return dict(series_id=sid,title=p['title'],provider='NY Fed',calculation='level',
                concept_group=p['concept_group'],measure_kind='native level',units=p['units'],frequency='Quarterly',
                seasonal_adjustment=p['seasonal_adjustment'],annual_rate_convention=p['annual_rate_convention'],
                source_agency=p['source_agency'],source_url=URL,details={'snapshot_id':sid},rows=d['observations'],
                population=p['population'],group_scheme=p['group_scheme'],group_label=p['group_label'],group_reference=p['group_reference'])
        a=selection('NYFED_HHDC_AUTO_BALANCE');b=selection('NYFED_HHDC_STUDENT_BALANCE')
        result=comparison_data([a,b]);self.assertEqual(result['rows'][0]['values'][a['series_id']],0.4)
        with self.assertRaises(ResearchError):comparison_data([a,selection('NYFED_HHDC_AUTO_DELINQUENT90')])
    def test_chart_and_export_keep_source_provenance(self):
        sid='NYFED_HHDC_AUTO_BALANCE';p=payload(sid);d=normalize(p)
        self.assertIn('New York Fed Consumer Credit Panel / Equifax',chart_svg(d))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);snap,_=save_snapshot(p,root/'snapshots')
            out=root/'export'
            export_outputs(d,dict(series_id=sid,snapshot_file=str(snap),schema_version=8),out,xlsx=False)
            with (out/'observations.csv').open(encoding='utf-8-sig',newline='') as file:
                rows=list(csv.DictReader(file))
            meta=json.loads((out/'metadata.json').read_text(encoding='utf-8'))['snapshot']
            self.assertEqual(rows[0]['original_value'],'0.4')
            self.assertEqual(rows[1]['status'],'missing_source_value')
            self.assertEqual(meta['source_agency'],'New York Fed Consumer Credit Panel / Equifax')
            self.assertEqual(meta['metadata_response_sha256'],p['response']['sha256'])

if __name__=='__main__':unittest.main()
