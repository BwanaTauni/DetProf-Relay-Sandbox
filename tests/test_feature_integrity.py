"""Wave 2C: physical feature integrity across working resolutions.

Every case runs the real SVG -> StitchPlan pipeline at work scales 1x/2x/4x
with mm_per_px adjusted inversely, so the physical design is identical and
only the raster sampling changes. Tolerances are rasterization tolerances:
physical extents within ~10%, stitch counts non-collapsing and broadly
stable; presence/mode/diag decisions are asserted exactly (outside the
documented +-1-cell quantization band around thresholds).
"""
import math
import unittest

from src.embroidery.planner import StitchConfig, plan_embroidery
from src.embroidery.regions import LEGACY_MM_PER_PX

WS = (1.0, 2.0, 4.0)


def _svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
            f'{body}</svg>')


def _plans(svg):
    out = {}
    for ws in WS:
        cfg = StitchConfig(work_scale=ws, mm_per_px=LEGACY_MM_PER_PX / ws)
        out[ws] = plan_embroidery(svg, cfg)
    return out


def _bounds_mm(plan):
    mpp = plan.scale.mm_per_px
    xs = [s.x0 for s in plan.stitches] + [s.x1 for s in plan.stitches]
    ys = [s.y0 for s in plan.stitches] + [s.y1 for s in plan.stitches]
    return (min(xs) * mpp, min(ys) * mpp, max(xs) * mpp, max(ys) * mpp)


def _extents_mm(plan):
    x0, y0, x1, y1 = _bounds_mm(plan)
    return x1 - x0, y1 - y0


class ThinFeatureTests(unittest.TestCase):
    def test_thin_bar_75x2_stable(self):
        svg = _svg(100, 20, '<rect x="12.5" y="9" width="75" height="2" fill="#c03030"/>')
        plans = _plans(svg)
        widths = []
        for ws, plan in plans.items():
            self.assertEqual(len(plan.regions), 1, ws)
            self.assertEqual(plan.regions[0].mode, "satin_straight", ws)
            self.assertGreater(len(plan.stitches), 0, ws)
            w_mm, h_mm = _extents_mm(plan)
            widths.append(w_mm)
            self.assertGreater(h_mm, 0.1, ws)   # bar height represented
            self.assertLess(h_mm, 0.5, ws)
        for w in widths[1:]:
            self.assertAlmostEqual(w, widths[0], delta=0.10 * widths[0])

    def test_thin_stroke_07_stable(self):
        svg = _svg(100, 20, '<path d="M12.5 10 H87.5" stroke="#c03030" '
                            'stroke-width="0.7" fill="none"/>')
        plans = _plans(svg)
        widths = []
        for ws, plan in plans.items():
            self.assertEqual(len(plan.regions), 1, ws)
            self.assertEqual(plan.regions[0].mode, "satin_straight", ws)
            self.assertGreater(len(plan.stitches), 0, ws)
            widths.append(_extents_mm(plan)[0])
        for w in widths[1:]:
            self.assertAlmostEqual(w, widths[0], delta=0.10 * widths[0])

    def test_hairline_stroke_sews_as_centreline(self):
        # Below the satin minimum-segment width a stroke is represented by
        # centreline runs, not dropped (declared behaviour).
        svg = _svg(100, 20, '<path d="M12.5 10 H87.5" stroke="#c03030" '
                            'stroke-width="0.15" fill="none"/>')
        for ws, plan in _plans(svg).items():
            self.assertEqual(len(plan.regions), 1, ws)
            self.assertGreater(len(plan.stitches), 0, ws)
            self.assertTrue(all(s.kind == 1 for s in plan.stitches), ws)

    def test_curved_stroke_stable(self):
        svg = _svg(100, 60, '<path d="M12.5 50 A37.5 37.5 0 0 1 87.5 50" '
                            'stroke="#c03030" stroke-width="3" fill="none"/>')
        plans = _plans(svg)
        extents = []
        for ws, plan in plans.items():
            self.assertEqual(len(plan.regions), 1, ws)
            self.assertEqual(plan.regions[0].mode, "satin_curved", ws)
            self.assertGreater(len(plan.stitches), 20, ws)
            extents.append(_extents_mm(plan))
        for (w, h) in extents[1:]:
            self.assertAlmostEqual(w, extents[0][0], delta=0.10 * extents[0][0])
            self.assertAlmostEqual(h, extents[0][1], delta=0.12 * extents[0][1])

    def test_subcell_fill_rescued_at_raster(self):
        # A 0.4-unit fill whose rows fall between cell centres at 1x/2x was
        # lost entirely before W2C; supersampled rescue must recover it.
        svg = _svg(100, 20, '<rect x="12.5" y="10.55" width="75" height="0.4" fill="#c03030"/>')
        plans = _plans(svg)
        widths = []
        for ws, plan in plans.items():
            self.assertEqual(len(plan.regions), 1, ws)
            self.assertGreater(len(plan.stitches), 0, ws)
            widths.append(_extents_mm(plan)[0])
        self.assertGreaterEqual(plans[1.0].stats.get("raster_rescued_empty_masks", 0), 1)
        self.assertGreaterEqual(plans[2.0].stats.get("raster_rescued_empty_masks", 0), 1)
        for w in widths[1:]:
            self.assertAlmostEqual(w, widths[0], delta=0.10 * widths[0])


