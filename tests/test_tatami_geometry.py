"""Q3.0: isolate a solid field from its outline, underlay and row changes."""
from array import array
import math
import unittest
from unittest.mock import patch

from src.embroidery import tatami
from src.embroidery.machine_plan import Jump, Penetration, build_machine_plan
from src.embroidery.plan_helpers import _push_compensate
from src.embroidery.planner import StitchConfig, StitchPlan
from src.embroidery.regions import PhysicalScale, Region


def field(deg, push, jitter):
    side = 140
    scale = PhysicalScale(.1, "caller")
    cfg = StitchConfig(mm_per_px=.1)
    angle = math.radians(deg)
    region = Region(1, 1, 0, (0, 0, 0), (0, 0, side, side), side**2,
                    bytearray([1])*side**2, 70, 0, 0, "tatami", angle,
                    outline=(((0, 0), (side, 0), (side, side), (0, side)),))
    phase = tatami._row_jitter if jitter else lambda *_: 0.
    with patch.object(tatami, "_bean", return_value=[]), patch.object(tatami, "_row_jitter", phase):
        raw = tatami.generate_tatami(region, cfg.tatami_pitch*10, cfg.tatami_len*10,
                                    cfg.tatami_stagger, 4.5, cfg.tatami_width*10, scale=scale)
    stitches = _push_compensate(raw, push, scale)
    plan = StitchPlan(side, side, (region.rgb,), array("b", bytes(side**2)), (region,),
                      tuple(stitches), {}, scale=scale)
    return plan, raw


class TestTatamiGeometry(unittest.TestCase):
    def test_axis_preserved_before_rounding(self):
        for deg in (0, 17, 45, 73, 90):
            a = math.radians(deg)
            for jitter in (False, True):
                plan, raw = field(deg, .1, jitter)
                for s, original in zip(plan.stitches, raw):
                    for x, y in (s[:2], s[2:4]):
                        error = (y-original.y0)*math.cos(a)-(x-original.x0)*math.sin(a)
                        self.assertLess(abs(error), 1e-8)

    def test_interior_grid_and_short_connections(self):
        for deg in (0, 17, 45, 73, 90):
            for push in (0., .1):
                with self.subTest(deg=deg, push=push):
                    self.check_interior(deg, push)

    def check_interior(self, deg, push):
        plan, _ = field(deg, push, True)
        a = math.radians(deg)
        prev = (0, 0)
        transverse = []
        joins = []
        for e in build_machine_plan(plan).events:
            if not isinstance(e, (Penetration, Jump)):
                continue
            point = (e.x, e.y)
            if isinstance(e, Penetration) and max(map(abs, (*point, *prev))) < 45:
                error = abs((e.x-prev[0])*math.sin(a)+(e.y-prev[1])*math.cos(a))
                if e.via == "stitch":
                    transverse.append(error)
                if e.via == "connect":
                    joins.append(error)
            prev = point
        self.assertGreater(len(transverse), 50)
        self.assertEqual(bool(joins), bool(push))
        if deg in (0, 90):
            self.assertLess(max(transverse+joins), 1e-8)
        elif deg in (17, 73):
            self.assertGreater(max(transverse), .1)
            if push:
                self.assertGreater(max(joins), .1)


