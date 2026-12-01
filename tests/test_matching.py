import importlib.util
from pathlib import Path
import unittest
import json
spec=importlib.util.spec_from_file_location('matching',Path(__file__).parents[1]/'custom_components/public_ev_charging_nl/matching.py')
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

def feature(i, address='Example Street 16', xy=(5.001,52.001), operator='LMS', ts=1776879651):
    return {'id':i,'geometry':{'coordinates':list(xy)},'properties':{'address':address,'cpo_id':operator,'last_updated':ts,'availabilities':[{'available':1,'total':2}]}}
def parse(*fs): return m.parse({'type':'FeatureCollection','features':list(fs)})
class Tests(unittest.TestCase):
    def test_migration(self):
        records={}; old=feature('NL-LMS-TEST-OLD'); new=feature('NL-TCB-TEST-NEW','16 Example Street',operator='TCB',ts='2026-12-01T01:17:14Z')
        m.reconcile(records,parse(old),True); uid=next(iter(records)); live=m.reconcile(records,parse(old,new),True)
        self.assertEqual(len(records),1); self.assertEqual(live[uid]['ndw_id'],new['id']); self.assertTrue(records[uid]['selected']); self.assertEqual(records[uid]['previous_ndw_ids'],[old['id']]); self.assertEqual(len(m.reconcile(records,parse(old,new))),1)
    def test_missing_return(self):
        records={}; f=feature('old'); m.reconcile(records,parse(f),True); uid=next(iter(records)); self.assertEqual(m.reconcile(records,{}),{}); self.assertIn(uid,m.reconcile(records,parse(f)))
    def test_distinct_same_address(self):
        records={}; m.reconcile(records,parse(feature('a','Example Avenue 27',(5.002,52.002)),feature('b','Example Avenue 27',(5.00261,52.002064))),True); self.assertEqual(len(records),2)
    def test_manual(self):
        records={}; m.reconcile(records,parse(feature('a')),False); self.assertFalse(next(iter(records.values()))['selected'])
    def test_ambiguous(self):
        records={}; m.reconcile(records,parse(feature('a')),True); live=m.reconcile(records,parse(feature('b'),feature('c')),True); self.assertEqual(live,{}); self.assertEqual(len(records),1)
    def test_initial_overlap(self):
        records={}; live=m.reconcile(records,parse(feature('old'),feature('new','16 Example Street',operator='TCB',ts='2026-12-01T01:17:14Z')),True); self.assertEqual(len(records),1); self.assertEqual(next(iter(live.values()))['ndw_id'],'new')
    def test_old_fixture(self):
        data=json.loads((Path(__file__).parent/'old.json').read_text()); features=m.parse(data); self.assertEqual(len(features),23); self.assertTrue(all(f['last_updated'] for f in features.values()))
    def test_bad_availability(self):
        f=feature('x'); f['properties']['availabilities']=[{'available':3,'total':2}]; self.assertIsNone(parse(f)['x']['available'])
if __name__=='__main__': unittest.main()
