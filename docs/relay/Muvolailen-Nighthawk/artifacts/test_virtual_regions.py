"""W3C.4 executable regressions for machine provenance (run from project root)."""
import unittest
from array import array
from src.embroidery.dst_routes import order_for_dst
from src.embroidery.machine_plan import build_machine_plan, ColorChange, Jump, Penetration, Trim
from src.embroidery.planner import StitchPlan, machine_stitches
from src.embroidery.regions import Region, PhysicalScale
from src.embroidery.satin import KIND_TATAMI, Stitch

MM = .145


def fixture(second_hole=False, change_color=False):
    width, height = 100, 20
    bw = 85
    mask = bytearray(b'\x01' * (bw * height))
    holes = [(15, 30)] + ([(46, 60)] if second_hole else [])
    for lo, hi in holes:
        for y in range(3, 8):
            mask[y * bw + lo:y * bw + hi] = bytes(hi - lo)
    regions = [Region(1, 1, 0, (200, 0, 0), (0, 0, bw, height), sum(mask),
                      mask, 1, 0, 0, 'tatami', 0)]
    stitches = [Stitch(x0, 5, x1, 5, 0, KIND_TATAMI, 1, 1)
                for x0, x1 in ((5, 10), (40, 44), (61, 65))]
    if change_color:
        regions.append(Region(2, 2, 1, (0, 0, 200), (90, 0, 100, 20), 200,
                              bytearray(b'\x01' * 200), 1, 0, 0, 'tatami', 0))
        stitches.append(Stitch(92, 5, 98, 5, 1, KIND_TATAMI, 1, 2))
    return StitchPlan(width, height, ((200, 0, 0), (0, 0, 200)), array('b', [0]) * (width * height),
                      tuple(regions), tuple(stitches), {}, PhysicalScale(MM))


class VirtualRegionTests(unittest.TestCase):
    def test_real_hole_cut_but_later_covered_path_is_sewn(self):
        p = fixture()
        b = build_machine_plan(p)
        trims = [e for e in b.events if isinstance(e, Trim)]
        self.assertEqual(len(trims), 1)
        hidden = [e for e in b.events if isinstance(e, Penetration) and e.hidden]
        self.assertEqual([(e.x, e.y, e.region_id) for e in hidden], [(16, 7, -1)])
        self.assertEqual(sum(isinstance(e, Jump) for e in b.events), 2)
        self.assertEqual(sum(isinstance(e, Penetration) and e.via == 'stitch' for e in b.events), 3)

    def test_two_real_holes_keep_both_cuts(self):
        b = build_machine_plan(fixture(second_hole=True))
        self.assertEqual(sum(isinstance(e, Trim) for e in b.events), 2)
        self.assertFalse(any(isinstance(e, Penetration) and e.hidden for e in b.events))

    def test_real_color_change_still_trims(self):
        b = build_machine_plan(fixture(change_color=True))
        changes = [type(e) for e in b.events if isinstance(e, (Trim, ColorChange))]
        self.assertEqual(changes, [Trim, Trim, ColorChange])

    def test_mapping_preserves_route_ids_and_disabled_path(self):
        p = fixture(second_hole=True)
        items = machine_stitches(p)
        baseline = order_for_dst(p, True, items)
        mapping = {}
        routed = order_for_dst(p, True, items, region_origins=mapping)
        self.assertEqual(routed, baseline)
        self.assertEqual(mapping, {-1: 1, -2: 1})
        mapping = {}
        self.assertEqual(order_for_dst(p, False, items, region_origins=mapping), list(items))
        self.assertEqual(mapping, {})


if __name__ == '__main__':
    unittest.main()