class TestSpanCompensationStudy(unittest.TestCase):
    """Experimental cuts only. No selection in the production planner."""

    @staticmethod
    def splitter(push_cells):
        original = tatami._split_span

        def split(start, stop, length, phase, minimum):
            # Determine the phase lattice first. Keep the original 20% cap
            # of each terminal piece, then split only once at the saved knots.
            layout = original(start, stop, length, phase, minimum)
            left = start + min(push_cells, .2*(layout[0][1]-start))
            right = stop - min(push_cells, .2*(stop-layout[-1][0]))
            knots = [left]+[b for _, b in layout[:-1]]+[right]
            return list(zip(knots, knots[1:]))

        return split

    def test_separate_intervals_and_terminal_caps(self):
        for phase in (0., 3.335, 6.67, 10.005):
            previous = None
            for a, b in ((-4.5, 43.5), (55.5, 57.), (64., 117.)):
                args = (a, b, 13.34, phase, 13.34*.28)
                pieces = tatami._split_span(*args)
                trial = self.splitter(1.)(*args)
                self.assertEqual(len(trial), len(pieces))
                self.assertAlmostEqual(trial[0][0], a+min(1., .2*(pieces[0][1]-a)))
                self.assertAlmostEqual(trial[-1][1], b-min(1., .2*(b-pieces[-1][0])))
                self.assertEqual([x for x, _ in trial[1:]], [x for x, _ in pieces[1:]])
                self.assertTrue(all(x < y for x, y in trial))
                if previous is not None:
                    self.assertGreater(trial[0][0], previous)
                previous = trial[-1][1]

    def test_solid_field_retains_extremes_without_short_links(self):
        for deg in (0, 17, 45, 73, 90):
            legacy, raw = field(deg, .1, True)
            with patch.object(tatami, "_split_span", self.splitter(1.)):
                candidate, _ = field(deg, 0., True)
            self.assertEqual(len(legacy.stitches), len(candidate.stitches))
            for i, (old, new) in enumerate(zip(legacy.stitches, candidate.stitches)):
                if i == 0 or math.dist(raw[i-1][2:4], raw[i][:2]) > 1e-6:
                    self.assertLess(math.dist(old[:2], new[:2]), 1e-7)
                else:
                    self.assertLess(math.dist(candidate.stitches[i-1][2:4], new[:2]), 1e-7)
                if i == len(raw)-1 or math.dist(raw[i][2:4], raw[i+1][:2]) > 1e-6:
                    self.assertLess(math.dist(old[2:4], new[2:4]), 1e-7)
            events = build_machine_plan(candidate).events
            self.assertFalse(any(isinstance(e, Penetration) and e.via == "connect"
                                 and max(abs(e.x), abs(e.y)) < 45 for e in events))
            self.assertEqual(build_machine_plan(legacy), build_machine_plan(field(deg, .1, True)[0]))


class TestTatamiTopologyStudy(unittest.TestCase):
    """Identify disconnected source intervals independently of compensated coordinates."""

    def test_compensation_can_hide_a_hole(self):
        from shapely.geometry import LineString, box

        poly = box(0, 0, 100, 16).difference(box(40, 2, 49, 14))
        source = LineString([(0, 8), (100, 8)]).intersection(poly)
        spans = sorted((p.bounds[0], p.bounds[2]) for p in source.geoms)
        self.assertEqual(spans, [(0, 40), (49, 100)])
        splitter = TestSpanCompensationStudy.splitter(1.)
        for step in (1, -1):
            pieces = {}
            for index, (a, b) in enumerate(spans):
                intervals = splitter(a-4.5, b+4.5, 13.34, 3.335, 13.34*.28)
                pieces[0, index] = intervals if step == 1 else [(y, x) for x, y in reversed(intervals)]
            left, right = list(pieces)[::step]
            self.assertNotEqual(left, right)
            self.assertEqual(spans[0][1]+4.5, spans[1][0]-4.5)
            x, y = round(pieces[left][-1][1]), round(pieces[right][0][0])
            self.assertFalse(poly.covers(LineString([(x, 8), (y, 8)])))

    def test_equal_endpoints_do_not_ensure_equal_grid_paths(self):
        from shapely.geometry import LineString

        start, stop = (0., 0.), (20., 6.)
        old = [start, (9., 2.7), (11., 3.3), stop]
        trial = [start, (10., 3.), stop]
        self.assertLess(LineString(old).hausdorff_distance(LineString(trial)), 1e-9)
        rounded = [LineString([(round(x), round(y)) for x, y in path]) for path in (old, trial)]
        self.assertGreater(rounded[0].hausdorff_distance(rounded[1]), .25)
