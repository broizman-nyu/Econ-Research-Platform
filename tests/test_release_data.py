"""Reviewed series access and automatic release-family mappings."""
import json
import sys
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from econ_research.calendar import calendar_payload
from econ_research.catalog import indicators
from econ_research.release_series import PROFILES, RELEASE_MAP

class ReleaseDataTests(unittest.TestCase):
    def test_all_mappings_have_enabled_connectors_and_preserve_provider_definitions(self):
        catalog={r['id']:r for r in indicators()}
        for family,ids in RELEASE_MAP.items():
            for sid in ids:
                self.assertTrue(catalog[sid]['analysis_supported'],family+' '+sid)
        for sid,p in PROFILES.items():
            self.assertEqual(catalog[sid]['provider'],'FRED')
            self.assertEqual(catalog[sid]['units'],p['units'])
            self.assertEqual(catalog[sid]['frequency'],p['frequency'])
        self.assertEqual(PROFILES['IEABC']['domain'],'signed')
        self.assertEqual(PROFILES['WHLSLRIMSA']['frequency'],'Monthly, End of Period')
        self.assertNotIn('BOPBCA',PROFILES)  # discontinued series was rejected during discovery

    def test_future_instances_reuse_mapping_without_claiming_data_availability(self):
        from tempfile import TemporaryDirectory
        document=json.loads((ROOT/'metadata/CALENDAR_EVENTS.json').read_text(encoding='utf-8'))
        event=next(e for e in document['events'] if e['name']=='Producer Price Index')
        event.update(id='future-ppi',date='2027-02-15',reference_period='January 2027',
                     publication_status='scheduled',published_at=None,series_ids=[])
        with TemporaryDirectory() as temp:
            root=Path(temp);(root/'metadata').mkdir()
            (root/'metadata/CALENDAR_EVENTS.json').write_text(json.dumps(dict(schema_version=1,scope='Test',events=[event])))
            result=calendar_payload(root,[e['id'] for e in indicators()])['events'][0]
        self.assertEqual(result['series_ids'],['WPSFD4'])
        self.assertEqual(result['provider_data_status'],'unknown')
        self.assertIsNone(result['data_retrieved_at'])

if __name__=='__main__': unittest.main()
