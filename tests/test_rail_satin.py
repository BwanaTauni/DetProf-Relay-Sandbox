"""Grid satin and opt-in machine integration."""
import io
import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pyembroidery as ref
from shapely.geometry import LineString, Polygon

from src.embroidery.dst_io import serialize_exp_machine_plan
from src.embroidery.dst_routes import split_dst_delta
from src.embroidery.machine_plan import Jump, Penetration
from src.embroidery.rail_satin import UnsupportedRail, generate_rail_satin

from array import array
from dataclasses import replace
from src.embroidery.machine_plan import build_machine_plan, build_rail_plan
from src.embroidery.planner import StitchPlan
from src.embroidery.regions import Region
from src.embroidery.satin import KIND_SATIN, KIND_TATAMI, Stitch


FRAME = (((26.27308, 4.57885), (26.27308, 11.92115), (33.43846, 11.92115)),
         ((23.44231, 4.57885), (23.44231, 14.75192), (33.43846, 14.75192)))
WEDGE = (((31.22692, 23.86346), (34.76538, 19.175), (38.21538, 23.86346)),
         ((29.19231, 22.27115), (34.76538, 15.45962), (40.25, 22.27115)))


def bend(angle, width=2.6):
    a = math.radians(angle)
    def side(h):
        return ((-8, h), (-h*math.tan(a/2), h),
                (6*math.cos(a)-h*math.sin(a), 6*math.sin(a)+h*math.cos(a)))
    return side(width/2), side(-width/2)


def generate(rails, limit=5, **kwargs):
    return generate_rail_satin(*rails, pitch_mm=.1218, compensation_mm=.35, max_stitch_mm=limit, **kwargs)


def read_exp(stroke):
    x = y = 0
    events = []
    for dx, dy in split_dst_delta(*stroke.points[0]):
        x += dx
        y += dy
        events.append(Jump(x, y, 0, 1))
    events.extend(Penetration(x, y, 0, 1, 1, "stitch") for x, y in stroke.points[1:])
    payload = serialize_exp_machine_plan(SimpleNamespace(events=events))
    return ref.read_exp(io.BytesIO(payload)).stitches


class TestRailSatin(unittest.TestCase):
    def check_stroke(self, stroke):
        pts = stroke.points
        self.assertTrue(stroke.corner_processed)
        self.assertTrue(LineString(pts).is_simple)
        self.assertEqual(len(set(pts)), len(pts))
        self.assertEqual(stroke.bar_ends[-1], len(pts)-1)
        lengths = [math.dist(a, b)/10 for a, b in zip(pts, pts[1:])]
        self.assertAlmostEqual(stroke.longest_mm, max(lengths))
        self.assertGreaterEqual(min(lengths), .4)
        self.assertLessEqual(max(lengths), 5)
        raw = read_exp(stroke)
        self.assertEqual([(x, -y) for x, y, cmd in raw if cmd == ref.STITCH], list(pts[1:]))
        self.assertFalse(any(cmd in (ref.TRIM, ref.COLOR_CHANGE) for _, _, cmd in raw))
        self.assertEqual(raw[-1][2], ref.END)

    def test_frame(self):
        with patch('src.embroidery.planner.smart_corner_fan', side_effect=AssertionError):
            stroke = generate(FRAME)
        self.assertEqual(len(stroke.bar_ends), 144)
        self.assertAlmostEqual(stroke.longest_mm, math.sqrt(2312)/10)
        self.assertEqual(stroke, generate(FRAME))
        self.check_stroke(stroke)
        with self.assertRaisesRegex(UnsupportedRail, "length"):
            generate(FRAME, limit=4.8)

    def test_wedge_repeated_midpoint(self):
        with self.assertRaisesRegex(UnsupportedRail, "repeated split"):
            generate(WEDGE)

    def test_turns_and_reflections(self):
        for angle in (45, 60, 75, 110):
            for rotation, mirror in ((0, 1), (90, -1), (27, 1), (180, -1)):
                with self.subTest(angle=angle, rotation=rotation, mirror=mirror):
                    a = math.radians(rotation)
                    def transform(x, y):
                        return (mirror*(x*math.cos(a)-y*math.sin(a))+.03, x*math.sin(a)+y*math.cos(a)-.02)
                    rails = tuple(tuple(transform(*p) for p in r) for r in bend(angle, 2.2))
                    # This rotation is simple before machine splitting. Integer
                    # midpoints would create a crossing, so reject the entire strip.
                    if angle == 110 and rotation == 27:
                        with self.assertRaisesRegex(UnsupportedRail, "crossing"):
                            generate(rails)
                    else:
                        self.check_stroke(generate(rails))

    def test_reject_incompatible(self):
        i, o = bend(75)
        for rails in ((i, o[::-1]), (o, i), (i[:2], o), (i+i[:1], o), (i, i),
                      (i, (o[0], o[0], o[2])), (i, ((math.nan, 3), o[1], o[2]))):
            with self.assertRaises(UnsupportedRail):
                generate(rails)
        with self.assertRaisesRegex(UnsupportedRail, "holes"):
            generate((i, o), holes=(((0, 0), (1, 0), (0, 1)),))