class TopologyAndAreaTests(unittest.TestCase):
    DUMBELL = ('<path fill-rule="evenodd" fill="#c03030" d="'
               'M10 15 H45 V28.5 H75 V15 H110 V45 H75 V31.5 H45 V45 H10 Z '
               'M20 22 H28 V30 H20 Z"/>')

    def test_neck_and_hole_preserved(self):
        svg = _svg(120, 60, self.DUMBELL)
        for ws, plan in _plans(svg).items():
            self.assertEqual(len(plan.regions), 1, ws)   # neck keeps one piece
            reg = plan.regions[0]
            self.assertTrue(reg.holes, ws)
            self.assertGreater(len(plan.stitches), 0, ws)
            # no mask cell with centre inside the shrunk hole rectangle
            holes = reg.holes[0][0]
            hx = (min(p[0] for p in holes), max(p[0] for p in holes))
            hy = (min(p[1] for p in holes), max(p[1] for p in holes))
            inset_x = 0.15 * (hx[1] - hx[0]); inset_y = 0.15 * (hy[1] - hy[0])
            sx = plan.width / 120.0
            filled = 0
            for gy in range(reg.bbox[1], reg.bbox[3]):
                for gx in range(reg.bbox[0], reg.bbox[2]):
                    wx, wy = (gx + 0.5) / sx, (gy + 0.5) / sx
                    if (hx[0] + inset_x < wx < hx[1] - inset_x
                            and hy[0] + inset_y < wy < hy[1] - inset_y):
                        filled += reg.mask[(gy - reg.bbox[1]) * reg.bw + (gx - reg.bbox[0])]
            self.assertEqual(filled, 0, ws)
            # stitches span both lobes (neck is sewn, not cut)
            w_mm, _ = _extents_mm(plan)
            self.assertGreater(w_mm, 12.0, ws)

    def _area_plans(self, size, y):
        svg = _svg(100, 100,
                   '<rect x="12.5" y="12.5" width="75" height="75" fill="#2060c0"/>'
                   f'<rect x="90" y="{y}" width="{size}" height="{size}" fill="#c03030"/>')
        return _plans(svg)

    def test_min_area_above_present_below_rejected(self):
        # default min_area = 4 legacy cells^2 = 0.0841 mm2; the reference
        # square pins the fit so the probe squares keep their nominal size.
        for ws, plan in self._area_plans(2.2, 49).items():
            small = [r for r in plan.regions if r.rgb == (192, 48, 48)]
            self.assertEqual(len(small), 1, ws)
        for ws, plan in self._area_plans(1.2, 49.4).items():
            small = [r for r in plan.regions if r.rgb == (192, 48, 48)]
            self.assertEqual(len(small), 0, ws)
            self.assertGreaterEqual(plan.stats.get("regions_below_min_area", 0), 1, ws)


class BroadControlTests(unittest.TestCase):
    def test_broad_tatami_stable(self):
        svg = _svg(100, 100, '<rect x="12.5" y="25" width="75" height="50" fill="#c03030"/>')
        plans = _plans(svg)
        counts, extents = [], []
        for ws, plan in plans.items():
            self.assertEqual(plan.regions[0].mode, "tatami", ws)
            counts.append(len(plan.stitches))
            extents.append(_extents_mm(plan))
        for c in counts[1:]:
            self.assertGreaterEqual(c, 0.8 * counts[0])
            self.assertLessEqual(c, 1.25 * counts[0])
        for (w, h) in extents[1:]:
            self.assertAlmostEqual(w, extents[0][0], delta=0.03 * extents[0][0])
            self.assertAlmostEqual(h, extents[0][1], delta=0.03 * extents[0][1])

    def test_broad_satin_stable(self):
        svg = _svg(100, 20, '<rect x="12.5" y="6" width="75" height="8" fill="#c03030"/>')
        plans = _plans(svg)
        counts = []
        for ws, plan in plans.items():
            self.assertEqual(plan.regions[0].mode, "satin_straight", ws)
            self.assertGreater(len(plan.stitches), 0, ws)
            counts.append(len(plan.stitches))
        for c in counts[1:]:
            self.assertGreaterEqual(c, 0.8 * counts[0])
            self.assertLessEqual(c, 1.25 * counts[0])


class GeneratorGuardTests(unittest.TestCase):
    def test_satin_column_not_erased_by_debris_filter(self):
        # All generated stitches are < 0.4 mm; the plan must still contain
        # them (generator minimum segment already enforced physically).
        svg = _svg(100, 20, '<rect x="12.5" y="9" width="75" height="2" fill="#c03030"/>')
        for ws, plan in _plans(svg).items():
            mean_mm = (sum(math.hypot(s.x1 - s.x0, s.y1 - s.y0) for s in plan.stitches)
                       / len(plan.stitches) * plan.scale.mm_per_px)
            self.assertLess(mean_mm, 0.4, ws)
            self.assertGreater(len(plan.stitches), 50, ws)
            self.assertEqual(plan.stats.get("skipped"), [], ws)

    def test_centreline_runs_are_physically_merged(self):
        from src.embroidery.plan_helpers import centerline_stitches
        from src.embroidery.regions import Region
        reg = Region(3, 0, 0, (0, 0, 0), (0, 0, 40, 1), 40,
                     bytearray(b"\x01" * 40), 0.5, 0.0, 0.0, "satin_straight", 0.0)
        stitches = centerline_stitches(reg, 1.1)
        self.assertTrue(stitches)
        lengths = [math.hypot(s.x1 - s.x0, s.y1 - s.y0) for s in stitches]
        # merged runs reach the 0.4 mm debris-filter length (2.76 legacy cells)
        self.assertGreaterEqual(max(lengths), 2.5)
        self.assertTrue(all(L >= 2.0 for L in lengths[:-1]))


if __name__ == "__main__":
    unittest.main()
