import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'AI-Engine'))
from identity_review import apply_decisions,render_review
class ReviewTests(unittest.TestCase):
 def setUp(self):
  self.ann={'source_video_sha256':'a'*64,'frames':[{}, {}, {}], 'annotations':[{'frame_index':i,'kind':'object_hint','x':.5,'y':.5} for i in range(3)]}
  self.cand={'source_video_sha256':'a'*64,'candidate_pairs':[{'annotation_a':0,'annotation_b':1},{'annotation_a':1,'annotation_b':2}]}
 def decisions(self,items):return {'source_video_sha256':'a'*64,'decisions':[{'annotation_a':a,'annotation_b':b,'decision':d} for a,b,d in items]}
 def test_review(self):self.assertIn('Kararları JSON',render_review(self.ann,self.cand))
 def test_same(self):
  r=apply_decisions(self.ann,self.cand,self.decisions([(0,1,'same')]))
  self.assertEqual(r['annotations'][0]['confirmed_object_id'],r['annotations'][1]['confirmed_object_id'])
  self.assertNotIn('confirmed_object_id',r['annotations'][2])
 def test_different(self):
  r=apply_decisions(self.ann,self.cand,self.decisions([(0,1,'different')]))
  self.assertNotIn('confirmed_object_id',r['annotations'][0])
 def test_conflict(self):
  with self.assertRaises(ValueError):apply_decisions(self.ann,self.cand,self.decisions([(0,1,'different'),(1,2,'same'),(0,1,'same')]))
 def test_hash(self):
  self.cand['source_video_sha256']='b'*64
  with self.assertRaises(ValueError):render_review(self.ann,self.cand)
if __name__=='__main__':unittest.main()
