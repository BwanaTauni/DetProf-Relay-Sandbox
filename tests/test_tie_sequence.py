"""Lock-stitch and fabric preset regressions for machine output."""
import unittest
from array import array
from src.embroidery.machine_plan import Penetration, Trim, build_machine_plan
from src.embroidery.plan_helpers import fabric_compensation, _push_compensate
from src.embroidery.planner import StitchPlan
from src.embroidery.regions import Region
from src.embroidery.satin import Stitch, KIND_SATIN, KIND_TATAMI


class TieSequenceTests(unittest.TestCase):
    """Ensure tie geometry returns to its origin and presets stay bounded."""
    def test_lock_is_a_closed_triangle_before_trim(self):
        """Wave 1: tie = three physical penetrations, net zero, before Trim in B."""
        def region(rid, x0):
            return Region(rid, rid, 0, (0, 0, 0), (x0, 50, x0 + 20, 60), 200,
                          bytearray(b"\x01" * 200), 1, 0, 0, "tatami", 0)
        stitches = (Stitch(55, 55, 65, 55, 0, KIND_TATAMI, 1, 8),
                    Stitch(105, 55, 115, 55, 0, KIND_TATAMI, 1, 9))
        plan = StitchPlan(120, 100, ((255, 0, 0),), array("b", bytes(12000)),
                          (region(8, 50), region(9, 100)), stitches, {})
        plan_b = build_machine_plan(plan, 0.145, minimize_stops=False)
        trim_at = next(i for i, e in enumerate(plan_b.events) if isinstance(e, Trim))
        group = plan_b.events[trim_at - 3:trim_at]
        self.assertTrue(all(isinstance(e, Penetration) and e.tie and e.via == "tie"
                            for e in group))
        prev = plan_b.events[trim_at - 4]
        start = (prev.x, prev.y) if isinstance(prev, Penetration) else (0, 0)
        self.assertEqual((group[-1].x, group[-1].y), start)  # замкнутый треугольник

    def test_fabric_pull_push_presets_and_shortening(self):
        expected = {"felt": (0.75, 0.18), "cotton": (0.45, 0.10),
                    "fleece": (0.95, 0.28)}
        for material, values in expected.items():
            with self.subTest(material=material):
                from types import SimpleNamespace
                self.assertEqual(fabric_compensation(
                    SimpleNamespace(material=material)), values)
        stitch = Stitch(0, 0, 10, 0, 0, KIND_SATIN, 1, 1)
        result = _push_compensate([stitch], 0.2, 0.1)[0]
        self.assertAlmostEqual(result.x1 - result.x0, 6.0)


if __name__ == "__main__":
    unittest.main()
