"""Saved-label provenance must use retrieval times, not run creation times."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.local_app import ResearchApp

class UsabilityTests(unittest.TestCase):
    def test_catalog_labels_use_source_retrieval_and_selected_range(self):
        for sid,version in [('GDPC1',4),('LNS14000000',5),('CPIAUCSL',3)]:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);folder=root/'exports'/'saved';folder.mkdir(parents=True)
                stamp='2025-02-03T12:34:56+00:00'
                p=dict(series_id=sid,schema_version=version,evidence_kind='live API',created_at='2026-09-01T00:00:00+00:00',query=dict(start='2020-01-01',end='2025-12-31'),view=dict(start='2025-01-01',end='2025-06-30',calculation='level'))
                if version==3:
                    p.pop('view');p['analysis']=dict(output_start='2025-01-01',output_end='2025-06-30',preview='mom_pct')
                if version==5:p['response']=dict(retrieved_at=stamp)
                else:p['vintages']={'2025-02-01':dict(observations=[dict(retrieved_at=stamp)])}
                (folder/'snapshot.json').write_text(json.dumps(dict(payload=p)),encoding='utf-8')
                app=ResearchApp(root,offline=True)
                try:
                    with patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('Network')),patch('econ_research.local_app.load_key',side_effect=AssertionError('Key read')):
                        run=app.catalog()['runs'][0]
                    self.assertEqual(run['retrieved_at'],[stamp]);self.assertEqual(run['start'],'2025-01-01');self.assertEqual(run['end'],'2025-06-30');self.assertEqual(run['name'],'saved')
                    self.assertEqual(json.loads((folder/'snapshot.json').read_bytes())['payload'],p)
                finally:app.executor.shutdown()
