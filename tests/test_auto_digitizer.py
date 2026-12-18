"""Deterministic object classification table tests."""
import unittest
from src.embroidery.plan_helpers import classify_auto_region
from src.embroidery.regions import Region


def make_region(width, height, area, max_dist, background=False):
    """Build a compact rectangular classifier fixture."""
    return Region(1, 0, 0, (0, 0, 0), (0, 0, width, height), area,
                  bytearray(width * height), max_dist, 0, 0, "tatami", 0,
                  is_background=background)


class AutoDigitizerTests(unittest.TestCase):
    """Cover background, contour, narrow satin, and broad fill classes."""
    def test_mode_table(self):
        cases = ((make_region(20, 20, 400, 1), "bean_outline"),
                 (make_region(8, 80, 640, 5), "satin_straight"),
                 (make_region(100, 100, 9000, 30), "tatami"),
                 (make_region(100, 100, 3000, 6), "satin_curved"),
                 (make_region(20, 20, 400, 10, True), "disabled"))
        for region, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(classify_auto_region(region), expected)


if __name__ == "__main__":
    unittest.main()
