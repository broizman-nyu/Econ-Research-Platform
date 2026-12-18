"""Selection and local HTTP boundary tests; synthetic checks are not live verification."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.fred import ResearchError, canonical, digest
from econ_research.local_app import ResearchApp, server_for, launch_server
from econ_research.storage import replay, save_snapshot
from econ_research.views import selection_payload, normalize_view
from econ_research.transformations import definitions, make_analysis_payload, normalize_transformed
try:
    from tests.test_fred_series import synthetic
except ModuleNotFoundError:
    from test_fred_series import synthetic


class LocalAppTests(unittest.TestCase):
    def payload(self,sid='UNRATE'):
        with tempfile.TemporaryDirectory() as tmp:
            return synthetic(Path(tmp),sid)

    def test_all_series_calculations_match_shared_pipeline(self):
        for sid in ('GDPC1','UNRATE','CPIAUCSL'):
            p=self.payload(sid)
            vintage=sorted(p['vintages'])[-1]
            for name in definitions(sid):
                view=selection_payload(p,'parent',p['query']['start'],p['query']['end'],vintage,name)
                actual=normalize_view(view)
                source=deepcopy(p);source['vintages']={vintage:source['vintages'][vintage]};source['query']['selection']=vintage
                expected=normalize_transformed(make_analysis_payload(source,p['query']['start'],p['query']['end'],[name],name,parent_snapshot_id='parent'))
                self.assertEqual(actual,expected)

    def test_source_unchanged_and_single_vintage(self):
        p=self.payload();before=canonical(p);v=sorted(p['vintages'])[0]
        data=normalize_view(selection_payload(p,'parent',p['query']['start'],p['query']['end'],v,'level'))
        self.assertEqual(canonical(p),before)
        self.assertEqual({r['vintage_date'] for r in data['observations']},{v})
        self.assertNotIn('derived_observations',data)

    def test_invalid_dates_range_method_vintage_and_version(self):
        p=self.payload();v=sorted(p['vintages'])[0]
        view=selection_payload(p,'parent',p['query']['start'],p['query']['end'],v,'level')
        for key,value in [('start','2019-01-02'),('end','1900-01-01'),('start','0001-01-01'),('vintage','2000-01-01'),('calculation','qoq_pct'),('version',99)]:
            bad=deepcopy(view);bad['view'][key]=value
            with self.assertRaises(ResearchError): normalize_view(bad)

    def test_selection_snapshot_replay_no_network(self):
        p=self.payload();v=sorted(p['vintages'])[-1]
        with tempfile.TemporaryDirectory() as t,patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('network')):
            path,data=save_snapshot(selection_payload(p,'parent',p['query']['start'],p['query']['end'],v,'yoy_pp'),Path(t))
            self.assertEqual(replay(path)[2],data)
            self.assertTrue(any(r['status']=='insufficient_history' for r in data['derived_observations']))

    def test_offline_client_cannot_read_key_or_fetch(self):
        app=ResearchApp(offline=True)
        with patch('econ_research.local_app.load_key',side_effect=AssertionError('key read')):
            with self.assertRaisesRegex(ResearchError,'Offline mode'): app.client('GDPC1')
        app.executor.shutdown()

    def test_error_messages_are_sanitized(self):
        app=ResearchApp()
        def fail(body): raise RuntimeError('PRIVATE-TEST-CREDENTIAL')
        job=app.submit(fail,{})
        app.executor.shutdown(wait=True)
        self.assertNotIn('PRIVATE',json.dumps(app.jobs[job['job_id']]))
        self.assertEqual(app.jobs[job['job_id']]['status'],'failed')

    def test_missing_credentials_and_network_error(self):
        app=ResearchApp()
        for message in ['FRED_API_KEY is missing. Set it in your environment or use --env-file .env.', 'FRED network request failed after three bounded attempts']:
            with patch('econ_research.local_app.load_key',side_effect=ResearchError(message)):
                with self.assertRaisesRegex(ResearchError,message.split('.')[0]): app.client('GDPC1')
        app.executor.shutdown()

    def test_host_origin_token_and_path_boundaries(self):
        app=ResearchApp(offline=True)
        server=server_for(app,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}'
        try:
            auth_req=urllib.request.Request(url+'/api/catalog',headers={'X-Research-Token':app.token})
            with urllib.request.urlopen(auth_req) as r:
                catalog=json.load(r);self.assertTrue(catalog['offline']);self.assertNotIn('token',catalog)
            for path,headers,body in [('/api/catalog',{},None),('/api/catalog',{'Host':'attacker.invalid','X-Research-Token':app.token},None),('/api/catalog',{'Origin':'https://attacker.invalid','X-Research-Token':app.token},None),('/api/analyze',{'Content-Type':'application/json'},b'{}'),('/.env',{},None),('/download/../../.env',{},None)]:
                request=urllib.request.Request(url+path,data=body,headers=headers)
                with self.assertRaises(urllib.error.HTTPError) as caught: urllib.request.urlopen(request)
                self.assertIn(caught.exception.code,(403,404))
                caught.exception.close()
        finally:
            server.shutdown();server.server_close();thread.join();app.executor.shutdown()

    def test_arbitrary_saved_paths_rejected(self):
        app=ResearchApp()
        with self.assertRaises(ResearchError): app.source('../../.env')
        app.executor.shutdown()

    def test_local_server_prevents_a_second_listener_on_the_same_port(self):
        app = ResearchApp(offline=True)
        self.addCleanup(app.executor.shutdown)
        with server_for(app, 0) as first:
            port = first.server_port
            with self.assertRaises(OSError), server_for(app, port):
                pass
            # Also protect the port from an older launcher using the default
            # ThreadingHTTPServer socket options.
            with self.assertRaises(OSError), ThreadingHTTPServer(('127.0.0.1', port), BaseHTTPRequestHandler):
                pass
        with server_for(app, port) as restarted:
            self.assertEqual(restarted.server_port, port)

    def test_launcher_uses_another_loopback_port_only_for_default_conflicts(self):
        app = ResearchApp(offline=True)
        self.addCleanup(app.executor.shutdown)
        with server_for(app, 0) as first, patch("econ_research.local_app.DEFAULT_PORT", first.server_port):
            with launch_server(app, None) as second:
                self.assertEqual(second.server_address[0], "127.0.0.1")
                self.assertNotEqual(second.server_port, first.server_port)
            with self.assertRaises(OSError):
                launch_server(app, first.server_port)

    def test_launcher_does_not_mask_other_socket_errors(self):
        app = ResearchApp(offline=True)
        self.addCleanup(app.executor.shutdown)
        with patch("econ_research.local_app.server_for", side_effect=OSError(24, "Too many open files")) as bind:
            with self.assertRaises(OSError):
                launch_server(app, None)
            bind.assert_called_once()

    def test_app_run_preserves_transformation_export_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);payload=self.payload();path,_=save_snapshot(payload,root/'data/snapshots')
            app=ResearchApp(root,offline=True);app.runs['saved']=path
            captured={}
            def export(data,run,output,**kwargs):
                output.mkdir(parents=True);captured.update(run)
            with patch('econ_research.local_app.export_outputs',side_effect=export):
                result=app.analyze(dict(mode='saved',run_id='saved',series_id='UNRATE',start=payload['query']['start'],
                                       end=payload['query']['end'],vintage='latest',calculation='mom_pp'))
            self.assertEqual(captured['derived_sha256'],digest(canonical(result['rows'])))
            self.assertEqual(captured['analysis']['transformations'],['mom_pp'])
            self.assertEqual(captured['derived_observations'],len(result['rows']))
            self.assertIn('openpyxl',captured['runtime_versions'])
            app.executor.shutdown()


if __name__=='__main__': unittest.main()
