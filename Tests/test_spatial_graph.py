import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "AI-Engine"))
from spatial_memory import SpatialMemory
from spatial_graph import make_graph, validate_path

class GraphTests(unittest.TestCase):
    def setUp(self):
        self.m = SpatialMemory()
        self.m.add_room("COR", "Koridor")
        self.m.add_room("R1", "Oda")
        self.m.add_door("D1", "COR", "R1")

    def test_return_uses_one_door(self):
        self.m.record_transition("D1", "COR", "R1", 10)
        self.m.record_transition("D1", "R1", "COR", 30)
        graph = make_graph(self.m)
        self.assertEqual(len(graph["doors"]), 1)
        self.assertEqual(len(graph["transitions"]), 2)

    def test_path(self):
        graph = make_graph(self.m, [{"frame": 0, "x": 0, "y": 1, "room_id": "COR"}])
        self.assertEqual(graph["camera_path"][0]["room_id"], "COR")

    def test_reject_duplicate_frame(self):
        with self.assertRaises(ValueError):
            validate_path([{"frame": 1, "x": 0, "y": 0}, {"frame": 1, "x": 1, "y": 0}])

    def test_reject_nan(self):
        with self.assertRaises(ValueError):
            validate_path([{"frame": 0, "x": float("nan"), "y": 0}])

    def test_reject_unknown_room(self):
        with self.assertRaises(ValueError):
            make_graph(self.m, [{"frame": 0, "x": 0, "y": 0, "room_id": "BAD"}])

    def test_disabled_is_empty(self):
        self.m.enabled = False
        graph = make_graph(self.m)
        self.assertEqual(graph["doors"], [])
        self.assertEqual(graph["camera_path"], [])

if __name__ == "__main__": unittest.main()
