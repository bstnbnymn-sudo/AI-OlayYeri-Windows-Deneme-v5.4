import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

spec = importlib.util.spec_from_file_location("project_archive", Path(__file__).resolve().parents[1] / "AI-Engine" / "project_archive.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
HASH = "a" * 64

class ProjectArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "project.aiok"
        self.components = {"sketch.json": {"Version": 2, "Items": []}, "spatial_graph.json": {"source_video_sha256": HASH, "doors": []}}

    def test_round_trip(self):
        module.create_archive(self.path, video_sha256=HASH, spatial_memory_enabled=True, files=self.components)
        manifest, components = module.read_archive(self.path)
        self.assertEqual(components, self.components)
        self.assertTrue(manifest["spatial_memory_enabled"])
        self.assertFalse(manifest["video_embedded"])

    def test_off_still_preserves_records(self):
        module.create_archive(self.path, video_sha256=HASH, spatial_memory_enabled=False, files=self.components)
        manifest, components = module.read_archive(self.path)
        self.assertFalse(manifest["spatial_memory_enabled"])
        self.assertIn("spatial_graph.json", components)

    def test_v3_door_marks_and_undo_roundtrip(self):
        door = {"Kind": "door", "DoorId": "D1", "X1": .25, "Y1": .5, "X2": .25, "Y2": .5}
        self.components["sketch.json"] = {"source_video_sha256": HASH, "version": 3, "items": [door], "frameMarks": []}
        self.components["merge_undo.json"] = {"source_video_sha256": HASH,
            "operation": "door_merge", "sketch_before": [{**door, "DoorId": "D2"}], "sketch_after": [door]}
        self.components["door_review.json"] = {"source_video_sha256": HASH, "door_reviews": []}
        module.create_archive(self.path, video_sha256=HASH, spatial_memory_enabled=False, files=self.components)
        manifest, files = module.read_archive(self.path)
        self.assertEqual(files, self.components)
        self.assertFalse(manifest["spatial_memory_enabled"])
        self.assertEqual(files["merge_undo.json"]["sketch_before"][0]["DoorId"], "D2")

    def test_requires_sketch_component(self):
        with self.assertRaises(ValueError):
            module.create_archive(self.path, video_sha256=HASH, spatial_memory_enabled=True,
                                  files={"spatial_graph.json": {"source_video_sha256": HASH}})

    def test_reject_mismatched_source(self):
        self.components["spatial_graph.json"]["source_video_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            module.create_archive(self.path, video_sha256=HASH, spatial_memory_enabled=True, files=self.components)

    def test_reject_unknown_component(self):
        with self.assertRaises(ValueError):
            module.create_archive(self.path, video_sha256=HASH, spatial_memory_enabled=True, files={"../evil": {}})

    def test_reject_tampering(self):
        module.create_archive(self.path, video_sha256=HASH, spatial_memory_enabled=True, files=self.components)
        with zipfile.ZipFile(self.path) as z:
            blobs = {name: z.read(name) for name in z.namelist()}
        blobs["sketch.json"] = b"{}"
        with zipfile.ZipFile(self.path, "w") as z:
            for name, data in blobs.items():
                z.writestr(name, data)
        with self.assertRaises(ValueError):
            module.read_archive(self.path)

    def test_reject_duplicate_members(self):
        module.create_archive(self.path, video_sha256=HASH, spatial_memory_enabled=True, files=self.components)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.path, "a") as z:
                z.writestr("sketch.json", b"{}")
        with self.assertRaises(ValueError):
            module.read_archive(self.path)

if __name__ == "__main__":
    unittest.main()
