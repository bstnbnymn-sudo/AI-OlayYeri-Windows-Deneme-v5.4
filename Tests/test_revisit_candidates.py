import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from revisit_candidates import find_revisits, run

class RevisitTests(unittest.TestCase):
    def test_disabled_without_directory(self):
        self.assertEqual(run('/missing', enabled=False)['candidates'], [])

    def test_invalid_threshold(self):
        with self.assertRaises(ValueError):
            find_revisits('/missing', min_inliers=2)

    def test_reject_path_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, 'analysis.json').write_text(json.dumps({'frames': [{'file': '../outside.jpg'}]}))
            with self.assertRaises(ValueError):
                find_revisits(td)

    def test_empty_frames(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, 'analysis.json').write_text(json.dumps({'source_video_sha256': 'abc', 'frames': []}))
            result = find_revisits(td)
            self.assertEqual(result['candidates'], [])
            self.assertEqual(result['source_video_sha256'], 'abc')
            self.assertTrue(Path(td, 'revisit_candidates.json').exists())

    def test_resource_cap(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, 'analysis.json').write_text(json.dumps({'frames': [{'file': 'x.jpg'}] * 3}))
            with self.assertRaises(ValueError):
                find_revisits(td, max_frames=2)

    def test_same_image_nonadjacent_is_review_only(self):
        import cv2
        import numpy as np
        with tempfile.TemporaryDirectory() as td:
            rng = np.random.default_rng(12)
            image = rng.integers(0, 255, (400, 400), dtype=np.uint8)
            for n in range(5):
                cv2.imwrite(str(Path(td, f'f{n}.png')), image)
            Path(td, 'analysis.json').write_text(json.dumps({'frames': [{'file': f'f{n}.png'} for n in range(5)]}))
            result = find_revisits(td, min_separation=4)
            self.assertTrue(result['candidates'])
            self.assertTrue(all(x['status'] == 'needs_review' and not x['confirmed_same_place'] for x in result['candidates']))

if __name__ == '__main__':
    unittest.main()
