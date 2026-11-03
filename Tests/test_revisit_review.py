import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('revisit_review', Path(__file__).resolve().parents[1] / 'AI-Engine' / 'revisit_review.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class RevisitReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        (self.folder / 'analysis.json').write_text(json.dumps({'source_video_sha256': 'abc', 'frames': [{'file': 'a.jpg'}, {'file': 'b.jpg'}]}))
        (self.folder / 'revisit_candidates.json').write_text(json.dumps({'source_video_sha256': 'abc', 'candidates': [{'from_frame': 0, 'to_frame': 1, 'geometric_inliers': 20}]}))

    def decision(self, decision='same_place'):
        path = self.folder / 'decisions.json'
        path.write_text(json.dumps({'source_video_sha256': 'abc', 'decisions': [{'from_frame': 0, 'to_frame': 1, 'decision': decision}]}))
        return path

    def test_html_contains_frames_and_export(self):
        content = mod.create_review(self.folder).read_text()
        self.assertIn('a.jpg', content)
        self.assertIn('b.jpg', content)
        self.assertIn('revisit_decisions.json', content)

    def test_approval_does_not_merge(self):
        item = mod.apply_decisions(self.folder, self.decision())['candidates'][0]
        self.assertTrue(item['confirmed_same_place'])
        self.assertFalse(item['automatic_room_or_door_merge'])

    def test_different_place(self):
        item = mod.apply_decisions(self.folder, self.decision('different_place'))['candidates'][0]
        self.assertFalse(item['confirmed_same_place'])

    def test_unknown_decision_rejected(self):
        with self.assertRaises(ValueError):
            mod.apply_decisions(self.folder, self.decision('merge_everything'))

    def test_sha_mismatch_rejected(self):
        self.decision()
        p = self.folder / 'decisions.json'
        obj = json.loads(p.read_text()); obj['source_video_sha256'] = 'wrong'; p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError):
            mod.apply_decisions(self.folder, p)

    def test_unsafe_filename_rejected(self):
        p = self.folder / 'analysis.json'
        obj = json.loads(p.read_text()); obj['frames'][0]['file'] = '../secret.jpg'; p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError):
            mod.create_review(self.folder)


if __name__ == '__main__':
    unittest.main()
