"""Wave 2B.1: integration boundaries — tatami scale threading, web unit
conversion, and DST export scale resolution.

Tolerances are rasterization tolerances (see test_physical_scale): stitch
counts within ~25% and mean lengths within ~40% across replans/resolutions;
scale metadata and override precedence are asserted exactly.
"""
import math
import tempfile
import unittest
from pathlib import Path

from src.embroidery.dst_io import export_dst
from src.embroidery.machine_plan import build_machine_plan
from src.embroidery.planner import StitchConfig, plan_embroidery
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale, Region
from src.embroidery.tatami import generate_underlay
from src.web.api import ApiState, load_file
from src.web.svg_replan import render_vector_plan

RECT = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="70" viewBox="0 0 100 70">'
        '<rect x="10" y="10" width="70" height="45" fill="#c03030"/></svg>')


def _mean_len_mm(plan, kind=None):
    stitches = [s for s in plan.stitches if kind is None or s.kind == kind]
    if not stitches:
        return 0.0
    return (sum(math.hypot(s.x1 - s.x0, s.y1 - s.y0) for s in stitches)
            / len(stitches) * plan.scale.mm_per_px)


class DstScaleResolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        cfg = StitchConfig(work_scale=2.0, mm_per_px=LEGACY_MM_PER_PX / 2)
        self.plan = plan_embroidery(RECT, cfg)  # caller scale 0.0725

    def _export(self, name, **kw):
        path = Path(self.tmp.name) / name
        export_dst(self.plan, path, **kw)
        return path.read_bytes()

    def test_export_without_override_uses_plan_scale(self):
        omitted = self._export("omitted.dst")
        explicit = self._export("explicit.dst", mm_per_px=self.plan.scale.mm_per_px)
        legacy = self._export("legacy.dst", mm_per_px=LEGACY_MM_PER_PX)
        self.assertEqual(omitted, explicit)       # omitted == plan scale, exactly
        self.assertNotEqual(omitted, legacy)      # never silently 0.145

    def test_build_without_override_records_plan_scale_in_b(self):
        plan_b = build_machine_plan(self.plan)
        self.assertEqual(plan_b.mm_per_px, self.plan.scale.mm_per_px)
        self.assertEqual(plan_b.scale_provenance, "caller")

    def test_explicit_override_wins_and_is_recorded(self):
        plan_b = build_machine_plan(self.plan, LEGACY_MM_PER_PX)
        self.assertEqual(plan_b.mm_per_px, LEGACY_MM_PER_PX)
        self.assertEqual(plan_b.scale_provenance, "caller")

    def test_invalid_override_rejected(self):
        with self.assertRaises(ValueError):
            build_machine_plan(self.plan, 0.0)
        with self.assertRaises(ValueError):
            self._export("bad.dst", mm_per_px=-1.0)

    def test_legacy_plan_export_compatible(self):
        plan = plan_embroidery(RECT, StitchConfig())
        p1 = Path(self.tmp.name) / "a.dst"
        p2 = Path(self.tmp.name) / "b.dst"
        export_dst(plan, p1)
        export_dst(plan, p2, mm_per_px=LEGACY_MM_PER_PX)
        self.assertEqual(p1.read_bytes(), p2.read_bytes())


