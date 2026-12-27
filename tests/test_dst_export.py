"""W57: the DST export checked against the independent pyembroidery reader."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.embroidery.dst_io import export_dst, export_exp, export_pes, inspect_dst, inspect_exp, reference_dst_stitches
from src.embroidery.planner import StitchConfig, plan_embroidery
from src.embroidery.machine_plan import ColorChange, Jump, Penetration, Trim, build_machine_plan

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


class ExpExportAgainstReference(unittest.TestCase):
    """EXP must serialize B, including thread lifecycle, without extra points."""

    def _expected(self, b):
        from pyembroidery import STITCH, JUMP, TRIM, COLOR_CHANGE, END
        expected = []
        x = y = 0
        for e in b.events:
            if isinstance(e, (Penetration, Jump)):
                x, y = e.x, -e.y
                expected.append((x, y, STITCH if isinstance(e, Penetration) else JUMP))
            elif isinstance(e, Trim):
                expected.append((x, y, TRIM))
            elif isinstance(e, ColorChange):
                expected.append((x, y, COLOR_CHANGE))
        expected.append((x, y, END))
        return expected

    def test_exp_matches_all_machine_events_and_uses_plan_scale(self):
        from pyembroidery import read_exp, JUMP, TRIM, COLOR_CHANGE
        plan = plan_embroidery(SVG, StitchConfig(work_scale=2, mm_per_px=.145 / 2))
        b = build_machine_plan(plan)
        expected = self._expected(b)
        self.assertTrue(all(any(op == cmd for _, _, op in expected) for cmd in (JUMP, TRIM, COLOR_CHANGE)))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "check.exp"
            info = export_exp(plan, path)
            reference = [tuple(s) for s in read_exp(str(path)).stitches]
            self.assertEqual(reference, expected)
            self.assertEqual(info["records"], len(b.events))
            self.assertEqual(info["bytes"], path.stat().st_size)
            own = inspect_exp(path, include_records=True)
            self.assertEqual(own["end_xy"], b.end_xy)
            self.assertEqual(own["trims"], sum(isinstance(e, Trim) for e in b.events))
            self.assertEqual(own["jumps"], sum(isinstance(e, Jump) for e in b.events))
            self.assertEqual(own["stitches"], sum(isinstance(e, Penetration) for e in b.events))
            self.assertEqual(own["color_changes"], sum(isinstance(e, ColorChange) for e in b.events))
            self.assertEqual(len(own["records"]), len(b.events))

    def test_exp_explicit_scale_and_disabled_routing(self):
        from pyembroidery import read_exp
        plan = plan_embroidery(SVG)
        b = build_machine_plan(plan, .3, minimize_stops=False)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "override.exp"
            export_exp(plan, path, .3, minimize_stops=False)
            self.assertEqual([tuple(s) for s in read_exp(str(path)).stitches], self._expected(b))
            first = path.read_bytes()
            export_exp(plan, path, .3, minimize_stops=False)
            self.assertEqual(path.read_bytes(), first)

    def test_exp_rejects_truncated_or_unknown_control(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.exp"
            for blob in (b"\x80\x01", b"\x80\x04\x02", b"\x80\x99\x00\x00"):
                path.write_bytes(blob)
                with self.assertRaises(ValueError):
                    inspect_exp(path)



class PesExportAgainstReference(unittest.TestCase):
    """PES v6 must retain B and the sequence of its actual thread colors."""

    def _read_and_check(self, path, plan, b):
        from pyembroidery import read_pes, JUMP, TRIM
        reference = read_pes(str(path))
        events = []
        for stitch in reference.stitches:
            event = tuple(stitch)
            # PEC encodes a trim as trim+move, including a zero move before color changes.
            if event[2] == JUMP and events and events[-1][2] == TRIM and event[:2] == events[-1][:2]:
                continue
            events.append(event)
        self.assertEqual(events, ExpExportAgainstReference._expected(self, b))
        color_ids = [next(e.color_id for e in b.events if isinstance(e, (Penetration, Jump)))]
        color_ids.extend(e.color_id for e in b.events if isinstance(e, ColorChange))
        actual = [(t.get_red(), t.get_green(), t.get_blue()) for t in reference.threadlist]
        self.assertEqual(actual, [plan.palette[cid] for cid in color_ids])

    def test_pes_matches_machine_plan_with_palette(self):
        plan = plan_embroidery(SVG, StitchConfig(work_scale=2, mm_per_px=.145 / 2))
        b = build_machine_plan(plan)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "check.pes"
            info = export_pes(plan, path, label="Вышивка 1")
            self._read_and_check(path, plan, b)
            blob = path.read_bytes()
            self.assertEqual(blob[:8], b"#PES0060")
            self.assertEqual(info["pec_offset"], int.from_bytes(blob[8:12], "little"))
            self.assertEqual(info["bytes"], len(blob))
            self.assertEqual(info["stitches"], sum(isinstance(e, Penetration) for e in b.events))

    def test_pes_explicit_scale_and_disabled_routing(self):
        plan = plan_embroidery(SVG)
        b = build_machine_plan(plan, .3, minimize_stops=False)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "override.pes"
            export_pes(plan, path, .3, minimize_stops=False)
            self._read_and_check(path, plan, b)
            first = path.read_bytes()
            export_pes(plan, path, .3, minimize_stops=False)
            self.assertEqual(path.read_bytes(), first)



if __name__ == "__main__":
    unittest.main()
