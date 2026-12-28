"""Quantized, short same-block tatami chords must not be sewn across holes."""
from dataclasses import replace
import unittest

from test_machine_plan import _plan, _region, Stitch, KIND_TATAMI
from src.embroidery.machine_plan import build_machine_plan, Trim, Jump, Penetration


class HoleLinks(unittest.TestCase):
    def plan(self, start, end, hole=True):
        outer = ((0,0), (100,0), (100,100), (0,100))
        inner = ((41,30), (59,30), (59,70), (41,70))
        region = replace(_region(0,0,(0,0,100,100)), outline=(outer,),
                         hole_outlines=(inner,) if hole else ())
        if hole:
            for y in range(30,70):
                region.mask[y*100+41:y*100+59] = bytes(18)
        a, b = start
        c, d = end
        p = _plan([Stitch(15,b,a,b,0,KIND_TATAMI,1,0), Stitch(c,d,85,d,0,KIND_TATAMI,1,0)], [region])
        return build_machine_plan(p, .1, minimize_stops=False)

    def test_cut_with_and_without_compensated_ends(self):
        for x in (40.49, 42.7):
            with self.subTest(x=x):
                b = self.plan((x,50), (100-x,50))
                self.assertEqual(b.counts()[3], 1)
                cut = b.events.index(Trim())
                self.assertIsInstance(b.events[cut+1], Jump)
                self.assertEqual(b.end_xy, (35,0))
                for group in [b.events[cut-3:cut], b.events[cut+2:cut+5]]:
                    self.assertTrue(all(isinstance(e,Penetration) and e.tie for e in group))
                self.assertFalse(any(getattr(e,'via','') == 'connect' for e in b.events))
                self.assertEqual([e.x for e in b.events if getattr(e,'via','') == 'stitch'],
                                 [round(x-50),35])

    def test_no_cut_on_solid_or_tangent_after_rounding(self):
        for hole,y in [(False,50), (True,30.4)]:
            b = self.plan((40,y), (60,y), hole)
            self.assertEqual(b.counts()[3], 0)
            self.assertTrue(any(getattr(e,'via','') == 'connect' for e in b.events))
