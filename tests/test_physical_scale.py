"""Wave 2B: explicit physical scale contract and scale-invariance tests.

Tolerances (rasterization, not byte identity): at working scale 1 one cell is
0.145 mm, so physical coordinates are compared within 0.3 mm (~2 legacy cells),
stitch counts within 10% and mean tatami length within 5% across resolutions.
Modes, region presence and routing decisions must match exactly.
"""
import math
import tempfile
import unittest
from pathlib import Path

from src.embroidery.dst_routes import split_background_jumps
from src.embroidery.machine_plan import build_machine_plan
from src.embroidery.png_io import write_png_rgba
from src.embroidery.planner import StitchConfig, plan_embroidery, plan_embroidery_png
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale
from src.embroidery.satin import Stitch, generate_straight_satin

DESIGN = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="70" viewBox="0 0 100 70">'
          '<rect x="10" y="10" width="50" height="30" fill="#c03030"/>'
          '<rect x="65" y="15" width="25" height="40" fill="#3060c0"/>'
          '<circle cx="35" cy="55" r="8" fill="#30a030"/></svg>')
TWO_RECTS = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60" viewBox="0 0 100 60">'
             '<rect x="10" y="15" width="25" height="25" fill="#c03030"/>'
             '<rect x="65" y="15" width="25" height="25" fill="#c03030"/></svg>')


def _plan_at(ws: float):
    cfg = StitchConfig(work_scale=ws, mm_per_px=LEGACY_MM_PER_PX / ws)
    return plan_embroidery(DESIGN, cfg), cfg


class ScaleInvarianceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans = {ws: _plan_at(ws) for ws in (1.0, 2.0, 4.0)}

    def test_physical_bounds_equivalent(self):
        bounds = {}
        for ws, (plan, cfg) in self.plans.items():
            bounds[ws] = (plan.width * cfg.mm_per_px, plan.height * cfg.mm_per_px)
        for ws in (2.0, 4.0):
            self.assertAlmostEqual(bounds[ws][0], bounds[1.0][0], delta=0.3)
            self.assertAlmostEqual(bounds[ws][1], bounds[1.0][1], delta=0.3)

    def test_stitch_coordinates_in_mm_equivalent(self):
        boxes = {}
        for ws, (plan, cfg) in self.plans.items():
            xs = [c * cfg.mm_per_px for s in plan.stitches for c in (s.x0, s.x1)]
            ys = [c * cfg.mm_per_px for s in plan.stitches for c in (s.y0, s.y1)]
            boxes[ws] = (min(xs), max(xs), min(ys), max(ys))
        for ws in (2.0, 4.0):
            for a, b in zip(boxes[ws], boxes[1.0]):
                self.assertAlmostEqual(a, b, delta=0.3)

    def test_classification_unchanged_by_resolution(self):
        modes = {ws: [r.mode for r in plan.regions] for ws, (plan, _) in self.plans.items()}
        self.assertEqual(modes[2.0], modes[1.0])
        self.assertEqual(modes[4.0], modes[1.0])

    def test_generator_pitch_in_mm_constant(self):
        means = {}
        for ws, (plan, cfg) in self.plans.items():
            tat = [s for s in plan.stitches if s.kind == 0]
            self.assertGreater(len(tat), 100)  # min-stitch filter must not erase tatami
            means[ws] = (sum(math.hypot(s.x1 - s.x0, s.y1 - s.y0) for s in tat)
                         / len(tat) * cfg.mm_per_px)
        for ws in (2.0, 4.0):
            self.assertAlmostEqual(means[ws], means[1.0], delta=0.05 * means[1.0])

    def test_stitch_counts_consistent(self):
        counts = {ws: len(plan.stitches) for ws, (plan, _) in self.plans.items()}
        for ws in (2.0, 4.0):
            self.assertAlmostEqual(counts[ws], counts[1.0], delta=0.10 * counts[1.0])

    def test_small_region_present_at_all_resolutions(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60" '
               'viewBox="0 0 100 60"><rect x="10" y="10" width="60" height="35" fill="#c03030"/>'
               '<rect x="80" y="45" width="3" height="3" fill="#3060c0"/></svg>')
        counts = set()
        for ws in (1.0, 2.0, 4.0):
            cfg = StitchConfig(work_scale=ws, mm_per_px=LEGACY_MM_PER_PX / ws)
            plan = plan_embroidery(svg, cfg)
            counts.add(len(plan.regions))
            # minimum-area decision is physical: the 3x3 square survives everywhere
            self.assertTrue(any(r.rgb == (48, 96, 192) for r in plan.regions))
        self.assertEqual(len(counts), 1)

    def test_background_routing_threshold_physical(self):
        for ws in (1.0, 2.0, 4.0):
            cfg = StitchConfig(work_scale=ws, mm_per_px=LEGACY_MM_PER_PX / ws)
            plan = plan_embroidery(TWO_RECTS, cfg)
            scale = plan.scale
            first = plan.regions[0]
            y = (first.bbox[1] + first.bbox[3]) // 2
            end = Stitch(first.bbox[2] - 1, y, first.bbox[2] - 2, y,
                         first.color_id, 0, 1.0, first.rid)
            far = Stitch(end.x1 + scale.cells(3.0), y, end.x1 + scale.cells(4.0), y,
                         first.color_id, 0, 1.0, first.rid)
            near = Stitch(end.x1 + scale.cells(1.0), y, end.x1 + scale.cells(2.0), y,
                          first.color_id, 0, 1.0, first.rid)
            # 3.0 mm over background > 2.2 mm threshold -> split (virtual region id)
            split = split_background_jumps(plan, [end, far], scale)
            self.assertLess(split[1].region_id, 0)
            # 1.0 mm gap stays in the same block at every resolution
            kept = split_background_jumps(plan, [end, near], scale)
            self.assertEqual(kept[1].region_id, first.rid)


