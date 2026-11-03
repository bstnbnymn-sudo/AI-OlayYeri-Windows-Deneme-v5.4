import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from sketch_bridge import build_sketch
H = 'a'*64

def data():
    return {'source_video_sha256': H, 'frames': [{}, {}, {}], 'annotations': [
        {'frame_index': 0, 'x': .1, 'y': .2, 'kind': 'object_hint', 'confirmed_object_id': 'OBJ-1'},
        {'frame_index': 1, 'x': .3, 'y': .4, 'kind': 'object_hint', 'confirmed_object_id': 'OBJ-1'},
        {'frame_index': 2, 'x': .5, 'y': .6, 'kind': 'object_hint'}]}

class SketchBridgeTests(unittest.TestCase):
    def test_deduplicated(self):
        result = build_sketch(data())
        self.assertEqual(len(result['objects']), 1)
        self.assertEqual(result['objects'][0]['observation_count'], 2)
        self.assertEqual(result['objects'][0]['source_frame_indices'], [0, 1])
        self.assertEqual(len(result['unresolved_observations']), 1)
        self.assertIsNone(result['objects'][0]['position'])
    def test_manual_placement(self):
        result = build_sketch(data(), {'OBJ-1': {'x': .25, 'y': .75}})
        self.assertEqual(result['objects'][0]['placement_status'], 'manual_unscaled')
    def test_unknown_identity_rejected(self):
        with self.assertRaises(ValueError): build_sketch(data(), {'OBJ-2': {'x': .2, 'y': .3}})
    def test_invalid_coordinates_rejected(self):
        for x in (-1, 2, float('nan'), '0.2', True):
            with self.subTest(x=x), self.assertRaises(ValueError):
                build_sketch(data(), {'OBJ-1': {'x': x, 'y': .3}})
    def test_invalid_hash_rejected(self):
        d = data(); d['source_video_sha256'] = 'bad'
        with self.assertRaises(ValueError): build_sketch(d)

if __name__ == '__main__': unittest.main()
