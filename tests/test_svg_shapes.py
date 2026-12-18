"""Regression coverage for common SVG logo primitives and named fills."""
import unittest
from src.embroidery.svg_io import load_svg


class SvgShapeTests(unittest.TestCase):
    def test_polygon_polyline_circle_and_path_keep_shapes_and_colors(self):
        svg = '''<svg xmlns="http://www.w3.org/2000/svg" width="100" height="80">
        <polygon fill="orange" points="5,5 35,5 20,35"/>
        <polyline fill="none" stroke="navy" stroke-width="2"
                  points="40,5 55,30 70,5"/>
        <circle cx="55" cy="55" r="8" fill="black"/>
        <path fill="gold" d="M75 40 L95 40 L85 70 Z"/>
        </svg>'''
        doc = load_svg(svg)
        self.assertEqual(len(doc.shapes), 4)
        colors = {shape.rgb for shape in doc.shapes}
        self.assertIn((255, 165, 0), colors)
        self.assertIn((0, 0, 0), colors)
        self.assertIn((255, 215, 0), colors)
        self.assertTrue(all(shape.polygons for shape in doc.shapes))
        self.assertTrue(any(len(poly) == 4 for shape in doc.shapes
                            for poly in shape.polygons))
        curved = load_svg('<svg width="1000" height="800"><path fill="red" '
                          'd="M10 10 C10 400 500 400 500 10 Z"/></svg>')
        self.assertEqual(curved.width, 1000)
        self.assertGreater(len(curved.shapes[0].polygons[0]), 12)


if __name__ == '__main__':
    unittest.main()
