import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from spatial_preview import render_svg


class SpatialPreviewTests(unittest.TestCase):
    def setUp(self):
        self.graph = {'spatial_memory_enabled': True,
                      'rooms': [{'id': 'COR', 'label': 'Koridor'}, {'id': 'ROOM', 'label': 'Oda'}],
                      'doors': [{'id': 'DOOR-1', 'room_a': 'COR', 'room_b': 'ROOM'}],
                      'camera_path': [{'frame': 0, 'x': 0, 'y': 0, 'room_id': 'COR'},
                                      {'frame': 5, 'x': 1, 'y': 2, 'room_id': 'ROOM'}]}

    def test_svg_contains_unique_door(self):
        svg = render_svg(self.graph)
        self.assertEqual(svg.count('DOOR-1'), 1)
        self.assertIn('polyline', svg)

    def test_escapes_untrusted_labels(self):
        self.graph['rooms'][0]['label'] = '<script>alert(1)</script>'
        svg = render_svg(self.graph)
        self.assertNotIn('<script>', svg)
        self.assertIn('&lt;script&gt;', svg)

    def test_disabled_does_not_show_rooms(self):
        self.graph['spatial_memory_enabled'] = False
        svg = render_svg(self.graph)
        self.assertNotIn('DOOR-1', svg)
        self.assertIn('Mekânsal hafıza kapalı', svg)

    def test_invalid_room_reference(self):
        self.graph['doors'][0]['room_b'] = 'UNKNOWN'
        with self.assertRaises(ValueError):
            render_svg(self.graph)

    def test_invalid_camera_path(self):
        self.graph['camera_path'][1]['x'] = float('nan')
        with self.assertRaises(ValueError):
            render_svg(self.graph)

    def test_no_camera_path(self):
        self.graph['camera_path'] = []
        self.assertIn('Henüz kamera konumu', render_svg(self.graph))


if __name__ == '__main__':
    unittest.main()
