"""API drawing overlay is request-local even after export or failure."""
import base64
import io
import unittest
import pyembroidery as pe
from test_drawing import project
from src.web import api


class DrawingApi(unittest.TestCase):
    def setUp(self):
        self.s, self.q = project()
        self.assertNotIn("drawing_base_v1", api.plan_data(self.s))
        api.render(self.s, self.q)
        self.old = api.plan_data(self.s)
        # Recovery test setup (original assignment redacted in the command archive).
        self.assertIn("drawing_base_v1", self.old)
        token = self.old["drawing_base_v1"]
        self.d = dict(id="draw-1", snapshot=token["snapshot"], rgb=token["last_rgb"], rect=[.43,.39,.57,.61])
        self.req = dict(self.q, drawing_v1=self.d)

    def test_repeat_export(self):
        data = api.render(self.s, self.req)["drawing_result_v1"]["plan_data"]
        self.assertEqual(data, api.render(self.s, self.req)["drawing_result_v1"]["plan_data"])
        self.assertEqual(len(data["source"]), 3)
        self.assertEqual(data["regions"][:-1], self.old["regions"])
        self.assertEqual(data["machine_events"][:len(self.old["machine_events"])], self.old["machine_events"])
        coords = [(e[3], -e[4]) for e in data["machine_events"] if e[0] in ("stitch", "underlay")]
        self.assertEqual(len(api.dst_preview(self.s, self.req)["stitches"]), len(coords))
        for fmt in ("dst", "exp", "pes"):
            blob = api.export(self.s, dict(self.req, format=fmt))["data"]
            rows = getattr(pe, "read_"+fmt)(io.BytesIO(base64.b64decode(blob))).stitches
            self.assertEqual([(x,y) for x,y,c in rows if c == pe.STITCH], coords)
        self.assertEqual(api.plan_data(self.s), self.old)
        api.export(self.s, dict(self.q, format="DST"))
        self.assertEqual(api.plan_data(self.s)["machine_events"], self.old["machine_events"])

    def test_reject(self):
        for req in (dict(self.req, density=5), dict(self.req, drawing_v1=None),
                    dict(self.req, drawing_v1=dict(self.d, rect=[.14,.2,.3,.4]))):
            with self.assertRaises(ValueError):
                api.render(self.s, req)
        with self.assertRaises(api.RenderCancelled):
            api.render(self.s, self.req, lambda: True)
        self.assertEqual(api.plan_data(self.s), self.old)
        api.render(self.s, self.q)
        with self.assertRaisesRegex(ValueError, "drawing_stale"):
            api.export(self.s, dict(self.req, format="DST"))
