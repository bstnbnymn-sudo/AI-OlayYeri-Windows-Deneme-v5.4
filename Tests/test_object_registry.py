import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from object_registry import build_registry

class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.data = {'source_video_sha256': 'a'*64, 'frames': [{}, {}, {}], 'annotations': [
            {'frame_index': 0, 'kind': 'object_hint', 'x': .2, 'y': .3, 'confirmed_object_id': 'table_1'},
            {'frame_index': 2, 'kind': 'object_hint', 'x': .7, 'y': .4, 'confirmed_object_id': 'table_1'},
            {'frame_index': 1, 'kind': 'object_hint', 'x': .4, 'y': .5}]}
    def test_confirmed_repeat_single_object(self):
        result = build_registry(self.data)
        self.assertEqual(len(result['objects']), 1)
        self.assertEqual(len(result['objects'][0]['observations']), 2)
        self.assertEqual(len(result['unresolved_observations']), 1)
    def test_conflicting_type_rejected(self):
        self.data['annotations'][1]['kind'] = 'door_hint'
        with self.assertRaises(ValueError): build_registry(self.data)
    def test_invalid_hash_rejected(self):
        self.data['source_video_sha256'] = 'x'
        with self.assertRaises(ValueError): build_registry(self.data)

if __name__ == '__main__': unittest.main()
