"""Deterministic nearest-endpoint routing tests."""
import unittest
from array import array
from src.embroidery.dst_routes import order_for_dst
from src.embroidery.planner import StitchPlan
from src.embroidery.regions import Region
from src.embroidery.satin import KIND_TATAMI, Stitch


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


if __name__ == "__main__":
    unittest.main()
