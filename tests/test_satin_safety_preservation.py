"""Wave 2C.1: satin safety must preserve short-but-valid stitches.

Distinguishes three classes (validity by geometry/physics, not by what the
old implementation accepted):
- short but valid: length > 0 (e.g. a 0.29 mm satin crossbar on a narrow
  column) -- must survive satin_safety, the machine plan and DST;
- degenerate: zero-length stitch -- must still be rejected;
- long spans: > 7.5 mm satin must still be split (genuine machine safety).
"""
import math
import tempfile
import unittest
from pathlib import Path

from src.embroidery.dst_io import export_dst, inspect_dst
from src.embroidery.machine_plan import Penetration, build_machine_plan
from src.embroidery.planner import StitchConfig, machine_stitches, plan_embroidery
from src.embroidery.satin import KIND_SATIN, KIND_TATAMI, Stitch
from src.embroidery.satin_safety import _split, smart_corner_fan

MM = 0.145           # legacy mm per cell used by the unit-level cases


def _len_mm(st, scale=MM):
    return math.hypot(st.x1 - st.x0, st.y1 - st.y0) * scale


def _svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
            f'{body}</svg>')


BAR = _svg(100, 20, '<rect x="12.5" y="9" width="75" height="2" fill="#c03030"/>')
STROKE07 = _svg(100, 20, '<path d="M12.5 10 H87.5" stroke="#c03030" '
                         'stroke-width="0.7" fill="none"/>')


class SafetyUnitTests(unittest.TestCase):
    def test_short_satin_crossbar_preserved(self):
        st = Stitch(0.0, 0.0, 2.0, 0.0, 0, KIND_SATIN, 1.1, 0)     # 0.29 mm
        self.assertLess(_len_mm(st), 0.4)
        self.assertEqual(_split(st, MM), [st])
        self.assertEqual(smart_corner_fan((st,), MM), (st,))

    def test_short_tatami_segment_preserved(self):
        st = Stitch(0.0, 0.0, 1.0, 0.0, 0, KIND_TATAMI, 1.4, 0)    # 0.145 mm
        self.assertEqual(_split(st, MM), [st])

    def test_zero_length_stitch_still_rejected(self):
        for kind in (KIND_SATIN, KIND_TATAMI):
            st = Stitch(5.0, 5.0, 5.0, 5.0, 0, kind, 1.1, 0)
            self.assertEqual(_split(st, MM), [], kind)
            self.assertEqual(smart_corner_fan((st,), MM), (), kind)

    def test_long_satin_span_still_split(self):
        length_cells = 20.0 / MM
        st = Stitch(0.0, 0.0, length_cells, 0.0, 0, KIND_SATIN, 1.1, 0)
        pieces = _split(st, MM)
        self.assertEqual(len(pieces), 3)                            # ceil(20/7.5)
        for p in pieces:
            self.assertLessEqual(_len_mm(p), 7.5 + 0.31)            # + overlap allowance
            self.assertGreater(_len_mm(p), 0.0)
        self.assertEqual(pieces[0].x0, 0.0)
        self.assertAlmostEqual(pieces[-1].x1, length_cells)

    def test_underlay_bridge_across_open_arc(self):
        from shapely.geometry import LineString, Polygon
        axis = [(7*math.cos(i*.05), 7*math.sin(i*.05)) for i in range(64)]
        arc = LineString(axis).buffer(1.3, cap_style=2, join_style=2)
        x, y, xmax, ymax = arc.bounds
        w, h = round((xmax-x)*12.5), round((ymax-y)*12.5)
        points = " ".join(f"{(a-x)*10},{(b-y)*10}" for a, b in arc.exterior.coords)
        svg = (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
               f'<polygon fill="#aa2211" points="{points}"/></svg>')
        cfg = StitchConfig(mm_per_px=.1, scale_provenance="caller", satin_max_hw=2.2,
                           satin_pitch=.4, satin_width=.524, underlay=True)
        plan = plan_embroidery(svg, cfg)
        self.assertEqual(len(plan.regions), 1)
        self.assertTrue(any(s.kind == KIND_SATIN for s in plan.stitches))
        self.assertEqual(machine_stitches(plan), plan.stitches)
        from src.embroidery.machine_plan import Jump
        allowed = Polygon(plan.regions[0].outline[0]).buffer(5)
        last = (plan.width/2, plan.height/2)
        for e in build_machine_plan(plan).events:
            if isinstance(e, (Penetration, Jump)):
                point = (plan.width/2 + e.x, plan.height/2 - e.y)
                if isinstance(e, Penetration) and e.via == "stitch":
                    self.assertTrue(allowed.covers(LineString([last, point])))
                last = point

    def test_corner_fan_still_inserted(self):
        def bar(cx, cy):
            return Stitch(cx - 2, cy - 2, cx + 2, cy + 2, 0, KIND_SATIN, 1.1, 0)
        prev, cur, nxt = bar(0, 0), bar(10, 0), bar(11, 10)         # sharp turn
        out = smart_corner_fan((prev, cur, nxt), MM)
        self.assertEqual(len(out), 4)                               # fan bridge added
        bridge = out[1]
        self.assertEqual((bridge.x0, bridge.y0, bridge.x1, bridge.y1), (0.0, 0.0, 11.0, 10.0))


