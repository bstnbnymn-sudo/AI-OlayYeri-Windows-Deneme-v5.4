import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from door_merge_undo import undo_files

class UndoCliTests(unittest.TestCase):
    def test_restore_and_preserve_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            before = {'doors': [{'id': 'A'}, {'id': 'B'}]}
            after = {'doors': [{'id': 'A'}]}
            snap = {'operation': 'door_merge', 'before': before, 'after': after}
            (base/'current.json').write_text(json.dumps(after))
            (base/'snapshot.json').write_text(json.dumps(snap))
            result = undo_files(base/'current.json', base/'snapshot.json', base/'restored.json')
            self.assertEqual(result, before)
            self.assertEqual(json.loads((base/'current.json').read_text()), after)
            self.assertEqual(json.loads((base/'restored.json').read_text()), before)
    def test_reject_modified_graph(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base/'current.json').write_text('{}')
            (base/'snapshot.json').write_text(json.dumps({'operation':'door_merge','after':{'changed':True},'before':{}}))
            with self.assertRaises(ValueError):
                undo_files(base/'current.json', base/'snapshot.json', base/'out.json')
