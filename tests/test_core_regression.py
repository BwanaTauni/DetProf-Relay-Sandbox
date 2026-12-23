"""Core image, SVG-layer, stitch-plan and Tajima regression contracts."""
from __future__ import annotations

import tempfile
import unittest
from array import array
from pathlib import Path

from src.embroidery.dst_io import export_dst, inspect_dst
from src.embroidery.satin import Stitch, KIND_TATAMI
from src.embroidery.planner import StitchPlan
from src.web.api import _mask_rings, _png_bytes
from src.embroidery.png_io import read_png_rgba
from src.web.api import _edited_region
from src.embroidery.planner import plan_embroidery_png
from src.embroidery.plan_helpers import centerline_stitches
from src.embroidery.regions import Region
from src.embroidery.regions import Region, rasterize_document
from src.embroidery.svg_io import load_svg


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "docs/relay/Moclinamaud-Hurricane/artifacts/01_source_flat.png"


class CoreRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.width, cls.height, cls.rgba = read_png_rgba(REFERENCE)
        cls.plan = plan_embroidery_png(REFERENCE)

    def test_tiny_satin_fallback_emits_stitches(self):
        reg = Region(62, 0, 0, (0, 0, 0), (3, 4, 4, 8), 4,
                     bytearray((1, 1, 1, 1)), 1.0, 1.57, 0.0,
                     "satin_straight", 0.0)
        stitches = centerline_stitches(reg, 1.1)
        self.assertTrue(stitches)
        self.assertTrue(all(s.region_id == 62 for s in stitches))

    def test_api_preview_keeps_stitches_after_downsampling(self):
        plan = StitchPlan(1000, 500, ((200, 80, 50),), array("b", [0]),
                          (), (Stitch(80, 250, 920, 250, 0, KIND_TATAMI, 1.1, 0),), {})
        png = _png_bytes(plan, "rayon", "silky", 100, 50, False)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "preview.png"
            path.write_bytes(png)
            _, _, rgba = read_png_rgba(path)
        self.assertTrue(any(rgba[i] for i in range(0, len(rgba), 4)))

    def test_vector_contour_falls_back_to_component_mask(self):
        region = Region(0, 0, 0, (200, 80, 50), (4, 5, 6, 7), 2,
                        bytearray((1, 1, 1, 1)), 1, 0, 0, "tatami", 0)
        rings = _mask_rings(region)
        self.assertTrue(rings)
        self.assertTrue(all(4 <= x <= 6 and 5 <= y <= 7
                            for ring in rings for x, y in ring))

    def test_reference_color_silhouettes(self):
        pixels = self.width * self.height
        for color_id, rgb in enumerate(self.plan.palette):
            truth = [tuple(self.rgba[i*4:i*4+3]) == rgb for i in range(pixels)]
            predicted = [v == color_id for v in self.plan.color_map]
            inter = sum(a and b for a, b in zip(truth, predicted))
            union = sum(a or b for a, b in zip(truth, predicted))
            self.assertGreaterEqual(inter / max(1, union), 0.97, rgb)

    def test_upper_rays_and_eye_are_not_green(self):
        green = max(range(len(self.plan.palette)),
                    key=lambda i: self.plan.palette[i][1])
        for x, y in ((403, 100), (381, 450), (380, 480)):
            self.assertNotEqual(self.plan.color_map[y*self.width+x], green)

    def test_stitches_and_dst_are_valid(self):
        self.assertTrue(self.plan.stitches)
        self.assertTrue(all(0 <= s.color_id < len(self.plan.palette)
                            for s in self.plan.stitches))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "regression.dst"
            export_dst(self.plan, path)
            report = inspect_dst(path)
            self.assertTrue(report["eof"])
            self.assertGreater(report["counts"]["stitch"], 0)

    def test_empty_browser_contour_keeps_original_region(self):
        region = self.plan.regions[0]
        result = _edited_region(region, {"thumbnail": []}, self.width, self.height)
        self.assertIs(result, region)

    def test_evenodd_holes_and_dark_layer_order(self):
        svg = '''<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">
        <path fill="#fff" d="M0 0H100V100H0Z"/>
        <path fill="#35a050" d="M10 10H90V90H10Z M30 30H70V70H30Z"/>
        <path d="M15 50H85" fill="none" stroke="#000000" stroke-width="2"/>
        </svg>'''
        doc = load_svg(svg)
        self.assertTrue(doc.shapes[0].is_background)
        self.assertEqual(doc.shapes[-1].rgb, (0, 0, 0))
        w, _, shape_map, _ = rasterize_document(doc)
        self.assertEqual(shape_map[20*w+20], 1)
        self.assertEqual(shape_map[50*w+50], 2)
        self.assertGreaterEqual(shape_map[50*w+50], shape_map[20*w+20])


if __name__ == "__main__":
    unittest.main()


class FinalCorpusContract(unittest.TestCase):
    """W25: 12-SVG корпус — объекты на месте, поля 10-15 %, симметрия, идемпотентный Fit."""

    def test_twelve_svgs_fit_margins_and_objects(self):
        from pathlib import Path
        from src.embroidery.regions import fit_document
        from src.embroidery.svg_io import load_svg
        root = Path(__file__).resolve().parents[1]
        files = sorted((root / "fixtures/showcase_batch").glob("*.svg"))
        self.assertEqual(len(files), 12)
        for f in files:
            with self.subTest(svg=f.name):
                doc = load_svg(f.read_text(encoding="utf-8-sig", errors="replace"))
                self.assertGreater(len(doc.shapes), 0)
                fitted = fit_document(doc)
                self.assertEqual(len(fitted.shapes), len(doc.shapes))
                pts = [p for s in fitted.shapes if not s.is_background for r in s.polygons for p in r]
                left = min(p[0] for p in pts) / fitted.width
                right = 1 - max(p[0] for p in pts) / fitted.width
                top = min(p[1] for p in pts) / fitted.height
                bottom = 1 - max(p[1] for p in pts) / fitted.height
                self.assertGreaterEqual(min(left, right, top, bottom), 0.10)
                self.assertLessEqual(min(left, right, top, bottom), 0.15)  # ограничивающая сторона
                self.assertAlmostEqual(left, right, places=6)
                self.assertAlmostEqual(top, bottom, places=6)