def fixture(rails):
    ring = tuple((500+10*x, 500-10*y) for x, y in rails[0]+rails[1][::-1])
    r = Region(1, 1, 0, (0, 0, 0), (0, 0, 1000, 1000), 1000000, bytearray([1])*1000000,
               1, 0, 0, "satin_curved", 0, outline=(ring,))
    st = Stitch(*ring[0], *ring[-1], 0, KIND_SATIN, 1, 1)
    return StitchPlan(1000, 1000, (r.rgb,), array("b", bytes(1000000)), (r,), (st,), {})


def opt_in(p, selection=(1, 1)):
    return build_rail_plan(p, {1: selection}, mm_per_px=.1, pitch_mm=.1218, compensation_mm=.35, max_stitch_mm=5)


class TestRailMachine(unittest.TestCase):
    def fallback(self, p, reason, selection=(1, 1)):
        expected = build_machine_plan(p, .1)
        result, decisions = opt_in(p, selection)
        self.assertEqual(decisions, {1: "fallback: "+reason})
        self.assertEqual(result, expected)

    def accepted(self, rails):
        b, decisions = opt_in(fixture(rails))
        self.assertEqual(decisions, {1: "applied"})
        points = generate(rails).points
        needles = [e for e in b.events if isinstance(e, Penetration)]
        self.assertEqual(sum(e.tie for e in needles), 6)
        # Only entry and exit may move to seat the locks in the original strip.
        body = [(e.x, e.y) for e in needles if not e.tie]
        self.assertEqual(body[:-1], list(points[1:-1]))
        entry = (needles[2].x, needles[2].y)
        self.assertTrue(LineString([entry]+body).is_simple)
        self.assertLessEqual(math.dist(entry, points[0]), 8)
        self.assertLessEqual(math.dist(body[-1], points[-1]), 8)
        poly = Polygon([(10*x, 10*y) for x, y in rails[0]+rails[1][::-1]])
        for anchor, group in ((entry, needles[:3]), (body[-1], needles[-3:])):
            loop = [anchor]+[(e.x, e.y) for e in group]
            self.assertEqual(loop[-1], anchor)
            self.assertTrue(poly.contains_properly(LineString(loop)))
            self.assertTrue(all(e.tie for e in group))
        path = [entry]+[(e.x, e.y) for e in needles]
        lengths = [math.dist(a, b) for a, b in zip(path, path[1:])]
        self.assertTrue(all(4 <= length <= 50 for length in lengths))
        self.assertAlmostEqual(b.thread_units, sum(lengths))
        self.assertFalse(any(e.via == "connect" for e in needles))
        raw = ref.read_exp(io.BytesIO(serialize_exp_machine_plan(b))).stitches
        self.assertEqual([(x, -y) for x, y, cmd in raw if cmd == ref.STITCH], [(e.x, e.y) for e in needles])

    def test_frame_and_atomic_rejection(self):
        self.accepted(FRAME)
        with patch("src.embroidery.machine_plan._anchor_candidates", return_value=iter(())):
            self.fallback(fixture(FRAME), "no interior lock on grid")
        self.fallback(fixture(WEDGE), "repeated split penetration")
        p = fixture(FRAME)
        self.fallback(p, "invalid vertex or direction", (1, 0))
        hole = replace(p.regions[0], hole_outlines=(((270, 450), (272, 450), (271, 452)),))
        self.fallback(replace(p, regions=(hole,)), "holes")
        mixed = (p.stitches[0]._replace(kind=KIND_TATAMI),)+p.stitches
        self.fallback(replace(p, stitches=mixed), "underlay or mixed block")

    def test_transform_machine_grid(self):
        for angle in (45, 60, 75, 110):
            for rotation, mirror in ((0, 1), (90, -1), (27, 1), (180, -1)):
                with self.subTest(angle=angle, rotation=rotation):
                    a = math.radians(rotation)
                    def transform(x, y):
                        return (mirror*(x*math.cos(a)-y*math.sin(a))+.03, x*math.sin(a)+y*math.cos(a)-.02)
                    rails = tuple(tuple(transform(*p) for p in r) for r in bend(angle, 2.2))
                    if angle == 110 and rotation == 27:
                        self.fallback(fixture(rails), "crossing after rounding")
                    else:
                        self.accepted(rails)


