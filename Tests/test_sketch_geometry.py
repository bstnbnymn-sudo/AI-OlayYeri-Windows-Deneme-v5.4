import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'AI-Engine'))
from sketch_geometry import add_wall, wall_opening, room_polygon

class SketchGeometryTests(unittest.TestCase):
    def setUp(self):
        self.original = {'items':[{'Kind':'wall','X1':0.1,'Y1':0.4,'X2':0.9,'Y2':0.4}]}
    def test_add_wall_preserves_input(self):
        before = copy.deepcopy(self.original)
        result = add_wall(self.original,.1,.1,.2,.2)
        self.assertEqual(self.original,before)
        self.assertEqual(len(result['items']),2)
    def test_opening_splits_wall(self):
        result = wall_opening(self.original,0,.5,.25,hinge='right')
        self.assertEqual([i['Kind'] for i in result['items']], ['wall','opening','wall'])
        self.assertAlmostEqual(result['items'][0]['X2'],.4)
        self.assertAlmostEqual(result['items'][2]['X1'],.6)
        self.assertEqual(result['items'][1]['hinge'],'right')
        self.assertEqual(len(self.original['items']),1)
    def test_opening_invalid(self):
        for center,width in ((0.1,.4),(.5,1),(.5,float('nan'))):
            with self.assertRaises(ValueError): wall_opening(self.original,0,center,width)
    def test_opening_not_wall(self):
        with self.assertRaises(ValueError): wall_opening({'items':[{'Kind':'door'}]},0,.5,.2)
    def test_room_polygon(self):
        r=room_polygon([[0,0],[1,0],[1,1],[0,1]])
        self.assertEqual(r['source'],'manual')
    def test_room_rejects_bowtie(self):
        with self.assertRaises(ValueError): room_polygon([[0,0],[1,1],[0,1],[1,0]])
    def test_rejects_bad_coords(self):
        with self.assertRaises(ValueError): add_wall(self.original,-.1,0,.3,.3)
    def test_rejects_zero_wall(self):
        with self.assertRaises(ValueError): add_wall(self.original,.2,.2,.2,.2)

if __name__ == '__main__': unittest.main()
