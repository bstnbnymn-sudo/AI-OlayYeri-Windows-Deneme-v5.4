import importlib.util
import pathlib
import unittest

p=pathlib.Path(__file__).resolve().parents[1]/'AI-Engine'/'camera_motion.py'
spec=importlib.util.spec_from_file_location('camera_motion',p)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class CameraMotionTests(unittest.TestCase):
    def test_invalid(self):
        with self.assertRaises(ValueError): m.estimate_pair(None,None)
    def test_empty_frame(self):
        import numpy as np
        r=m.estimate_pair(np.zeros((128,128),dtype='uint8'),np.zeros((128,128),dtype='uint8'))
        self.assertEqual(r['status'],'insufficient_evidence')
        self.assertFalse(r['physical_loop_closure_confirmed'])
    def test_matching_texture(self):
        import numpy as np
        rng=np.random.default_rng(12)
        frame=rng.integers(0,256,(240,320),dtype='uint8')
        r=m.estimate_pair(frame,frame.copy())
        self.assertEqual(r['status'],'candidate_for_review')
        self.assertGreaterEqual(r['inliers'],12)
        self.assertFalse(r['metric_pose_available'])
    def test_document_validation(self):
        with self.assertRaises(ValueError): m.analyze_frames({'frames':[]},'.')

if __name__=='__main__': unittest.main()
