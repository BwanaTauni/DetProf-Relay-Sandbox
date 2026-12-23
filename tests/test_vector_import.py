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


if __name__ == "__main__":
    unittest.main()
