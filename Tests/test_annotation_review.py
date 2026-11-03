import importlib.util
import pathlib
import unittest

path=pathlib.Path(__file__).resolve().parents[1]/'AI-Engine'/'annotation_review.py'
spec=importlib.util.spec_from_file_location('annotation_review',path)
mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
SHA='a'*64
ANALYSIS={'source_video_sha256':SHA,'frames':[{'time_seconds':1.0}]}
DOC={'source_video_sha256':SHA,'coordinate_system':'normalized_image_xy','not_a_floorplan':True,
     'annotations':[{'frame_index':0,'time_seconds':1.0,'kind':'door_hint','x':0.2,'y':0.3,'note':'test'}]}
class ReviewTests(unittest.TestCase):
    def test_valid(self):
        r=mod.validate(ANALYSIS,DOC); self.assertEqual(len(r['hints']),1); self.assertEqual(r['automatic_floorplan_items'],[])
    def test_digest(self):
        with self.assertRaises(ValueError): mod.validate(ANALYSIS,{**DOC,'source_video_sha256':'b'*64})
    def test_coordinates(self):
        for value in (-0.1,1.1,float('nan'),True):
            with self.subTest(value=value),self.assertRaises(ValueError):
                mod.validate(ANALYSIS,{**DOC,'annotations':[{**DOC['annotations'][0],'x':value}]})
    def test_no_floorplan_claim(self):
        with self.assertRaises(ValueError): mod.validate(ANALYSIS,{**DOC,'not_a_floorplan':False})
    def test_frame(self):
        with self.assertRaises(ValueError): mod.validate(ANALYSIS,{**DOC,'annotations':[{**DOC['annotations'][0],'frame_index':3}]})
    def test_review(self):
        r=mod.validate(ANALYSIS,DOC)
        approved=mod.apply_decisions(r,{'source_video_sha256':SHA,'decisions':[{'id':'hint-00000','decision':'approved'}]})
        self.assertEqual(approved['hints'][0]['decision'],'approved'); self.assertEqual(approved['automatic_floorplan_items'],[])
    def test_duplicate_review(self):
        r=mod.validate(ANALYSIS,DOC); entry={'id':'hint-00000','decision':'approved'}
        with self.assertRaises(ValueError): mod.apply_decisions(r,{'source_video_sha256':SHA,'decisions':[entry,entry]})
    def test_html_escaping(self):
        r=mod.validate(ANALYSIS,{**DOC,'annotations':[{**DOC['annotations'][0],'note':'<script>alert(1)</script>'}]})
        self.assertNotIn('<script>alert(1)</script>',mod.review_page(r))
if __name__=='__main__': unittest.main()
