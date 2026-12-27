"""DST route boundary encoding and decoded stream regressions."""
import tempfile
import unittest
from pathlib import Path
from array import array
from src.embroidery.dst_io import (
    _FLAG_END, _FLAG_JUMP, _HEADER_SIZE, decode_record,
    encode_record, inspect_dst,
)
from src.embroidery.machine_plan import Jump, Penetration, Trim, build_machine_plan
from src.embroidery.planner import StitchPlan
from src.embroidery.regions import Region
from src.embroidery.satin import Stitch, KIND_TATAMI


class DstIoRouteTests(unittest.TestCase):
    """Verify forbidden region connections are jumps and DST ends decode."""
    def test_cross_region_start_emits_trim_jump(self):
        """W53/Wave1: начало нового региона — закрепка, потом обрезка и переход прыжком.

        Порядок прежний (W16): три коротких стежка закрепки на старом месте,
        обрезка, затем переход к новому региону прыжком и закрепка на новом
        месте. События теперь материализует MachineExecutionPlan (B)."""
        def region(rid, x0):
            return Region(rid, rid, 0, (0, 0, 0), (x0, 50, x0 + 20, 60), 200,
                          bytearray(b"\x01" * 200), 1, 0, 0, "tatami", 0)
        stitches = (Stitch(55, 55, 65, 55, 0, KIND_TATAMI, 1, 8),
                    Stitch(105, 55, 115, 55, 0, KIND_TATAMI, 1, 9))
        plan = StitchPlan(120, 100, ((255, 0, 0),), array("b", bytes(12000)),
                          (region(8, 50), region(9, 100)), stitches, {})
        plan_b = build_machine_plan(plan, 0.145, minimize_stops=False)
        self.assertEqual(plan_b.counts()[3], 1)  # одна обрезка
        trim_at = next(i for i, e in enumerate(plan_b.events) if isinstance(e, Trim))
        before = [e for e in plan_b.events[trim_at - 3:trim_at]
                  if isinstance(e, Penetration)]
        self.assertTrue(all(e.via == "tie" and e.tie for e in before))  # закрепка W16
        after = plan_b.events[trim_at + 1]
        self.assertIsInstance(after, Jump)  # переход прыжком (Wave 1.2: не Penetration)
        self.assertNotIsInstance(after, Penetration)

    def test_decoder_reports_endpoint_and_end_of_file(self):
        record = encode_record(7, -4)
        self.assertEqual(decode_record(record), (7, -4, "stitch"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.dst"
            path.write_bytes(b"LA:TEST\r\x1a".ljust(_HEADER_SIZE, b" ") +
                             encode_record(7, -4) + encode_record(0, 0, _FLAG_END))
            decoded = inspect_dst(path, include_records=True)
        self.assertTrue(decoded["eof"])
        self.assertEqual(decoded["end_01mm"], (7, -4))
        self.assertEqual(decoded["records"][0]["kind"], "stitch")


if __name__ == "__main__":
    unittest.main()
