import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from door_review import review_doors

HASH = 'a' * 64

class DoorReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.spatial = {'spatial_memory_enabled': True, 'doors': [
            {'id': 'D1', 'room_a': 'Hall', 'room_b': 'R1'},
            {'id': 'D2', 'room_a': 'R1', 'room_b': 'Hall'},
            {'id': 'D3', 'room_a': 'Hall', 'room_b': 'R2'}]}
        self.proposals = {'source_video_sha256': HASH, 'proposals': [{'proposal_id': 'P1', 'door_a': 'D1', 'door_b': 'D2'}]}
        self.decisions = {'source_video_sha256': HASH, 'decisions': [{'proposal_id': 'P1', 'decision': 'same_door'}]}

    def run_review(self):
        for name, obj in [('s.json', self.spatial), ('p.json', self.proposals), ('d.json', self.decisions)]:
            (self.base / name).write_text(json.dumps(obj), encoding='utf-8')
        return review_doors(*(self.base / name for name in ['s.json', 'p.json', 'd.json', 'o.json']))

    def test_same_door_review_does_not_merge(self):
        result = self.run_review()
        self.assertFalse(result['automatic_door_merge'])
        self.assertEqual(result['door_reviews'][0]['status'], 'confirmed_candidate')
        self.assertEqual(len(self.spatial['doors']), 3)

    def test_conflicting_endpoints_rejected(self):
        self.proposals['proposals'][0]['door_b'] = 'D3'
        with self.assertRaises(ValueError): self.run_review()

    def test_disabled_module_rejected(self):
        self.spatial['spatial_memory_enabled'] = False
        with self.assertRaises(ValueError): self.run_review()

    def test_hash_mismatch_rejected(self):
        self.decisions['source_video_sha256'] = 'b' * 64
        with self.assertRaises(ValueError): self.run_review()

    def test_duplicate_decisions_rejected(self):
        self.decisions['decisions'].append(dict(self.decisions['decisions'][0]))
        with self.assertRaises(ValueError): self.run_review()

    def test_unsure_is_pending(self):
        self.decisions['decisions'] = []
        self.assertEqual(self.run_review()['door_reviews'][0]['status'], 'needs_review')

if __name__ == '__main__': unittest.main()
