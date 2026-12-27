"""Machine stream short-stitch filtering regressions."""
import unittest
from array import array
from src.embroidery.planner import StitchPlan, machine_stitches
from src.embroidery.satin import Stitch, KIND_SATIN, KIND_TATAMI


class MachineStitchSafetyTests(unittest.TestCase):
    """Drop micro-moves while preserving valid satin strokes."""
    def test_filter_uses_physical_length(self):
        # W2C.1: the safety stage drops only degenerate (zero-length)
        # stitches; a short-but-valid segment (here 0.1 mm at 0.1 mm/cell)
        # is a real penetration and must survive. The physical scale is
        # still used for the >7.5 mm split limit (see long-span case).
        tiny = Stitch(0, 0, 1, 0, 0, KIND_TATAMI, 1, 1)
        long = Stitch(0, 0, 10, 0, 0, KIND_SATIN, 1, 1)
        plan = StitchPlan(10, 10, (), array("I"), (), (tiny, long), {})
        result = machine_stitches(plan, 0.1)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0], tiny)
        self.assertEqual(result[1], long)


if __name__ == "__main__":
    unittest.main()
