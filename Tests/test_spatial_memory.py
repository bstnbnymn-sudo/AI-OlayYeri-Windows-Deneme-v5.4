import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"AI-Engine"))
from spatial_memory import SpatialMemory

class SpatialTests(unittest.TestCase):
    def setUp(self):
        self.m=SpatialMemory(); self.m.add_room("hall"); self.m.add_room("room")
    def test_same_door_reverse_transition(self):
        self.m.add_door("D1","hall","room",12)
        self.m.record_transition("D1","hall","room",15)
        self.m.record_transition("D1","room","hall",90)
        self.assertEqual(len(self.m.doors),1)
        self.assertEqual(len(self.m.transitions),2)
    def test_repeat_door_evidence(self):
        self.m.add_door("D1","hall","room",12)
        self.m.add_door("D1","room","hall",90)
        self.assertEqual(self.m.doors["D1"]["evidence"],[12,90])
    def test_conflicting_door_rejected(self):
        self.m.add_room("other")
        self.m.add_door("D1","hall","room")
        with self.assertRaises(ValueError): self.m.add_door("D1","hall","other")
    def test_disabled_does_not_record(self):
        self.m.enabled=False
        self.assertIsNone(self.m.add_door("D1","hall","room"))
        self.assertEqual(self.m.doors,{})
    def test_proposals_do_not_merge(self):
        p=self.m.propose_match("D2","D1",0.92,[12,90])
        self.assertEqual(p["status"],"needs_review")
        self.assertEqual(self.m.doors,{})
    def test_export_unscaled(self):
        self.assertEqual(self.m.export()["coordinate_system"],"unscaled_local_2d")
if __name__ == '__main__': unittest.main()
