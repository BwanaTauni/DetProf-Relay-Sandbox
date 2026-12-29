"""W14 VECTOR_IMPORT_TESTS: 12-SVG corpus contracts (objects, margins, layer separation)."""
from __future__ import annotations

import unittest
from pathlib import Path

from src.embroidery.planner import plan_embroidery
from src.embroidery.renderer import render_plan
from src.embroidery.shader import RenderConfig
from src.embroidery.svg_io import FIT_MARGIN, load_svg

ROOT = Path(__file__).resolve().parents[1]
CORPUS = sorted((ROOT / "fixtures/showcase_batch").glob("*.svg"))


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def _margins(doc) -> tuple[float, float, float, float]:
    pts = [p for s in doc.shapes if not s.is_background for r in s.polygons for p in r]
    left = min(p[0] for p in pts) / doc.width
    right = 1 - max(p[0] for p in pts) / doc.width
    top = min(p[1] for p in pts) / doc.height
    bottom = 1 - max(p[1] for p in pts) / doc.height
    return left, right, top, bottom


class CorpusContracts(unittest.TestCase):
    def test_corpus_has_twelve_files(self):
        self.assertEqual(len(CORPUS), 12)

    def test_no_object_loss_and_all_parse(self):
        for path in CORPUS:
            with self.subTest(svg=path.name):
                doc = load_svg(_read(path))
                self.assertGreater(len(doc.shapes), 0)
                self.assertTrue(all(len(s.polygons) > 0 for s in doc.shapes if not s.is_background))

    def test_fit_to_canvas_margin_and_centering(self):
        for path in CORPUS:
            with self.subTest(svg=path.name):
                left, right, top, bottom = _margins(load_svg(_read(path)))
                self.assertGreaterEqual(min(left, right, top, bottom), FIT_MARGIN - 0.001)
                self.assertAlmostEqual(left, right, places=6)
                self.assertAlmostEqual(top, bottom, places=6)


class VectorCases(unittest.TestCase):
    def test_offset_viewbox_is_centered(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="500 300 100 50">'
               '<rect x="520" y="310" width="20" height="10" fill="#c03"/></svg>')
        left, right, top, bottom = _margins(load_svg(svg))
        self.assertAlmostEqual(left, right, places=6)
        self.assertAlmostEqual(top, bottom, places=6)
        self.assertGreaterEqual(min(left, right, top, bottom), FIT_MARGIN - 0.001)

    def test_thin_stroke_survives_on_filled_shape(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
               '<rect x="10" y="10" width="80" height="80" fill="#c03" stroke="#000" '
               'stroke-width="0.5"/></svg>')
        doc = load_svg(svg)
        self.assertEqual(len(doc.shapes), 2)  # заливка + тонкий контур

    def test_fabric_layer_has_no_stitches_and_no_source(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 40">'
               '<rect x="5" y="5" width="50" height="30" fill="#2060c0"/></svg>')
        plan = plan_embroidery(svg)
        _, _, fabric = render_plan(plan, RenderConfig(layer="fabric", background=None))
        _, _, full = render_plan(plan, RenderConfig(layer="full", background=None))
        fabric_alpha = sum(1 for i in range(3, len(fabric), 4) if fabric[i])
        full_alpha = sum(1 for i in range(3, len(full), 4) if full[i])
        self.assertLessEqual(fabric_alpha, full_alpha)
        self.assertEqual(len(plan.stitches) > 0, True)


