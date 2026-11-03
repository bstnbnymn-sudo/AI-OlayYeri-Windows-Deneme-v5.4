import copy
import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).resolve().parents[1] / 'AI-Engine' / 'sketch_proposals.py'
spec = importlib.util.spec_from_file_location('sketch_proposals', path)
p = importlib.util.module_from_spec(spec); spec.loader.exec_module(p)
HASH = 'a'*64

def sample():
    return {'schema_version':1,'source_video_sha256':HASH,'coordinate_system':'normalized_schematic_xy',
            'not_a_measured_floorplan':True,'candidates':[{'id':'wall-1','kind':'wall','x1':.1,'y1':.2,'x2':.8,'y2':.2,'source_frames':[3,9]}]}
class ProposalTests(unittest.TestCase):
    def test_review_defaults_pending(self):
        s=sample(); self.assertEqual(p.apply_review(s,p.decisions_template(s))['items'],[])
    def test_explicit_approval(self):
        s=sample(); d=p.decisions_template(s); d['decisions'][0]['decision']='approved'
        items=p.apply_review(s,d)['items']; self.assertEqual(len(items),1); self.assertTrue(items[0]['VerifiedByHuman'])
        self.assertEqual(len(p.apply_review(s,d,{'items':items})['items']),1)
    def test_reject(self):
        s=sample(); d=p.decisions_template(s); d['decisions'][0]['decision']='rejected'
        self.assertEqual(p.export_approved(s,d)['items'],[])
    def test_source_mismatch(self):
        s=sample(); d=p.decisions_template(s); d['source_video_sha256']='b'*64
        with self.assertRaises(ValueError): p.apply_review(s,d)
    def test_duplicate_candidate(self):
        s=sample(); s['candidates'].append(copy.deepcopy(s['candidates'][0]))
        with self.assertRaises(ValueError): p.validate_proposals(s)
    def test_invalid_coordinate(self):
        s=sample(); s['candidates'][0]['x1']=float('nan')
        with self.assertRaises(ValueError): p.validate_proposals(s)
    def test_missing_evidence(self):
        s=sample(); s['candidates'][0]['source_frames']=[]
        with self.assertRaises(ValueError): p.validate_proposals(s)
    def test_unknown_decision(self):
        s=sample(); d=p.decisions_template(s); d['decisions'][0]['decision']='maybe'
        with self.assertRaises(ValueError): p.apply_review(s,d)
    def test_input_unchanged(self):
        s=sample(); d=p.decisions_template(s); d['decisions'][0]['decision']='approved'; before=copy.deepcopy(s)
        p.apply_review(s,d); self.assertEqual(s,before)
    def test_repeated_review_id(self):
        s=sample(); d=p.decisions_template(s); d['decisions'].append(d['decisions'][0].copy())
        with self.assertRaises(ValueError): p.apply_review(s,d)
    def test_unapproved_not_exported(self):
        s=sample(); self.assertEqual(p.export_approved(s,p.decisions_template(s))['items'],[])
if __name__=='__main__': unittest.main()