class ScaleContractTests(unittest.TestCase):
    def test_legacy_roundtrip_of_config_constants(self):
        scale = PhysicalScale(LEGACY_MM_PER_PX)
        for legacy_cells in (1.22, 9.2, 1.46, 0.84, 1.10, 5.4, 11.5, 8.0):
            self.assertEqual(scale.cells(legacy_cells * LEGACY_MM_PER_PX), legacy_cells)
        self.assertEqual(scale.area_cells(4 * LEGACY_MM_PER_PX ** 2), 4.0)

    def test_provenance_defaults_and_explicit(self):
        plan_default = plan_embroidery(DESIGN, StitchConfig())
        self.assertEqual(plan_default.scale, PhysicalScale(LEGACY_MM_PER_PX, "assumed"))
        plan_explicit = plan_embroidery(DESIGN, StitchConfig(mm_per_px=0.1))
        self.assertEqual(plan_explicit.scale, PhysicalScale(0.1, "caller"))
        plan_marked = plan_embroidery(DESIGN, StitchConfig(scale_provenance="caller"))
        self.assertEqual(plan_marked.scale.provenance, "caller")

    def test_png_plan_scale_provenance_assumed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.png"
            rgba = bytearray(30 * 30 * 4)
            for i in range(0, len(rgba), 4):
                rgba[i:i + 4] = bytes((200, 30, 30, 255))
            write_png_rgba(path, 30, 30, rgba)
            plan = plan_embroidery_png(path)
        self.assertEqual(plan.scale, PhysicalScale(LEGACY_MM_PER_PX, "assumed"))

    def test_builder_consumes_plan_scale(self):
        plan, _cfg = _plan_at(2.0)
        plan_b = build_machine_plan(plan)
        self.assertEqual(plan_b.mm_per_px, LEGACY_MM_PER_PX / 2)
        self.assertEqual(plan_b.scale_provenance, "caller")
        plan_b_explicit = build_machine_plan(plan, LEGACY_MM_PER_PX / 2)
        self.assertEqual(plan_b_explicit.mm_per_px, LEGACY_MM_PER_PX / 2)

    def test_builder_conflict_explicit_argument_wins_and_is_recorded(self):
        plan, _cfg = _plan_at(2.0)  # caller scale 0.0725
        # Defined conflict behavior: an explicit export-time mm_per_px wins over
        # the plan's digitization scale and is recorded verbatim in B.
        plan_b = build_machine_plan(plan, LEGACY_MM_PER_PX)
        self.assertEqual(plan_b.mm_per_px, LEGACY_MM_PER_PX)
        self.assertEqual(plan_b.scale_provenance, "caller")
        # None consumes the plan scale instead.
        self.assertEqual(build_machine_plan(plan).mm_per_px, LEGACY_MM_PER_PX / 2)
        with self.assertRaises(ValueError):
            build_machine_plan(plan, 0.0)

    def test_builder_explicit_override_for_assumed_plan(self):
        plan = plan_embroidery(DESIGN, StitchConfig())  # assumed legacy scale
        plan_b = build_machine_plan(plan, 0.1)
        self.assertEqual(plan_b.mm_per_px, 0.1)
        self.assertEqual(plan_b.scale_provenance, "assumed")

    def test_satin_small_area_threshold_uses_plan_scale(self):
        from src.embroidery.regions import Region
        bw, bh = 40, 25
        region = Region(1, 0, 0, (0, 0, 0), (0, 0, bw, bh), bw * bh,
                        bytearray(b"\x01" * (bw * bh)), 5.0, 0.0, 0.0,
                        "satin_straight", 0.0)
        legacy = generate_straight_satin(region, 0.84, 0.45, 2.0,
                                         scale=PhysicalScale(LEGACY_MM_PER_PX))
        fine = generate_straight_satin(region, 0.84 * 4, 0.45 * 4, 2.0 * 4,
                                       scale=PhysicalScale(LEGACY_MM_PER_PX / 4))
        self.assertTrue(legacy and fine)
        # legacy: 1000 cells = 21 mm2 > 12 -> no flattening cap (width up to 2.0)
        self.assertGreater(max(s.width for s in legacy), 0.85)
        # ws4 scale: 1000 cells = 1.3 mm2 < 12 -> width capped at 0.85 legacy cells-equivalent
        self.assertLessEqual(max(s.width for s in fine), 0.85 * 4 + 1e-9)

    def test_invalid_scale_rejected(self):
        with self.assertRaises(ValueError):
            PhysicalScale(0.0)
        with self.assertRaises(ValueError):
            PhysicalScale(-0.1)
        with self.assertRaises(ValueError):
            PhysicalScale(0.145, "measured-unknown")


if __name__ == "__main__":
    unittest.main()
