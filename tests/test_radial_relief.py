"""Radial satin relief tests for center coverage without needle pile-up."""
import unittest
from src.embroidery.motifs import generate_satin_dot
from src.embroidery.regions import Region


class RadialReliefTests(unittest.TestCase):
    """Assert radial endpoints avoid the center and remain bounded."""
    def test_spokes_leave_a_relief_ring_at_center(self):
        size = 20
        region = Region(1, 0, 0, (1, 2, 3), (0, 0, size, size), size * size,
                        bytearray([1] * (size * size)), 8, 0, 0, "satin_dot", 0)
        stitches = generate_satin_dot(region)
        self.assertGreater(len(stitches), 0)
        self.assertLessEqual(len(stitches), 40)
        for stitch in stitches:
            self.assertFalse(stitch.x0 < 10 < stitch.x1 or stitch.x1 < 10 < stitch.x0)


if __name__ == "__main__":
    unittest.main()