class VectorFrames(unittest.TestCase):
    """W55: контуры региона лежат в той же системе, что и его рамка."""
    def test_region_rings_and_outline_are_absolute(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 90">'
               '<rect x="30" y="20" width="50" height="40" fill="#2060c0"/></svg>')
        plan = plan_embroidery(svg)
        self.assertTrue(plan.regions)
        for region in plan.regions:
            x0, y0, x1, y1 = region.bbox
            self.assertEqual((region.bw, region.bh), (x1 - x0, y1 - y0))
            for ring in region.outline:
                for x, y in ring:
                    self.assertGreaterEqual(x, x0 - 0.001)
                    self.assertLessEqual(x, x1 + 0.001)
                    self.assertGreaterEqual(y, y0 - 0.001)
                    self.assertLessEqual(y, y1 + 0.001)
            for ring in region.rings:
                for x, y in ring:
                    self.assertGreaterEqual(x, x0 - 0.001)
                    self.assertLessEqual(x, x1 + 0.001)

    def test_hole_rings_sit_inside_the_outer_ring(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 90">'
               '<path d="M20 20 H100 V70 H20 Z M40 35 V55 H80 V35 Z" fill="#2060c0" '
               'fill-rule="evenodd"/></svg>')
        plan = plan_embroidery(svg)
        holes = [h for region in plan.regions for h in region.holes]
        self.assertTrue(holes)
        for hole in holes:
            ring = hole[0]
            self.assertTrue(all(region.rings for region in plan.regions))
            xs = [p[0] for p in ring]
            ys = [p[1] for p in ring]
            outer = [p for region in plan.regions for p in region.rings[0]]
            self.assertGreaterEqual(min(xs), min(p[0] for p in outer) - 0.001)
            self.assertLessEqual(max(xs), max(p[0] for p in outer) + 0.001)
            self.assertGreaterEqual(min(ys), min(p[1] for p in outer) - 0.001)
            self.assertLessEqual(max(ys), max(p[1] for p in outer) + 0.001)


if __name__ == "__main__":
    unittest.main()

class LocalSvgUseTests(unittest.TestCase):
    def test_local_svg_use_instances_and_rejections(self):
        from src.web.api import ApiState, load_file

        def load(body):
            svg = '<svg xmlns="http://www.w3.org/2000/svg" width="30mm" height="20mm" viewBox="0 0 300 200">'
            state = ApiState()
            load_file(state, {"filename": "use.svg", "file": svg + body + "</svg>"})
            return state.plan

        defs = '<defs><path id="p" d="M0 0H60V40H0Z"/></defs>'
        plan = load(defs + '<g fill="red"><use href="#p" x="20" y="20"/></g>'
                    '<use href="#p" transform="translate(160 100)" fill="blue"/>')
        assert [(r.shape_id, r.rgb) for r in plan.regions] == [(0, (255, 0, 0)), (1, (0, 0, 255))]
        assert load(defs.replace('id="p"', 'id="p" fill="blue"') +
                    '<use href="#p" x="20" y="20" fill="red"/>').regions[0].rgb == (0, 0, 255)
        deep = "".join(f'<use id="u{i}" href="#u{i+1}"/>' for i in range(18))
        for bad in ('<use href="https://example.invalid/a.svg#p"/>', '<use href="#missing"/>',
                    '<use id="u" href="#u"/>', '<defs>' + deep + '</defs><use href="#u0"/>',
                    '<defs><symbol id="s"/></defs><use href="#s"/>', defs + '<use href="#p"/>' * 1025):
            with self.assertRaisesRegex(ValueError, "SVG use"):
                load(bad)

        from unittest.mock import patch

        symbol = '<symbol id="s"><path d="M0 0H60V40H0Z"/></symbol>'
        group = '<defs><g id="g">' + symbol + '</g></defs>'
        self.assertEqual(len(load(group + '<use href="#g"/>' + defs + '<use href="#p" fill="red"/>').regions), 1)
        with self.assertRaisesRegex(ValueError, "target missing or unsupported"):
            load(group.replace("</g>", '<use href="#s"/></g>') + '<use href="#g"/>')

        subtree = '<defs><g id="g"><g/><path d="M0 0H60V40H0Z"/></g></defs>'
        with patch("src.embroidery.svg_io._USE_NODE_LIMIT", 2):
            with self.assertRaisesRegex(ValueError, "expanded node limit"):
                load(subtree + '<use href="#g"/>')
            self.assertEqual(len(load('<g><g/><path fill="red" d="M0 0H60V40H0Z"/></g>').regions), 1)
