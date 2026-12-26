"""Selection and orthogonal-pass tests for underlay methods."""
import math
import unittest
from src.embroidery.regions import Region
from src.embroidery.tatami import _scan_row_spans, _underlay_angles, generate_underlay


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

    def test_row_scan_finds_the_filled_span_of_the_mask(self):
        """W52: луч вдоль заполненной полосы даёт один отрезок по её границам."""
        bw, bh = 20, 10
        mask = bytearray(bw * bh)
        for y in range(3, 7):
            for x in range(5, 15):
                mask[y * bw + x] = 1
        spans = _scan_row_spans(mask, bw, bh, 0.0, 5.0, 1.0, 0.0)
        self.assertEqual(len(spans), 1)
        start, end = spans[0]
        self.assertLess(abs(start - 5.0), 0.2)
        self.assertLess(abs(end - 15.0), 0.2)

    def test_row_scan_skips_a_ray_outside_the_mask(self):
        bw, bh = 20, 10
        mask = bytearray(bw * bh)
        for y in range(3, 7):
            for x in range(5, 15):
                mask[y * bw + x] = 1
        self.assertEqual(_scan_row_spans(mask, bw, bh, 0.0, 9.0, 1.0, 0.0), [])
        angle = math.radians(-30.0)
        self.assertEqual(_scan_row_spans(mask, bw, bh, -5.0, -5.0,
                                         math.cos(angle), math.sin(angle)), [])


if __name__ == "__main__":
    unittest.main()
