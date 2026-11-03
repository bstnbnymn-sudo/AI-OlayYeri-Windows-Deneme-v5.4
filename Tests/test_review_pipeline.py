import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'AI-Engine'))
from review_pipeline import build_bundle,create_index,run

class PipelineTests(unittest.TestCase):
    def test_reject_missing_identity(self):
        with self.assertRaises(ValueError): build_bundle({'frames':[{}]},'.')
    def test_reject_no_frames(self):
        with self.assertRaises(ValueError): build_bundle({'source_video_sha256':'a'*64,'frames':[]},'.')
    def test_reject_wrong_frame_type(self):
        with self.assertRaises(ValueError): build_bundle({'source_video_sha256':'a'*64,'frames':'bad'},'.')
    def test_safe_html_index(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            create_index(Path(d),frame_count=2,line_count=3,track_count=1,motion_enabled=False)
            content=(Path(d)/'index.html').read_text()
            self.assertIn('otomatik kroki değildir',content)
            self.assertNotIn('motion_review.json',content)
    def test_run_rejects_different_output(self):
        with self.assertRaises(ValueError): run('/tmp/one/analysis.json','/tmp/two')

if __name__=='__main__': unittest.main()
