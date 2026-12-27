"""Wave 2A: C-01 PNG Region construction and C-07 nonzero fill-rule topology."""
import tempfile
import unittest
from array import array
from pathlib import Path

from src.embroidery.dst_routes import Coverage
from src.embroidery.png_io import write_png_rgba
from src.embroidery.planner import StitchConfig, plan_embroidery, plan_embroidery_png
from src.embroidery.regions import extract_regions_from_maps


def _red_square_png(path: Path) -> None:
    w = h = 60
    rgba = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 4
            rgba[i:i + 4] = (bytes((200, 30, 30, 255)) if 10 <= x < 50 and 20 <= y < 45
                             else bytes((240, 240, 240, 255)))
    write_png_rgba(path, w, h, rgba)


class PngRegionConstructionTests(unittest.TestCase):
    """C-01: runtime Region objects from the PNG path carry correct field semantics."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.png = Path(cls.tmp.name) / "red.png"
        _red_square_png(cls.png)
        cls.plan = plan_embroidery_png(cls.png)
        cls.drop_plan = plan_embroidery_png(cls.png, drop_bg=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_foreground_region_is_not_background(self):
        red = [r for r in self.plan.regions if r.rgb == (200, 30, 30)]
        self.assertTrue(red)
        for region in red:
            self.assertIs(region.is_background, False)

    def test_outline_contains_contour_data(self):
        red = [r for r in self.plan.regions if r.rgb == (200, 30, 30)]
        self.assertTrue(red)
        for region in red:
            self.assertIsInstance(region.outline, tuple)
            self.assertTrue(region.outline)
            for ring in region.outline:
                self.assertGreaterEqual(len(ring), 3)
                for point in ring:
                    self.assertEqual(len(point), 2)

    def test_rings_and_holes_semantics_preserved(self):
        # PNG regions never carried vector rings/holes; C-01 must not invent them.
        for region in self.plan.regions:
            self.assertEqual(region.rings, ())
            self.assertEqual(region.holes, ())

    def test_coverage_inside_and_outside_artwork(self):
        # drop_bg removes the surround colour from the palette, so only artwork remains.
        self.assertTrue([r for r in self.drop_plan.regions if r.rgb == (200, 30, 30)])
        cov = Coverage(self.drop_plan.regions, self.drop_plan.width, self.drop_plan.height)
        self.assertTrue(cov.covers(30, 32))    # inside the red rectangle
        self.assertFalse(cov.covers(5, 5))     # dropped background surround

    def test_background_ids_propagated_when_supplied(self):
        gw, gh = 20, 10
        smap = array("h", [0] * 10 * gh + [1] * 10 * gh)
        # rebuild row-major: left half sid 0, right half sid 1
        smap = array("h", [(0 if x < 10 else 1) for y in range(gh) for x in range(gw)])
        cmap = array("b", [(0 if x < 10 else 1) for y in range(gh) for x in range(gw)])
        ring0 = ((0, 0), (10, 0), (10, 10), (0, 10))
        ring1 = ((10, 0), (20, 0), (20, 10), (10, 10))
        regions = extract_regions_from_maps(
            gw, gh, smap, cmap, ((255, 0, 0), (0, 0, 255)), 13.5, 4,
            ((ring0,), (ring1,)), background_ids=(1,))
        by_sid = {r.shape_id: r for r in regions}
        self.assertIs(by_sid[0].is_background, False)
        self.assertIs(by_sid[1].is_background, True)
        self.assertEqual(by_sid[0].outline, (ring0,))
        self.assertEqual(by_sid[1].outline, (ring1,))

    def test_svg_region_construction_unchanged(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="60" height="40" '
               'viewBox="0 0 60 40"><rect x="10" y="10" width="30" height="18" '
               'fill="#c03030"/></svg>')
        plan = plan_embroidery(svg, StitchConfig())
        self.assertTrue(plan.regions)
        for region in plan.regions:
            self.assertIs(region.is_background, False)
            self.assertIsInstance(region.outline, tuple)
            self.assertEqual(len(region.rings), 1)   # exterior world ring
            self.assertEqual(region.holes, ())


def _filled(plan, x, y) -> bool:
    for region in plan.regions:
        if region.bbox[0] <= x < region.bbox[2] and region.bbox[1] <= y < region.bbox[3]:
            if region.mask[(y - region.bbox[1]) * region.bw + (x - region.bbox[0])]:
                return True
    return False


def _ring_centre(ring) -> tuple[int, int]:
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return int((min(xs) + max(xs)) / 2), int((min(ys) + max(ys)) / 2)


def _svg(d: str, rule: str) -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
            f'viewBox="0 0 100 100"><path fill="#c03030" fill-rule="{rule}" '
            f'd="{d}"/></svg>')


_OUTER = "M10 10 H90 V90 H10 Z"
_INNER_SAME = "M30 30 H70 V70 H30 Z"       # same rotational direction as _OUTER
_INNER_REV = "M30 30 V70 H70 V30 Z"        # reversed rotational direction
_MID_SAME = "M20 20 H80 V80 H20 Z"
_MID_REV = "M20 20 V80 H80 V20 Z"
_CORE_SAME = "M35 35 H65 V65 H35 Z"
_CORE_REV = "M35 35 V65 H65 V35 Z"
_BIG_OUTER = "M5 5 H95 V95 H5 Z"


class FillRuleTopologyTests(unittest.TestCase):
    """C-07: filled topology must follow the fill rule, checked by point coverage."""

    def test_evenodd_nested_rings(self):
        plan = plan_embroidery(_svg(f"{_OUTER} {_INNER_SAME}", "evenodd"), StitchConfig())
        self.assertEqual(len(plan.regions), 1)
        region = plan.regions[0]
        self.assertEqual(len(region.holes), 1)
        cx, cy = _ring_centre(region.holes[0][0])
        self.assertFalse(_filled(plan, cx, cy))                       # hole is empty
        self.assertTrue(_filled(plan, region.bbox[0] + 2, cy))        # ring band filled

    def test_nonzero_same_orientation_child_stays_filled(self):
        plan = plan_embroidery(_svg(f"{_OUTER} {_INNER_SAME}", "nonzero"), StitchConfig())
        self.assertEqual(len(plan.regions), 1)
        region = plan.regions[0]
        self.assertEqual(region.holes, ())                            # no artificial hole
        cx = (region.bbox[0] + region.bbox[2]) // 2
        cy = (region.bbox[1] + region.bbox[3]) // 2
        self.assertTrue(_filled(plan, cx, cy))                        # centre filled (winding 2)

    def test_nonzero_reversed_inner_ring_is_hole(self):
        plan = plan_embroidery(_svg(f"{_OUTER} {_INNER_REV}", "nonzero"), StitchConfig())
        self.assertEqual(len(plan.regions), 1)
        region = plan.regions[0]
        self.assertEqual(len(region.holes), 1)
        cx, cy = _ring_centre(region.holes[0][0])
        self.assertFalse(_filled(plan, cx, cy))                       # winding 0 hole
        self.assertTrue(_filled(plan, region.bbox[0] + 2, cy))

    def test_nonzero_triple_winding_all_filled(self):
        # outer +1, middle +1 (cumulative 2), core -1 (cumulative 1): filled throughout.
        plan = plan_embroidery(_svg(f"{_BIG_OUTER} {_MID_SAME} {_CORE_REV}", "nonzero"),
                               StitchConfig())
        self.assertEqual(len(plan.regions), 1)
        region = plan.regions[0]
        self.assertEqual(region.holes, ())
        cx = (region.bbox[0] + region.bbox[2]) // 2
        cy = (region.bbox[1] + region.bbox[3]) // 2
        self.assertTrue(_filled(plan, cx, cy))

    def test_nonzero_triple_winding_hole_and_island(self):
        # outer +1, middle -1 (cumulative 0: hole), core +1 (cumulative 1: island).
        plan = plan_embroidery(_svg(f"{_BIG_OUTER} {_MID_REV} {_CORE_SAME}", "nonzero"),
                               StitchConfig())
        self.assertEqual(len(plan.regions), 2)
        outer = plan.regions[0]
        self.assertEqual(len(outer.holes), 1)
        hx, hy = _ring_centre(outer.holes[0][0])
        # annulus point halfway between the outer edge and the hole edge
        hole_x0 = min(p[0] for p in outer.holes[0][0])
        band_x = int((outer.bbox[0] + hole_x0) / 2)
        self.assertTrue(_filled(plan, band_x, hy))                    # annulus filled
        self.assertTrue(_filled(plan, hx, hy))                        # island centre filled


if __name__ == "__main__":
    unittest.main()
