"""Machine stream short-stitch filtering regressions."""
import unittest
from array import array
from src.embroidery.planner import StitchPlan, machine_stitches
from src.embroidery.satin import Stitch, KIND_SATIN, KIND_TATAMI


class MachineStitchSafetyTests(unittest.TestCase):
    """Drop micro-moves while preserving valid satin strokes."""
    def test_filter_uses_physical_length(self):
        tiny = Stitch(0, 0, 1, 0, 0, KIND_TATAMI, 1, 1)
        long = Stitch(0, 0, 10, 0, 0, KIND_SATIN, 1, 1)
        plan = StitchPlan(10, 10, (), array("I"), (), (tiny, long), {})
        result = machine_stitches(plan, 0.1)
        self.assertTrue(result)
        self.assertGreaterEqual(result[0].x1 - result[0].x0, 0.4 / 0.1)
        self.assertEqual(len(result), 1)


if __name__ == "__main__":
    unittest.main()
