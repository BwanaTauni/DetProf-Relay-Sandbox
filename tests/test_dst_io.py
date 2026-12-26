"""DST route boundary encoding and decoded stream regressions."""
import tempfile
import unittest
from pathlib import Path
from src.embroidery.dst_io import (
    _FLAG_END, _FLAG_JUMP, _HEADER_SIZE, _route_start, decode_record,
    encode_record, inspect_dst,
)
from src.embroidery.satin import Stitch, KIND_TATAMI


class DstIoRouteTests(unittest.TestCase):
    """Verify forbidden region connections are jumps and DST ends decode."""
    def test_cross_region_start_emits_trim_jump(self):
        """W53: начало нового региона — закрепка, потом обрезка и переход прыжком.

        Порядок прежний (W16): три коротких стежка закрепки на старом месте,
        три прыжка обрезки, затем переход к новому региону прыжками. Соединение
        между регионами не должно быть строчкой — проверяем, что все стежки
        короче 0.6 мм, а переход прыжок."""
        stitch = Stitch(40, 0, 41, 0, 2, KIND_TATAMI, 1, 9)
        body = bytearray()
        result = _route_start(body, stitch, 40, 0, 0, 0, 2, 8, 0, 0, 0, 0, 0)
        self.assertEqual(result[5], 1)
        kinds = [decode_record(body[i:i + 3])[2]
                 for i in range(0, len(body), 3)]
        self.assertEqual(kinds[:3], ["stitch", "stitch", "stitch"])   # закрепка W16
        self.assertEqual(kinds[3:6], ["jump", "jump", "jump"])       # обрезка
        self.assertEqual(kinds[6], "jump")                          # переход прыжком
        self.assertEqual(kinds[7:], ["stitch", "stitch", "stitch"])  # закрепка на новом месте
        for i in range(0, len(body), 3):
            dx, dy, kind = decode_record(body[i:i + 3])
            if kind == "stitch":
                self.assertLessEqual(max(abs(dx), abs(dy)), 5)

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
