import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
import cv2
import numpy as np

MODULE = Path(__file__).resolve().parents[1] / 'AI-Engine' / 'image_candidates.py'
spec=importlib.util.spec_from_file_location('image_candidates', MODULE)
mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)

class ImageCandidateTests(unittest.TestCase):
    def test_blank_frame_has_no_candidates(self):
        self.assertEqual(mod.extract_lines(np.zeros((200,200,3),dtype=np.uint8)),[])
    def test_synthetic_line_returns_normalized_unverified(self):
        img=np.zeros((240,320,3),dtype=np.uint8)
        cv2.line(img,(20,80),(300,80),(255,255,255),3)
        result=mod.extract_lines(img)
        self.assertTrue(result)
        self.assertTrue(all(0<=v<=1 for r in result for v in r.values()))
    def test_analysis_to_candidates_and_html(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            img=np.zeros((240,320,3),dtype=np.uint8)
            cv2.line(img,(10,100),(300,100),(255,255,255),3)
            cv2.imwrite(str(p/'frame_0000.jpg'),img)
            analysis={'source_video_sha256':'a'*64,'frames':[{'file':'frame_0000.jpg','time_seconds':0}]}
            doc=mod.build_review_candidates(analysis,p)
            self.assertTrue(doc['candidates'])
            self.assertFalse(doc['auto_approved'])
            self.assertEqual(doc['coordinate_system'],'normalized_image_xy')
            self.assertTrue(all(x['review_status']=='pending' for x in doc['candidates']))
            mod.save_review_html(doc,p/'review.html')
            self.assertIn('Turuncu', (p/'review.html').read_text())
    def test_reject_path_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                mod.build_review_candidates({'source_video_sha256':'a'*64,'frames':[{'file':'../bad.jpg'}]},d)
    def test_reject_invalid_limits(self):
        with self.assertRaises(ValueError): mod.extract_lines(np.zeros((100,100),dtype=np.uint8),max_lines=0)

if __name__=='__main__': unittest.main()
