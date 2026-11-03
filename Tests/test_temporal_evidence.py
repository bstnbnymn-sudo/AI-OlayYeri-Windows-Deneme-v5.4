import importlib.util
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('temporal_evidence',Path(__file__).resolve().parents[1]/'AI-Engine'/'temporal_evidence.py')
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
H='a'*64

def row(id,frame,x):
    return dict(id=id,frame_index=frame,kind='line_evidence',x1=x,y1=.2,x2=x+.3,y2=.2)

def doc(rows):
    return dict(source_video_sha256=H,coordinate_system='normalized_image_xy',auto_approved=False,candidates=rows)

class TrackingTests(unittest.TestCase):
    def test_adjacent_matching(self):
        out=m.build_tracklets(doc([row('a',0,.1),row('b',1,.11)]))
        self.assertEqual(len(out['tracklets']),1)
        self.assertEqual(out['tracklets'][0]['review_status'],'pending')
        self.assertFalse(out['physical_identity_confirmed'])
    def test_distant_lines_separate(self):
        self.assertEqual(len(m.build_tracklets(doc([row('a',0,.1),row('b',1,.5)]))['tracklets']),2)
    def test_gap_separates(self):
        self.assertEqual(len(m.build_tracklets(doc([row('a',0,.1),row('b',4,.1)]))['tracklets']),2)
    def test_same_frame_never_match(self):
        self.assertEqual(len(m.build_tracklets(doc([row('a',0,.1),row('b',0,.1)]))['tracklets']),2)
    def test_duplicate_id_rejected(self):
        with self.assertRaises(ValueError):m.build_tracklets(doc([row('a',0,.1),row('a',1,.1)]))
    def test_bad_coordinates_rejected(self):
        with self.assertRaises(ValueError):m.build_tracklets(doc([row('a',0,-.1)]))
    def test_autoapproval_rejected(self):
        d=doc([]); d['auto_approved']=True
        with self.assertRaises(ValueError):m.build_tracklets(d)
    def test_deterministic(self):
        rows=[row('b',1,.11),row('a',0,.1)]
        self.assertEqual(m.build_tracklets(doc(rows)),m.build_tracklets(doc(list(reversed(rows)))))

if __name__=='__main__':unittest.main()
