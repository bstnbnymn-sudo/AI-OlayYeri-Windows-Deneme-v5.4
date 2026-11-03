import sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'AI-Engine'))
from identity_candidates import suggest_candidates
class CandidateTests(unittest.TestCase):
    def test_repeat_suggested_but_not_merged(self):
        import cv2,numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            rng=np.random.default_rng(14)
            img=rng.integers(0,256,(300,300),dtype=np.uint8)
            cv2.imwrite(str(Path(tmp)/'a.png'),img)
            cv2.imwrite(str(Path(tmp)/'b.png'),img)
            data={'source_video_sha256':'a'*64,'frames':[{'image_path':'a.png'},{'image_path':'b.png'}],
                  'annotations':[{'frame_index':0,'kind':'object_hint','x':.5,'y':.5},
                                 {'frame_index':1,'kind':'object_hint','x':.5,'y':.5}]}
            result=suggest_candidates(data,tmp)
            self.assertEqual(len(result['candidate_pairs']),1)
            self.assertFalse(result['candidate_pairs'][0]['identity_confirmed'])
    def test_invalid_hash_rejected(self):
        with self.assertRaises(ValueError): suggest_candidates({'source_video_sha256':'bad','annotations':[]},'.')
if __name__=='__main__': unittest.main()
