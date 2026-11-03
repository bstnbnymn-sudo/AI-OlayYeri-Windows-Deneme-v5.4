import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'AI-Engine'))
from sketch_edit import edit_item,undo_edit

class SketchEditTests(unittest.TestCase):
    def setUp(self):
        self.sketch={'items':[{'Kind':'wall','X1':.1,'Y1':.2,'X2':.8,'Y2':.2}, {'Kind':'opening','X1':.3,'Y1':.2,'X2':.4,'Y2':.2,'hinge':'left','swing':'unknown'}]}
    def test_move_and_undo(self):
        old=copy.deepcopy(self.sketch)
        new,snapshot=edit_item(self.sketch,0,action='move',dx=.1,dy=.2)
        self.assertAlmostEqual(new['items'][0]['X1'],.2)
        self.assertEqual(self.sketch,old)
        self.assertEqual(undo_edit(new,snapshot),old)
    def test_delete_and_undo(self):
        new,snapshot=edit_item(self.sketch,0,action='delete')
        self.assertEqual(len(new['items']),1)
        self.assertEqual(len(undo_edit(new,snapshot)['items']),2)
    def test_direction(self):
        new,_=edit_item(self.sketch,1,action='door_direction',hinge='right',swing='out')
        self.assertEqual((new['items'][1]['hinge'],new['items'][1]['swing']),('right','out'))
    def test_reject_invalid_direction(self):
        with self.assertRaises(ValueError): edit_item(self.sketch,0,action='door_direction',hinge='right',swing='out')
    def test_reject_out_of_bounds(self):
        with self.assertRaises(ValueError): edit_item(self.sketch,0,action='move',dx=.9)
    def test_reject_bad_index(self):
        with self.assertRaises(ValueError): edit_item(self.sketch,True,action='delete')
    def test_reject_bad_action(self):
        with self.assertRaises(ValueError): edit_item(self.sketch,0,action='resize')
    def test_reject_nan(self):
        with self.assertRaises(ValueError): edit_item(self.sketch,0,action='move',dx=float('nan'))
if __name__=='__main__': unittest.main()
