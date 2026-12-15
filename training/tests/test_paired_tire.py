from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from train_tire_paired import counts, fold_id, select
from audit_detection_errors import trace
import check_tire_photo as tires


class PairedTireTests(unittest.TestCase):
    def test_cannot_train_on_test(self):
        with self.assertRaises(ValueError):
            select(np.zeros((1,2)),[{'split':'test'}])
        for source, n in [('commercial',701), ('tyrenet',61)]:
            with self.assertRaises((ValueError,StopIteration)):
                fold_id(dict(source=source,name=f'good ({n}).jpg'))

    def test_bands_stay_together(self):
        for a,b in [(1,30),(31,60),(91,120),(121,150)]:
            self.assertEqual(fold_id(dict(source='tyrenet',name=f'Good ({a}).jpg')),
                             fold_id(dict(source='tyrenet',name=f'Defective ({b}).jpg')))

    def test_threshold(self):
        self.assertEqual(counts(np.array([0,1,0,1]),np.array([.5,.5,.3,.4])),
                         dict(tp=1,fp=1,tn=1,fn=1))

    def test_duplicate_detection_is_unmatched(self):
        box = [0.,0.,1.,1.]
        events = trace('a','paired',[(0,box,.9),(0,box,.8)],[(0,box)],('wheel',))
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]['reason'],'competing_box')
        self.assertEqual(events[0]['score'],.8)

    def test_closeup_opt_in(self):
        with self.assertRaises(ValueError):
            tires.score_photo('unused',closeup=True)
        with patch.object(tires,'extract_tire_regions',return_value=([],[])) as extract, \
                patch.object(tires,'load_classifier',return_value=(0,1,0,0)), \
                patch.object(Path,'read_bytes',return_value=b'fake'):
            result = tires.score_photo('image', tire_v2=True)
            extract.assert_called_once_with('image',paired=True,closeup=False)
            self.assertEqual(result['status'],'insufficient')
            self.assertEqual(result['model'],'tire-paired-v2')
            self.assertNotIn('region_source',result)
