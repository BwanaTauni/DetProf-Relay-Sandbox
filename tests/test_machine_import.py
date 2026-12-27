"""Machine input has no region labels. Preserve bytes even when commands overlap."""
import tempfile
import unittest
from pathlib import Path

import pyembroidery as ref
from src.embroidery.dst_io import export_dst, export_exp, export_pes
from src.embroidery.machine_import import read_machine
from src.embroidery.planner import plan_embroidery


def pec(stream):
    head = bytearray(512)
    head[:3] = b"LA:"
    block = b"\0\0" + (16+len(stream)).to_bytes(3, "little") + b"\x31\xff\xf0" + bytes(8)
    return b"#PES0001\x0c\0\0\0" + head + block + stream


def check_reader(case, path):
    data = path.read_bytes()
    plan = read_machine(data, path.suffix)
    case.assertEqual(plan.source, data)
    other = ref.read(str(path))
    points = [(x, -y) for x, y, op in other.stitches if op == ref.STITCH]
    case.assertTrue(points)
    case.assertEqual([(e.x, e.y) for e in plan.events if e.kind == "stitch"], points)
    if plan.format == "pes":
        case.assertEqual(plan.rgb, tuple(f"#{t.color & 0xffffff:06x}" for t in other.threadlist))
    case.assertEqual(plan.events[-1].kind, "end")
    return plan


class ImportTests(unittest.TestCase):
    def test_exports(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 60">'
               '<rect x="10" y="10" width="40" height="25" fill="#c03"/>'
               '<rect x="20" y="40" width="35" height="12" fill="#2060c0"/></svg>')
        plan = plan_embroidery(svg)
        with tempfile.TemporaryDirectory() as folder:
            streams = []
            for fmt, export in (("dst", export_dst), ("exp", export_exp), ("pes", export_pes)):
                path = Path(folder) / ("check." + fmt)
                export(plan, path)
                result = check_reader(self, path)
                streams.append([(e.kind, e.x, e.y) for e in result.events if e.kind in ("stitch", "color")])
            self.assertEqual(streams[0], streams[1])
            self.assertEqual(streams[0], streams[2])

    def test_dst(self):
        header = b"LA:test\rTC:#aAbBcC,name\r".ljust(512)
        data = header + bytes.fromhex("555517 000003 000083 000083 000083 0000c3 0000f3")
        plan = read_machine(data, "DST")
        self.assertEqual(plan.rgb, ("#aabbcc",))
        self.assertEqual([(e.x, e.y) for e in plan.events], [(121, -121)] * 7)
        self.assertEqual([e.uncertainty for e in plan.events[2:5]], ["possible-trim"] * 3)
        self.assertEqual(plan.events[1].kind, "stitch")
        for tail in (b"", b"\0", b"\0\0\x43", b"\0\0\xf3x"):
            with self.assertRaises(ValueError):
                read_machine(header + tail, "dst")

    def test_exp(self):
        raw = bytearray.fromhex("7f80 0000 80010001 80800700 80040000")
        plan = read_machine(raw, "exp")
        raw.clear()
        self.assertEqual(len(plan.source), 16)
        self.assertEqual([e.kind for e in plan.events], ["stitch", "stitch", "color", "jump", "trim", "jump", "end"])
        self.assertEqual((plan.events[2].y, plan.events[3].y), (-128, -127))
        self.assertEqual(plan.events[3].start, 4)
        for data in ("", "00", "8004ff", "80030000", "80800000"):
            with self.assertRaises(ValueError):
                read_machine(bytes.fromhex(data), "exp")

    def test_pec(self):
        stream = bytes.fromhex("403f 87ff8800 a00000 feb002 009001 ff00")
        events = read_machine(pec(stream), "pes").events
        self.assertEqual([(e.x, e.y) for e in events[:2]], [(-64, -63), (1983, 1985)])
        self.assertEqual([e.kind for e in events[2:]], ["trim", "jump", "color", "jump", "end"])
        self.assertEqual(events[-1].y, 1984)
        for data in (pec(stream)[:-1], pec(b"\x80"), pec(b"\xfe\xb0"), pec(b"\0\0"), pec(b"\xff\0x"), b"#PES0060"):
            with self.assertRaises(ValueError):
                read_machine(data, "pes")
