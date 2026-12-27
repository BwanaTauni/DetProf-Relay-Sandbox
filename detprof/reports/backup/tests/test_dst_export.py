"""W57: the DST export checked against the independent pyembroidery reader."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.embroidery.dst_io import export_dst, inspect_dst, reference_dst_stitches
from src.embroidery.planner import plan_embroidery

SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 60">'
       '<rect x="10" y="10" width="40" height="25" fill="#c03"/>'
       '<rect x="20" y="40" width="35" height="12" fill="#2060c0"/></svg>')


def _own_records(path: Path) -> dict[str, list[tuple[int, int]]]:
    """Our own reading: the thread points, the travels and the colour changes.

    A trim is three zero-length jumps; the reference reader may drop it or
    report it as a trim, so the travels are compared without the zero-length
    jumps."""
    raw = inspect_dst(path, include_records=True)["records"]
    out: dict[str, list[tuple[int, int]]] = {"stitch": [], "jump": [], "color": []}
    previous = (0, 0)
    for record in raw:
        point = (record["x"], -record["y"])
        if record["kind"] == "jump":
            if point != previous:
                out["jump"].append(point)
        else:
            out[record["kind"]].append(point)
        previous = point
    return out


class DstExportAgainstReference(unittest.TestCase):
    """The written file must read back exactly as the reference reader sees it."""
    def test_thread_travels_and_colours_match_the_reference_reader(self):
        plan = plan_embroidery(SVG)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "check.dst"
            export_dst(plan, path)
            own = _own_records(path)
            reference = reference_dst_stitches(path)
        self.assertTrue(reference)
        self.assertEqual(reference[-1][2], "end")
        theirs = {"stitch": [], "jump": [], "color": []}
        for x, y, kind in reference:
            if kind in theirs:
                theirs[kind].append((x, y))
        self.assertEqual(own["stitch"], theirs["stitch"])
        self.assertEqual(own["jump"], theirs["jump"])
        self.assertEqual(own["color"], theirs["color"])
        self.assertTrue(own["stitch"])

    def test_export_is_reproducible_byte_for_byte(self):
        plan = plan_embroidery(SVG)
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "a.dst"
            second = Path(folder) / "b.dst"
            export_dst(plan, first)
            export_dst(plan, second)
            self.assertEqual(first.read_bytes(), second.read_bytes())


if __name__ == "__main__":
    unittest.main()