class TestVimEntry(unittest.TestCase):
    def test_explicit_direction(self):
        from pathlib import Path
        from src.web import api
        from src.embroidery.machine_plan import ColorChange, Trim

        state = api.ApiState()
        source = Path(__file__).resolve().parents[1]/"fixtures/showcase_batch/vim.svg"
        data = api.load_file(state, dict(filename=source.name, file=source.read_bytes()))
        payload = dict(width_mm=60, height_mm=60*257/256, quality="high", final_quality=True,
                       regions={str(r["id"]): dict(r) for r in data["regions"]}, thread_width_mm=.35,
                       thumbnail_frame=dict(width=data["width"], height=data["height"]))
        plan = api._edited_plan_for_quality(state, payload, "high")[0]
        opts = dict(pitch_mm=.1218, compensation_mm=.35, max_stitch_mm=5)
        original = build_machine_plan(plan)
        rejected, status = build_rail_plan(plan, {27: (3, 1)}, **opts)
        self.assertEqual(status[27], "fallback: no interior lock on grid")
        self.assertEqual(rejected, original)
        result, status = build_rail_plan(plan, {26: (3, 1), 27: (3, -1), 31: (3, 1)}, **opts)
        self.assertEqual(status, dict.fromkeys((26, 27, 31), "applied"))
        self.assertEqual(result.end_xy, original.end_xy)
        self.assertEqual([e for e in original.events if isinstance(e, ColorChange)],
                         [e for e in result.events if isinstance(e, ColorChange)])
        self.assertLessEqual(sum(isinstance(e, Trim) for e in result.events), 130)
        region = next(r for r in plan.regions if r.rid == 27)
        strip = Polygon([(x-plan.width/2, plan.height/2-y) for x, y in region.outline[0]])
        self.check_turn(result, strip)
        self.check_reversed_nodes(plan, opts, result, strip)
        raw = ref.read_exp(io.BytesIO(serialize_exp_machine_plan(result))).stitches
        self.assertEqual([(x, -y) for x, y, cmd in raw if cmd == ref.STITCH],
                         [(e.x, e.y) for e in result.events if isinstance(e, Penetration)])

    def check_turn(self, result, strip):
        from shapely.geometry import Point
        from shapely.ops import unary_union

        needles = [e for e in result.events if isinstance(e, Penetration) and e.region_id == 27]
        self.assertEqual([e.via for e in needles], ["tie"]*3+["stitch"]*102+["tie"]*3)
        pts = [(e.x, e.y) for e in needles]
        self.assertTrue(strip.contains_properly(LineString([pts[2]]+pts[:3])))
        self.assertTrue(strip.contains_properly(LineString(pts[-4:])))
        self.assertEqual(pts[-4], pts[-1])
        self.assertLessEqual(max(sum(math.dist(p, q) <= 5 for q in pts) for p in pts), 8)
        body = pts[2:-3]
        self.assertTrue(LineString(body).is_simple)
        self.assertEqual(len(set(body)), len(body))
        self.assertTrue(all(4 <= math.dist(a, b) <= 50 for a, b in zip(body, body[1:])))
        mask = unary_union([LineString([a, b]).buffer(1) for a, b in zip(body, body[1:])])
        corner = strip.intersection(Point(strip.exterior.coords[0]).buffer(10))
        for area in (strip, corner):
            self.assertGreaterEqual(mask.intersection(area).area/area.area, .9999)

    def check_reversed_nodes(self, plan, opts, base, strip):
        selections = {26: (3, 1), 27: (3, -1), 31: (3, 1)}
        rev, status = build_rail_plan(plan, selections, reverse_regions={27}, **opts)
        self.assertEqual(status, {26: "applied", 27: "applied reversed", 31: "applied"})
        self.check_turn(rev, strip)
        self.assertEqual(rev.end_xy, base.end_xy)
        self.assertEqual(rev.counts(), base.counts())
        self.assertAlmostEqual(rev.thread_units, base.thread_units)
        indices = [i for i, e in enumerate(base.events) if getattr(e, "region_id", None) == 27]
        start, stop = indices[0], indices[-1]+1
        self.assertEqual(base.events[:start], rev.events[:start])
        self.assertEqual(base.events[stop:], rev.events[stop:])
        a, b = [m.events[start:stop] for m in (base, rev)]
        for block in (a, b):
            self.assertIsInstance(block[0], Jump)
            self.assertEqual((block[0].x, block[0].y), (block[3].x, block[3].y))
        self.assertEqual(a[1:4], b[-3:])
        self.assertEqual(a[-3:], b[1:4])
        self.assertEqual([(e.x, e.y) for e in a[3:-3]], [(e.x, e.y) for e in b[3:-3]][::-1])
        self.assertLess(self.jump_distance(rev), self.jump_distance(base)-17)
        rejected, status = build_rail_plan(plan, {27: (3, 1)}, reverse_regions={27}, **opts)
        self.assertEqual(status[27], "fallback: no interior lock on grid")
        self.assertEqual(rejected, build_machine_plan(plan))

    def jump_distance(self, result):
        position = (0, 0)
        total = 0.
        for e in result.events:
            if isinstance(e, Jump):
                total += math.dist(position, (e.x, e.y))/10
            if isinstance(e, (Jump, Penetration)):
                position = e.x, e.y
        return total
