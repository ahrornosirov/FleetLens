import unittest

from body_scales import SIZES, clusters, scratch_review
from photo_orientation import mirror_box


class ScratchTests(unittest.TestCase):
    def test_one_scale_is_insufficient_and_duplicates_count_once(self):
        box = [.12,.3,.25,.37]
        raw = {s: [[],[]] for s in SIZES}
        raw[512] = [[(0,box,.8), (0,box,.7)], [(0,mirror_box(box),.7)]]
        self.assertEqual(clusters(raw,(1000,750)), [])
        raw[640][0].append((0,box,.8))
        regions = clusters(raw,(1000,750))
        self.assertEqual(len(regions),1)
        d, = scratch_review(regions, [], True)
        self.assertEqual((d['scales'],d['views']),(2,3))
        for value, expected in zip(d['box'],mirror_box(box)):
            self.assertAlmostEqual(value,expected)

    def test_repeating_cue_stays_visible_and_dents_use_baseline(self):
        boxes = [(0,[x,.4,x+.011,.41],score,4,6)
                 for x,score in ((.1,.31),(.3,.18),(.5,.16))]
        boxes.append((1,[.4,.5,.7,.6],.9,4,8))
        dent = [.1,.2,.3,.4]
        result = scratch_review(boxes,[(1,dent,.29)],False)
        self.assertEqual(len(result),2)
        self.assertTrue(result[0]['repeating_detail'])
        self.assertEqual(result[1],dict(kind='body_dent',box=dent,confidence=.29))
        self.assertFalse(scratch_review(boxes[:2],[],False)[0]['repeating_detail'])

    def test_single_orientation_vertical_seam_is_filtered(self):
        raw = {s: [[(0,[.2,.15,.22,.6],.9)],[]] for s in SIZES}
        self.assertEqual(clusters(raw,(800,1200)),[])