class WebScaleTests(unittest.TestCase):
    def _render(self, density, width_mm=90.0):
        state = ApiState()
        load_file(state, {"filename": "t.svg", "file": RECT.encode()})
        payload = {"width_mm": width_mm, "height_mm": width_mm * 0.6,
                   "density": density, "pull_comp": 0.45, "regions": {},
                   "material": "rayon", "texture": "silky"}
        return render_vector_plan(state.plan, payload, state.source_url)

    def test_fabric_preserves_tatami_scale_after_angle_edit(self):
        from unittest.mock import patch
        from src.embroidery import plan_helpers
        state = ApiState()
        load_file(state, {"filename": "t.svg", "file": RECT.encode()})
        # Like _edited_plan_for_quality, replan from the immutable import on each edit.
        for angle in (17, 73, 17):
            payload = dict(width_mm=20, height_mm=14, density=4.2, material="rayon",
                           regions={"0": {"type": "tatami", "angle": angle}})
            control = render_vector_plan(state.plan, payload, state.source_url)
            with patch.object(plan_helpers, "_push_compensate", wraps=plan_helpers._push_compensate) as push:
                base = render_vector_plan(state.plan, dict(payload, fabric="cotton_twill"), state.source_url)
            self.assertEqual(push.call_args.args[2], PhysicalScale(.1, "caller"))
            self.assertTrue(push.call_args.kwargs["rows"])
            self.assertAlmostEqual(base.regions[0].stitch_angle, math.radians(angle))
            self.assertEqual(base.stitches, control.stitches)
            self.assertEqual(build_machine_plan(base).events, build_machine_plan(control).events)

    def test_fabric_distinguishes_assumed_and_explicit_legacy_grid(self):
        from unittest.mock import patch
        from src.embroidery import plan_helpers
        for provenance in ("assumed", "caller"):
            base = plan_embroidery(RECT, StitchConfig(scale_provenance=provenance))
            payload = dict(fabric="cotton_twill", regions={"0": {"type": "tatami", "angle": 17}})
            with patch.object(plan_helpers, "_push_compensate", wraps=plan_helpers._push_compensate) as push:
                render_vector_plan(base, payload)
            self.assertEqual(push.call_args.args[2], base.scale)
            self.assertEqual(push.call_args.kwargs["rows"], provenance == "caller")

    def test_plan_scale_matches_resized_grid(self):
        plan = self._render(1.22, 90.0)
        self.assertAlmostEqual(plan.scale.mm_per_px, 90.0 / plan.width, places=9)
        self.assertEqual(plan.scale.provenance, "caller")

    def test_pixel_density_converted_at_web_boundary(self):
        # UI "density" is the tatami pitch in working px (slider labelled px):
        # doubling it must widen the physical row spacing (fewer rows by ~2x),
        # preserving the pre-W2B UI meaning after the mm conversion.
        tight = self._render(1.22)
        wide = self._render(2.44)
        n_tight = sum(1 for s in tight.stitches if s.kind == 0)
        n_wide = sum(1 for s in wide.stitches if s.kind == 0)
        self.assertGreater(n_tight, n_wide * 1.5)

    def test_physical_pitch_survives_resize(self):
        wide = self._render(1.22, 90.0)
        narrow = self._render(1.22, 45.0)
        # tatami_len default is 9.2 legacy px = 1.334 mm; mean stitch length in mm
        # stays in that physical neighbourhood at both target sizes.
        for plan in (wide, narrow):
            mean_mm = _mean_len_mm(plan, kind=0)
            self.assertGreater(mean_mm, 0.7)
            self.assertLess(mean_mm, 2.0)
        self.assertAlmostEqual(_mean_len_mm(wide, 0), _mean_len_mm(narrow, 0),
                               delta=0.4 * _mean_len_mm(wide, 0))


class TatamiScaleTests(unittest.TestCase):
    def _region(self, area=1000):
        bw, bh = 40, 25
        return Region(1, 0, 0, (0, 0, 0), (0, 0, bw, bh), area,
                      bytearray(b"\x01" * (bw * bh)), 5.0, 0.0, 0.0, "tatami", 0.0)

    def test_underlay_area_gate_uses_physical_scale(self):
        region = self._region()
        legacy = generate_underlay(region, 5.4, 9.2, 1.46,
                                   scale=PhysicalScale(LEGACY_MM_PER_PX))
        fine = generate_underlay(region, 5.4 * 4, 9.2 * 4, 1.46 * 4,
                                 scale=PhysicalScale(LEGACY_MM_PER_PX / 4))
        self.assertTrue(legacy)   # 1000 cells = 21 mm2 >= 9.45 mm2 gate
        self.assertEqual(fine, [])  # same cell area is 1.3 mm2 at the finer scale

    def test_motif_and_underlay_pitch_invariant(self):
        plans = {}
        for ws in (1.0, 2.0):
            cfg = StitchConfig(work_scale=ws, mm_per_px=LEGACY_MM_PER_PX / ws,
                               motif="diamonds", underlay=True)
            plans[ws] = plan_embroidery(RECT, cfg)
        for plan in plans.values():
            self.assertTrue(any(s.kind == 2 for s in plan.stitches))  # underlay present
            self.assertTrue(plan.stitches)
        ratio = len(plans[2.0].stitches) / len(plans[1.0].stitches)
        self.assertGreater(ratio, 0.7)
        self.assertLess(ratio, 1.4)
        self.assertAlmostEqual(_mean_len_mm(plans[2.0]), _mean_len_mm(plans[1.0]),
                               delta=0.35 * _mean_len_mm(plans[1.0]))


if __name__ == "__main__":
    unittest.main()
