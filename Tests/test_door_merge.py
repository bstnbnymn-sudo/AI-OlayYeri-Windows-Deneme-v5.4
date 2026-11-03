import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from door_merge import merge_confirmed_door, undo_merge
H = 'a' * 64

class DoorMergeTests(unittest.TestCase):
    def setUp(self):
        self.graph = {'spatial_memory_enabled': True, 'doors': [
            {'id': 'D1', 'room_a': 'Hall', 'room_b': 'Room', 'evidence': ['f10'], 'verified': True},
            {'id': 'D2', 'room_a': 'Room', 'room_b': 'Hall', 'evidence': ['f40'], 'verified': False},
            {'id': 'D3', 'room_a': 'Hall', 'room_b': 'Other', 'evidence': []}],
            'transitions': [{'door_id': 'D1', 'from': 'Hall', 'to': 'Room', 'frame': 10},
                            {'door_id': 'D2', 'from': 'Room', 'to': 'Hall', 'frame': 40}]}
        self.review = {'spatial_memory_enabled': True, 'source_video_sha256': H,
                       'door_reviews': [{'proposal_id': 'P1', 'door_a': 'D1', 'door_b': 'D2',
                                         'decision': 'same_door', 'status': 'confirmed_candidate'}]}
    def merge(self):
        return merge_confirmed_door(self.graph, self.review, 'P1', 'D1', H)
    def test_merge_rewires_both_directions(self):
        result, _ = self.merge()
        self.assertEqual(len(result['doors']), 2)
        self.assertEqual([t['door_id'] for t in result['transitions']], ['D1', 'D1'])
    def test_evidence_and_uncertainty(self):
        result, _ = self.merge()
        self.assertEqual(result['doors'][0]['evidence'], ['f10', 'f40'])
        self.assertFalse(result['doors'][0]['verified'])
    def test_original_unchanged_and_undo(self):
        original = copy.deepcopy(self.graph)
        result, snapshot = self.merge()
        self.assertEqual(self.graph, original)
        self.assertEqual(undo_merge(result, snapshot), original)
    def test_undo_rejects_modified_graph(self):
        result, snapshot = self.merge()
        result['doors'].append({'id': 'D4'})
        with self.assertRaises(ValueError): undo_merge(result, snapshot)
    def test_unreviewed_rejected(self):
        self.review['door_reviews'][0]['status'] = 'needs_review'
        with self.assertRaises(ValueError): self.merge()
    def test_endpoint_conflict_rejected(self):
        self.graph['doors'][1]['room_b'] = 'Other'
        with self.assertRaises(ValueError): self.merge()
    def test_disabled_rejected(self):
        self.graph['spatial_memory_enabled'] = False
        with self.assertRaises(ValueError): self.merge()
    def test_hash_mismatch_rejected(self):
        with self.assertRaises(ValueError): merge_confirmed_door(self.graph, self.review, 'P1', 'D1', 'b'*64)
    def test_bad_keep_id_rejected(self):
        with self.assertRaises(ValueError): merge_confirmed_door(self.graph, self.review, 'P1', 'D3', H)
    def test_invalid_transition_rejected(self):
        self.graph['transitions'][1]['to'] = 'Other'
        with self.assertRaises(ValueError): self.merge()

if __name__ == '__main__': unittest.main()
