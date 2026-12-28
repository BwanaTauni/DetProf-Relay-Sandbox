"""One additional source, immutable original, exact machine prefix."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import pyembroidery as pe
from src.web import api
from src.web.drawing import add_rectangle, thread

SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" width="30mm" height="20mm" viewBox="0 0 150 100">'
       b'<rect x="30" y="20" width="25" height="60" fill="#bf2145"/>'
       b'<rect x="95" y="20" width="25" height="60" fill="#185597"/></svg>')


def project():
    s = api.ApiState()
    r = api.load_file(s, dict(filename="two.svg", file=SVG))
    q = dict(width_mm=30, height_mm=20, thumbnail_frame=dict(width=r["width"], height=r["height"]),
             regions={str(x["id"]): x for x in r["regions"]}, spool_order=[1, 0], quality="high")
    q["regions"]["0"]["angle"] = 17
    for pt in q["regions"]["0"]["thumbnail"][0]:
        pt[0] += 3
    return s, q


class Drawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s, cls.q = project()
        cls.p = api._edited_plan_for_quality(s, cls.q, "high")[0]
        cls.b = api.build_machine_plan(cls.p, 30/cls.p.width)
        cls.d = dict(id="draw-1", rgb="#bf2145", rect=[.43, .39, .57, .61])

    def test_append(self):
        cmap = self.p.color_map[:]
        p, b = add_rectangle(self.p, self.b, self.q, self.d)
        self.assertEqual(self.p.color_map, cmap)
        self.assertEqual(p.stitches[:len(self.p.stitches)], self.p.stitches)
        self.assertEqual(p.regions[:-1], self.p.regions)
        self.assertEqual(b.events[:len(self.b.events)], self.b.events)
        self.assertGreater(len(b.events), len(self.b.events))
        self.assertEqual((p.regions[-1].rid, p.regions[-1].shape_id, p.regions[-1].color_id), (2, 2, 1))
        self.assertEqual(p.sources[2][-1].rgb, p.palette[1])
        self.assertEqual(p.scale, self.p.scale)
        self.assertEqual(p.regions[-1].bbox, (129, 78, 171, 122))
        coords = [(e.x, -e.y) for e in b.events if isinstance(e, api.Penetration)]
        with tempfile.TemporaryDirectory() as tmp:
            for fmt in ("dst", "exp", "pes"):
                path = Path(tmp)/("test."+fmt)
                getattr(api, "export_"+fmt)(p, path, b.mm_per_px)
                actual = getattr(pe, "read_"+fmt)(str(path)).stitches
                self.assertEqual([(x,y) for x,y,c in actual if c == pe.STITCH], coords, fmt)

    def test_refuse(self):
        for rect in ([.2,.4,.3,.6], [0,0,.1,.2], [1,0,0,1], [0,0,True,1], [0,0,1,float("nan")], []):
            with self.assertRaises(ValueError):
                add_rectangle(self.p, self.b, self.q, dict(self.d, rect=rect))
        with self.assertRaises(ValueError):
            thread(replace(self.p, sources=()), self.b)
        with self.assertRaises(ValueError):
            add_rectangle(self.p, self.b, self.q, dict(self.d, rgb="#185597"))
        with self.assertRaisesRegex(ValueError, "route_changed"):
            add_rectangle(self.p, replace(self.b, events=self.b.events[1:]), self.q, self.d)
