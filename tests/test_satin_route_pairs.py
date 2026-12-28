"""A short exposed return still needs the cut after a satin reversal."""
import unittest
from array import array
from dataclasses import replace

from src.embroidery.machine_plan import build_machine_plan, Penetration
from src.embroidery.planner import StitchPlan
from src.embroidery.regions import Region
from src.embroidery.satin import KIND_SATIN, Stitch


def sample():
    ring = ((15, 5), (55, 5), (55, 40), (15, 40))
    region = Region(1, 1, 0, (1, 2, 3), (15, 5, 55, 40), 1400, bytearray([1])*1400,
                    10, 0, 0, "satin_curved", 0, outline=(ring,))
    bars = tuple(Stitch(10, y, 45, y, 0, KIND_SATIN, 1, 1) for y in (10, 14, 18))
    return StitchPlan(60, 50, ((1, 2, 3),), array("b", [0]*3000), (region,), bars, {})


class TestPairs(unittest.TestCase):
    def test_only_inside_return_sewn(self):
        plan = sample()
        b = build_machine_plan(plan, .1)
        self.assertEqual(b.counts()[3], 1)
        pens = [e for e in b.events if isinstance(e, Penetration)]
        self.assertEqual(sum(e.tie for e in pens), 12)
        self.assertEqual([(e.x, e.y, e.hidden) for e in pens if e.via == "connect"], [(15, 11, True)])
        self.assertEqual([(e.x, e.y) for e in pens if e.via == "stitch"], [(15, 15), (-20, 11), (15, 7)])
        self.assertEqual(build_machine_plan(plan, .1), b)
        self.assertEqual(plan, sample())

    def test_narrow_hole_or_missing_mask_cell(self):
        plan = sample()
        r = plan.regions[0]
        hole = ((44, 11.2), (46, 11.2), (46, 11.3), (44, 11.3))
        mask = r.mask.copy()
        mask[7*40+30] = 0
        for region in (replace(r, hole_outlines=(hole,)), replace(r, mask=mask), replace(r, outline=())):
            self.assertEqual(build_machine_plan(replace(plan, regions=(region,)), .1).counts()[3], 2)

    def test_rounded_edge_outside(self):
        plan = sample()
        r = plan.regions[0]
        edge = ((15, 5), (44.9, 5), (44.9, 40), (15, 40))
        bars = tuple(s._replace(x1=44.8) for s in plan.stitches)
        plan = replace(plan, regions=(replace(r, outline=(edge,)),), stitches=bars)
        self.assertEqual(build_machine_plan(plan, .1).counts()[3], 2)