class DownstreamPreservationTests(unittest.TestCase):
    def test_thin_bar_survives_safety_stage(self):
        plan = plan_embroidery(BAR, StitchConfig(work_scale=1.0))
        shorts = [s for s in plan.stitches
                  if s.kind == KIND_SATIN and _len_mm(s, plan.scale.mm_per_px) < 0.4]
        self.assertGreater(len(shorts), 0)                          # fixture sanity
        after = machine_stitches(plan)
        self.assertEqual(len([s for s in after if s.kind == KIND_SATIN]),
                         len([s for s in plan.stitches if s.kind == KIND_SATIN]))
        self.assertTrue(all(_len_mm(s, plan.scale.mm_per_px) > 0 for s in after))

    def test_thin_bar_reaches_machine_plan_and_dst(self):
        plan = plan_embroidery(BAR, StitchConfig(work_scale=1.0))
        mp = build_machine_plan(plan)
        pens = [e for e in mp.events if isinstance(e, Penetration)]
        self.assertGreaterEqual(len(pens), len(plan.stitches))
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "bar.dst"
            export_dst(plan, out)
            info = inspect_dst(out, include_records=True)
        records = info["records"]
        stitches = [r for r in records if r["kind"] == "stitch"]
        self.assertGreaterEqual(len(stitches), len(plan.stitches))
        ys = [r["y"] for r in stitches]                             # 0.1 mm units
        self.assertGreater((max(ys) - min(ys)) / 10.0, 0.1)         # bar has height in DST

    def test_thin_stroke_survives_to_dst(self):
        plan = plan_embroidery(STROKE07, StitchConfig(work_scale=1.0))
        self.assertGreater(len(plan.stitches), 0)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "stroke.dst"
            export_dst(plan, out)
            info = inspect_dst(out, include_records=True)
        self.assertGreater(sum(1 for r in info["records"] if r["kind"] == "stitch"), 0)

    def test_scaling_does_not_change_preservation(self):
        for cfg in (StitchConfig(work_scale=1.0),
                    StitchConfig(work_scale=1.0, mm_per_px=0.1)):
            plan = plan_embroidery(BAR, cfg)
            after = machine_stitches(plan)
            mpp = plan.scale.mm_per_px
            shorts_plan = [s for s in plan.stitches if _len_mm(s, mpp) < 0.4]
            self.assertGreater(len(shorts_plan), 0, cfg)
            self.assertEqual(len(after), len(plan.stitches), cfg)
            self.assertTrue(all(_len_mm(s, mpp) > 0 for s in after), cfg)


if __name__ == "__main__":
    unittest.main()
