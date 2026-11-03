import importlib.util
import pathlib
import tempfile
import json
import unittest

p = pathlib.Path(__file__).resolve().parents[1] / 'AI-Engine' / 'reviewed_place_graph.py'
spec = importlib.util.spec_from_file_location('reviewed_place_graph', p)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
DIGEST = 'a' * 64

class GraphTests(unittest.TestCase):
    def setUp(self):
        self.analysis = {'source_video_sha256': DIGEST, 'frames': [{}, {}, {}]}
        self.review = {'source_video_sha256': DIGEST, 'candidates': [
            {'from_frame': 0, 'to_frame': 2, 'review_decision': 'same_place', 'confirmed_same_place': True}]}
    def test_opt_out(self):
        self.assertEqual(m.build_graph({}, {}, enabled=False)['edges'], [])
    def test_reviewed_not_merged(self):
        g = m.build_graph(self.analysis, self.review, enabled=True)
        self.assertFalse(g['auto_merge'])
        self.assertFalse(g['transitive_inference'])
        self.assertFalse(g['edges'][0]['physical_door_identity_confirmed'])
    def test_digest_mismatch(self):
        self.review['source_video_sha256'] = 'b' * 64
        with self.assertRaises(ValueError): m.build_graph(self.analysis, self.review, enabled=True)
    def test_duplicate_rejected(self):
        self.review['candidates'].append(dict(self.review['candidates'][0]))
        with self.assertRaises(ValueError): m.build_graph(self.analysis, self.review, enabled=True)
    def test_inconsistent_decision_rejected(self):
        self.review['candidates'][0]['review_decision'] = 'unsure'
        with self.assertRaises(ValueError): m.build_graph(self.analysis, self.review, enabled=True)
    def test_invalid_frame_rejected(self):
        self.review['candidates'][0]['to_frame'] = 5
        with self.assertRaises(ValueError): m.build_graph(self.analysis, self.review, enabled=True)
    def test_export_opt_out_without_files(self):
        with tempfile.TemporaryDirectory() as d:
            output = pathlib.Path(d) / 'graph.json'
            m.export_graph('missing', 'missing', output, enabled=False)
            self.assertFalse(json.loads(output.read_text())['spatial_memory_enabled'])
    def test_export_enabled(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            a, b, o = d/'analysis.json', d/'review.json', d/'out.json'
            a.write_text(json.dumps(self.analysis))
            b.write_text(json.dumps(self.review))
            m.export_graph(a, b, o, enabled=True)
            self.assertEqual(len(json.loads(o.read_text())['edges']), 1)

if __name__ == '__main__': unittest.main()
