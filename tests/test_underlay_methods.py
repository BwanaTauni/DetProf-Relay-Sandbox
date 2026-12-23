"""Selection and orthogonal-pass tests for underlay methods."""
import unittest
from src.embroidery.regions import Region
from src.embroidery.tatami import _underlay_angles, generate_underlay


def region(width, height):
    """Build a rectangular region fixture for underlay selection."""
    return Region(1, 0, 0, (0, 0, 0), (0, 0, width, height),
                  width * height, bytearray(width * height), 8, 0, 0,
                  "tatami", 0)


class UnderlayMethodTests(unittest.TestCase):
    """Cover adaptive selection, four named methods, and tiny-object safety."""
    def test_auto_and_explicit_methods_have_expected_angles(self):
        narrow, broad = region(4, 120), region(40, 40)
        self.assertEqual(len(_underlay_angles(narrow, "auto")), 1)
        self.assertEqual(_underlay_angles(broad, "auto"), (0,))
        self.assertEqual(len(_underlay_angles(broad, "tatami_lattice_90")), 2)
        for method in ("center_run", "edge_run", "zig_zag", "tatami_lattice_90"):
            self.assertTrue(_underlay_angles(broad, method))

    def test_tiny_region_skips_generation(self):
        self.assertEqual(generate_underlay(region(10, 10), 4, 8, 1), [])


if __name__ == "__main__":
    unittest.main()
