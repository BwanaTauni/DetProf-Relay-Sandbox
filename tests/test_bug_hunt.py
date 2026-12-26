"""Machine-level regression detectors for stitch routing defects."""
import tempfile
import unittest
from array import array
from pathlib import Path
from src.embroidery.dst_io import export_dst, inspect_dst
from src.embroidery.planner import StitchPlan
from src.embroidery.regions import Region
from src.embroidery.satin import Stitch, KIND_TATAMI
from src.embroidery.svg_io import load_svg
from src.embroidery.planner import plan_embroidery


def stitch_audit(path, max_mm=6.5):
    """Return decoded working stitches whose Euclidean length exceeds max_mm."""
    records = inspect_dst(path, include_records=True)["records"]
    errors, prev = [], (0, 0)
    for index, record in enumerate(records):
        point = (record["x"], record["y"])
        if record["kind"] == "stitch":
            length = ((point[0]-prev[0])**2 + (point[1]-prev[1])**2)**0.5 / 10
            if length > max_mm + 1e-9:
                errors.append((index, length))
        prev = point
    return errors


def region(rid, x0, color=0):
    """Create a filled five-pixel component fixture."""
    return Region(rid, rid, color, (0, 0, 0), (x0, 0, x0+5, 5), 25,
                  bytearray([1]*25), 2, 0, 0, "tatami", 0)


class StitchBugHuntTests(unittest.TestCase):
    """Detect airborne same-color transitions and unbounded DST stitch records."""
    def test_disconnected_regions_trim_after_tieoff_before_tiein(self):
        regions = (region(1, 0), region(2, 20))
        stitches = (Stitch(1, 2, 4, 2, 0, KIND_TATAMI, 1, 1),
                    Stitch(21, 2, 24, 2, 0, KIND_TATAMI, 1, 2))
        plan = StitchPlan(30, 10, ((0, 0, 0),), array("I"), regions, stitches, {})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "safe.dst"
            export_dst(plan, path)
            records = inspect_dst(path, True)["records"]
        trim = next(i for i in range(len(records)-2)
                    if all(r["kind"] == "jump" and (r["x"], r["y"]) ==
                           (records[i]["x"], records[i]["y"])
                           for r in records[i:i+3]))
        self.assertEqual([r["kind"] for r in records[trim-3:trim]],
                         ["stitch"]*3)
        after = trim + 3
        while after < len(records) and records[after]["kind"] == "jump":
            after += 1
        self.assertEqual([r["kind"] for r in records[after:after+3]],
                         ["stitch"]*3)

    def test_generated_dst_has_no_working_stitch_over_6_5_mm(self):
        plan = StitchPlan(30, 10, ((0, 0, 0),), array("I"), (region(1, 0),),
                          (Stitch(0, 2, 29, 2, 0, KIND_TATAMI, 1, 1),), {})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "long.dst"
            export_dst(plan, path)
            self.assertEqual(stitch_audit(path), [])

    def test_svg_discards_hairline_and_background_color_strokes(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">'
               '<rect width="20" height="20" fill="white"/>'
               '<rect x="2" y="2" width="7" height="7" fill="red" '
               'stroke="white" stroke-width="1.2"/>'
               '<rect x="11" y="2" width="7" height="7" fill="blue" '
               'stroke="black" stroke-width="2"/></svg>')
        shapes = load_svg(svg).shapes
        self.assertEqual(len(shapes), 4)
        self.assertEqual(sum(shape.rgb == (255, 255, 255) for shape in shapes), 1)
        self.assertIn((0, 0, 0), [shape.rgb for shape in shapes])

    def test_showcase_batch_has_no_long_air_stitches_or_white_artifacts(self):
        """W53: в витрине нет длинных стежков по воздуху и нет белых обводок.

        Белые заливки в рисунке допустимы (это части рисунка), а белая обводка
        цвета ткани — это артефакт, его движок отбрасывает (W09)."""
        files = sorted(Path("fixtures/showcase_batch").glob("*.svg"))
        self.assertEqual(len(files), 12)
        with tempfile.TemporaryDirectory() as folder:
            for source in files:
                with self.subTest(svg=source.name):
                    text = source.read_text(encoding="utf-8")
                    doc = load_svg(text)
                    self.assertNotIn((255, 255, 255),
                                     [shape.rgb for shape in doc.shapes if shape.is_stroke])
                    plan = plan_embroidery(text)
                    path = Path(folder) / f"{source.stem}.dst"
                    export_dst(plan, path)
                    self.assertEqual(stitch_audit(path), [])


if __name__ == "__main__":
    unittest.main()
