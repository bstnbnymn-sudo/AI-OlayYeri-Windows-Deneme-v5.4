import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from sketch_door_sync import sync_sketch_doors
H = 'a' * 64


def door(identity, x=.3, y=.4):
    return {'Kind': 'door', 'DoorId': identity, 'X1': x, 'Y1': y, 'X2': x, 'Y2': y}


class SketchDoorSyncTests(unittest.TestCase):
    def setUp(self):
        self.graph = {'spatial_memory_enabled': True, 'source_video_sha256': H,
                      'doors': [{'id': 'D1', 'room_a': 'Hall', 'room_b': 'Room'}],
                      'door_merge_history': [{'removed': 'D2', 'kept': 'D1',
                                              'source_video_sha256': H, 'review_required': True}]}
        self.sketch = {'source_video_sha256': H,
                       'items': [{'Kind': 'wall', 'X1': 0, 'X2': 1, 'Y1': 0, 'Y2': 0},
                                 door('D1'), door('D2')]}

    def test_duplicate_merged_and_wall_preserved(self):
        old = copy.deepcopy(self.sketch)
        result, report = sync_sketch_doors(self.sketch, self.graph)
        self.assertEqual(len(result['items']), 2)
        self.assertEqual(result['items'][1]['DoorId'], 'D1')
        self.assertEqual(result['items'][0], old['items'][0])
        self.assertEqual(self.sketch, old)
        self.assertEqual(report['merged_duplicate_marks'], 1)

    def test_conflicting_coordinates_cannot_silently_collapse(self):
        self.sketch['items'][2] = door('D2', .7, .6)
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            sync_sketch_doors(self.sketch, self.graph)

    def test_unreviewed_alias_rejected(self):
        self.graph['door_merge_history'] = []
        with self.assertRaisesRegex(ValueError, 'not present'):
            sync_sketch_doors(self.sketch, self.graph)

    def test_disabled_graph_rejected(self):
        self.graph['spatial_memory_enabled'] = False
        with self.assertRaises(ValueError): sync_sketch_doors(self.sketch, self.graph)

    def test_wrong_video_rejected(self):
        self.sketch['source_video_sha256'] = 'b'*64
        with self.assertRaises(ValueError): sync_sketch_doors(self.sketch, self.graph)

    def test_cycle_rejected(self):
        self.graph['door_merge_history'].append({'removed': 'D1', 'kept': 'D2',
                                                  'source_video_sha256': H, 'review_required': True})
        with self.assertRaisesRegex(ValueError, 'Cycle'):
            sync_sketch_doors(self.sketch, self.graph)

    def test_chain_merged(self):
        self.graph['door_merge_history'].append({'removed': 'D3', 'kept': 'D2',
                                                  'source_video_sha256': H, 'review_required': True})
        self.sketch['items'].append(door('D3'))
        out, stats = sync_sketch_doors(self.sketch, self.graph)
        self.assertEqual(len(out['items']), 2)
        self.assertEqual(stats['merged_duplicate_marks'], 2)

    def test_invalid_untrusted_coordinate_rejected(self):
        self.sketch['items'][1]['X1'] = float('nan')
        with self.assertRaisesRegex(ValueError, 'coordinate'):
            sync_sketch_doors(self.sketch, self.graph)

    def test_legacy_key_casing(self):
        self.sketch['Items'] = self.sketch.pop('items')
        out, _ = sync_sketch_doors(self.sketch, self.graph)
        self.assertEqual(len(out['Items']), 2)

    def test_idempotence(self):
        first, _ = sync_sketch_doors(self.sketch, self.graph)
        again, stats = sync_sketch_doors(first, self.graph)
        self.assertEqual(again, first)
        self.assertFalse(stats['canonicalized'])

    def test_cli_writes_separate_result(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            sk, gr, out = (root / n for n in ('sketch.json', 'graph.json', 'out.json'))
            sk.write_text(json.dumps(self.sketch)); gr.write_text(json.dumps(self.graph))
            module = Path(__file__).resolve().parents[1] / 'AI-Engine' / 'sketch_door_sync.py'
            proc = subprocess.run([sys.executable, str(module), str(sk), str(gr), str(out)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(len(json.loads(out.read_text())['items']), 2)
            self.assertEqual(len(json.loads(sk.read_text())['items']), 3)


if __name__ == '__main__': unittest.main()
