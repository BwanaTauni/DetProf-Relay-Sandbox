"""Lock-stitch and fabric preset regressions for machine output."""
import unittest
from src.embroidery.dst_io import _FLAG_JUMP, _tie, _trim, decode_record
from src.embroidery.plan_helpers import fabric_compensation, _push_compensate
from src.embroidery.satin import Stitch, KIND_SATIN


class TieSequenceTests(unittest.TestCase):
    """Ensure tie geometry returns to its origin and presets stay bounded."""
    def test_lock_is_a_closed_triangle_before_trim(self):
        body = bytearray()
        self.assertEqual(_tie(body), 3)
        tie = [decode_record(body[i:i + 3]) for i in range(0, len(body), 3)]
        self.assertTrue(all(item[2] == "stitch" for item in tie))
        self.assertEqual((sum(item[0] for item in tie),
                          sum(item[1] for item in tie)), (0, 0))
        _trim(body)
        self.assertTrue(all(body[i + 2] == _FLAG_JUMP
                            for i in range(9, len(body), 3)))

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
