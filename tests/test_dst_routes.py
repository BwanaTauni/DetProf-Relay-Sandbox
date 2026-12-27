"""Deterministic nearest-endpoint routing tests."""
import unittest
from collections import Counter
from dataclasses import replace
from array import array
from src.embroidery.dst_routes import Coverage, _covered, order_for_dst
from src.embroidery.planner import StitchPlan, StitchConfig, machine_stitches, plan_embroidery
from src.embroidery.regions import Region
from src.embroidery.satin import KIND_SATIN, KIND_TATAMI, Stitch
from src.embroidery.machine_plan import build_machine_plan


def _region(bw: int, bh: int, cells, color_id: int = 0, background: bool = False) -> Region:
    """One rectangular region made of the given cells (x, y) of the box."""
    mask = bytearray(bw * bh)
    for x, y in cells:
        mask[y * bw + x] = 1
    return Region(1, 0, color_id, (0, 0, 0), (0, 0, bw, bh), len(cells), mask,
                  1, 0, 0, "tatami", 0, background)


class DstRouteTests(unittest.TestCase):
    """Check route choices on compact synthetic region fixtures."""
    def test_nearest_region_wins_and_reverses_direction(self):
        regions = tuple(Region(i, 0, 0, (0, 0, 1), (0, 0, 1, 1), 1,
                               bytearray(1), 1, 0, 0, "tatami", 0)
                        for i in (1, 2, 3))
        plan = StitchPlan(2, 2, (), array("I"), regions, (), {})
        stitches = (Stitch(0, 0, 10, 0, 0, KIND_TATAMI, 1, 1),
                    Stitch(40, 0, 30, 0, 0, KIND_TATAMI, 1, 2),
                    Stitch(14, 0, 12, 0, 0, KIND_TATAMI, 1, 3))
        routed = order_for_dst(plan, True, stitches)
        self.assertEqual([s.region_id for s in routed], [1, 3, 2])
        self.assertEqual((routed[1].x0, routed[1].x1), (12, 14))

    def test_disabled_routing_preserves_input(self):
        plan = StitchPlan(1, 1, (), array("I"), (), (), {})
        stitches = (Stitch(1, 2, 3, 4, 0, KIND_TATAMI, 1, 1),)
        self.assertEqual(order_for_dst(plan, False, stitches), list(stitches))

    def test_rectangular_satin_alternates_without_losing_a_segment(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 60">'
               '<rect x="10" y="10" width="40" height="25" fill="#c03"/>'
               '<rect x="55" y="40" width="35" height="12" fill="#2060c0"/></svg>')
        def geometry(items):
            return Counter((tuple(sorted(((s.x0, s.y0), (s.x1, s.y1)))),
                            s.color_id, s.kind, s.width) for s in items)
        trims = []
        for ws in (1, 2, 4):
            plan = plan_embroidery(svg, StitchConfig(work_scale=ws, mm_per_px=.145 / ws))
            original = machine_stitches(plan)
            routed = order_for_dst(plan, True, original)
            self.assertEqual(geometry(routed), geometry(original))
            self.assertEqual(order_for_dst(plan, False, original), list(original))
            self.assertEqual(machine_stitches(plan), original)
            b = build_machine_plan(plan)
            self.assertEqual(b.counts()[2], 1)
            trims.append(b.counts()[3])
        self.assertEqual(trims, [2, 1, 2])

    def test_satin_hole_and_split_bar_are_not_reoriented(self):
        for hole in (True, False):
            with self.subTest(hole=hole):
                region = _region(60, 60, [(x, y) for x in range(60) for y in range(60)
                                          if not hole or (x, y) != (20, 20)])
                region = replace(region, mode="satin_straight")
                first = Stitch(10, 5, 10, 50, 0, KIND_SATIN, 1, 1)
                second = Stitch(11, 5, 11, 50, 0, KIND_SATIN, 1, 1)
                if not hole:
                    first = first._replace(y1=25)
                    middle = (first._replace(y0=25, y1=50),)
                else:
                    middle = ()
                original = (first,) + middle + (second,)
                plan = StitchPlan(60, 60, (), array("I"), (region,), original, {})
                routed = order_for_dst(plan, True, original)
                self.assertEqual([s[:7] for s in routed], [s[:7] for s in original])

    def test_coverage_agrees_with_the_legacy_region_scan(self):
        """W50: карта покрытия отвечает так же, как прежний обход всех регионов."""
        region = _region(6, 5, [(x, y) for x in (1, 2, 3) for y in (1, 2)])
        cover = Coverage((region,), 6, 5)
        for step in range(-20, 60):
            for other in range(-20, 60):
                x, y = step * 0.37, other * 0.61
                self.assertEqual(cover.covers(x, y), _covered((region,), x, y),
                                 f"point ({x}, {y})")

    def test_coverage_skips_the_background_region(self):
        fabric = _region(4, 4, [(x, y) for x in range(4) for y in range(4)],
                         color_id=1, background=True)
        cover = Coverage((fabric,), 4, 4)
        self.assertFalse(cover.covers(1.5, 2.5))
        self.assertFalse(_covered((fabric,), 1.5, 2.5))


if __name__ == "__main__":
    unittest.main()
