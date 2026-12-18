"""Offline synthetic checks for explicit fresh run persistence and date provenance."""
from copy import deepcopy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'src'))
from econ_research.fred import ResearchError
from econ_research.local_app import ResearchApp
from econ_research.storage import replay
try:
    from tests.test_fred_series import synthetic
except ModuleNotFoundError:
    from test_fred_series import synthetic


class FreshWorkflowTests(unittest.TestCase):
    def test_new_runs_are_unique_immutable_and_discoverable(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            payload=synthetic(root,'UNRATE')
            payload['evidence_kind']='live API'
            app=ResearchApp(root)
            request=dict(mode='fresh',series_id='UNRATE',start=payload['query']['start'],
                         end=payload['query']['end'],vintage='latest',calculation='level')
            def lightweight_export(data,run,output,**kwargs):
                output.mkdir(parents=True,exist_ok=False)
                shutil.copyfile(run['snapshot_file'],output/'snapshot.json')
            try:
                with patch.object(app,'client'),patch('econ_research.local_app.retrieve',side_effect=lambda *args,**kwargs:deepcopy(payload)),patch('econ_research.local_app.export_outputs',side_effect=lightweight_export):
                    first=app.analyze(request)
                    old_path=app.results[first['id']]/'snapshot.json'
                    old_bytes=old_path.read_bytes()
                    second=app.analyze(request)
                self.assertNotEqual(first['id'],second['id'])
                self.assertNotEqual(first['saved_run_id'],second['saved_run_id'])
                self.assertEqual(old_path.read_bytes(),old_bytes)
                self.assertEqual(replay(old_path)[0],first['details']['snapshot_id'])
                runs=app.catalog()['runs']
                self.assertEqual({first['saved_run_id'],second['saved_run_id']},{run['id'] for run in runs})
                self.assertEqual(first['rows'][-1]['observation_date'],'2022-05-01')
                self.assertNotEqual(first['rows'][-1]['observation_date'],first['retrieved_at'][0][:10])
                reopened=app.describe(first['saved_run_id'])
                self.assertEqual(reopened['series_id'],'UNRATE')
                self.assertEqual(reopened['selected_vintages'],first['details']['selection']['vintage'].split(','))
            finally:
                app.executor.shutdown()

    def test_failure_does_not_create_a_run_or_discover_partial_export(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            app=ResearchApp(root)
            partial=root/'exports/app-UNRATE-interrupted'
            partial.mkdir(parents=True)
            (partial/'snapshot.json').write_text('{}',encoding='utf8')
            request=dict(mode='fresh',series_id='UNRATE',start='2022-01-01',
                         end='2022-05-01',vintage='latest',calculation='level')
            try:
                with patch.object(app,'client'),patch('econ_research.local_app.retrieve',side_effect=ResearchError('provider unavailable')):
                    with self.assertRaisesRegex(ResearchError,'provider unavailable'):
                        app.analyze(request)
                self.assertEqual(app.catalog()['runs'],[])
                self.assertEqual(app.results,{})
            finally:
                app.executor.shutdown()


if __name__=='__main__':unittest.main()
