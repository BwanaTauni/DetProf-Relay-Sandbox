"""Wave 1: MachineExecutionPlan (B) materialization and legacy equivalence."""
import hashlib
import tempfile
import unittest
from array import array
from pathlib import Path

from src.embroidery.dst_io import decode_record, export_dst, serialize_machine_plan
from src.embroidery.machine_plan import (
    ColorChange, Jump, Penetration, Trim, build_machine_plan)
from src.embroidery.planner import StitchPlan, plan_embroidery
from src.embroidery.regions import Region
from src.embroidery.satin import KIND_SATIN, KIND_TATAMI, Stitch

MM = 0.145
SCALE = MM * 10.0


def _region(rid, color_id, bbox, mode="tatami"):
    bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    return Region(rid, rid, color_id, (0, 0, 0), bbox, bw * bh,
                  bytearray(b"\x01" * (bw * bh)), 1, 0, 0, mode, 0)


def _plan(stitches, regions, width=100, height=100, n_colors=2):
    palette = tuple((10 * i + 1, 0, 0) for i in range(n_colors))
    return StitchPlan(width, height, palette, array("b", bytes([0]) * (width * height)),
                      tuple(regions), tuple(stitches), {})


def _pens(plan_b):
    return [e for e in plan_b.events if isinstance(e, Penetration)]


class MachinePlanTests(unittest.TestCase):
    """Focused B-materialization cases mirroring the legacy DST path."""

    def test_tatami_hole_lock_rotation_preserves_route_and_length(self):
        from dataclasses import replace
        from unittest.mock import patch
        from src.embroidery.machine_plan import _orient_hole_locks
        from shapely.geometry import Polygon, LineString
        import math

        shell = ((0,0), (100,0), (100,100), (0,100))
        hole = ((50,30), (75,30), (75,70), (50,70))
        r = replace(_region(1, 0, (0,0,100,100)), outline=(shell,), hole_outlines=(hole,))
        plan = _plan([Stitch(49,50,20,50,0,KIND_TATAMI,1,1)], [r])
        with patch("src.embroidery.machine_plan._orient_hole_locks"):
            original = build_machine_plan(plan, MM)
        actual = build_machine_plan(plan, MM)
        self.assertEqual(original.counts(), actual.counts())
        self.assertEqual(original.thread_units, actual.thread_units)
        self.assertEqual(original.end_xy, actual.end_xy)
        self.assertEqual(original.events[3:], actual.events[3:])
        self.assertEqual(original.events[0], actual.events[0])
        void = Polygon([(0,-29),(36,-29),(36,29),(0,29)])
        def cycle(b):
            pts = [(v.x,v.y) for v in b.events[:4]]
            self.assertEqual(pts[0],pts[-1])
            self.assertEqual([math.dist(a,z) for a,z in zip(pts,pts[1:])], [5,5,math.sqrt(20)])
            return LineString(pts)
        self.assertTrue(cycle(original).intersects(void))
        self.assertFalse(cycle(actual).intersects(void))
        ev = [replace(e,region_id=-3) if isinstance(e,Penetration) else e for e in original.events]
        _orient_hole_locks(ev,plan,SCALE,{-3:1})
        self.assertEqual([(t.x,t.y) for t in ev[:4]],[(t.x,t.y) for t in actual.events[:4]])

    def test_ordinary_stitch_movement_and_coordinates(self):
        plan = _plan([Stitch(50, 50, 60, 50, 0, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (40, 40, 70, 60))])
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        body = [p for p in _pens(plan_b) if p.via == "stitch"]
        self.assertEqual(len(body), 1)
        self.assertEqual((body[0].x, body[0].y),
                         (round((60 - 50) * SCALE), -round((50 - 50) * SCALE)))
        self.assertEqual(plan_b.end_xy, (round(10 * SCALE), 0))
        self.assertEqual(plan_b.bounds, (0, round(10 * SCALE) + 5, 0, 4))
        self.assertEqual(plan_b.needle_bounds, plan_b.bounds)

    def test_hidden_travel_is_connect_without_trim(self):
        regions = [_region(1, 0, (40, 40, 60, 60)), _region(2, 0, (60, 40, 80, 60))]
        plan = _plan([Stitch(50, 50, 55, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(58, 50, 70, 50, 0, KIND_TATAMI, 1, 2)], regions)
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        hidden = [p for p in _pens(plan_b) if p.via == "connect" and p.hidden]
        self.assertTrue(hidden)
        self.assertFalse(any(isinstance(e, Trim) for e in plan_b.events))

    def test_hidden_boundary_must_not_sew_across_one_cell_gap(self):
        for gap in (0, 1):
            with self.subTest(gap=gap):
                regions = [_region(1, 0, (0, 0, 20, 3)),
                           _region(2, 0, (20 + gap, 0, 41, 3))]
                plan = _plan([Stitch(4.25, 1.5, 12.25, 1.5, 0, KIND_TATAMI, 1, 1),
                              Stitch(29.75, 1.5, 36.75, 1.5, 0, KIND_TATAMI, 1, 2)],
                             regions, width=41, height=3)
                for minimize in (False, True):
                    b = build_machine_plan(plan, MM, minimize_stops=minimize)
                    trims = sum(isinstance(e, Trim) for e in b.events)
                    links = [e for e in _pens(b) if e.via == "connect" and e.hidden]
                    self.assertEqual(trims, gap)
                    self.assertEqual(len(links), 1 - gap)
                    self.assertEqual(len([e for e in _pens(b) if e.via == "stitch"]), 2)

    def test_hidden_travel_must_not_sew_across_hole(self):
        region = _region(1, 0, (0, 0, 41, 3))
        region.mask[41 + 20] = 0
        plan = _plan([Stitch(4.25, 1.5, 12.25, 1.5, 0, KIND_TATAMI, 1, 1),
                      Stitch(29.75, 1.5, 36.75, 1.5, 0, KIND_TATAMI, 1, 1)],
                     [region], width=41, height=3)
        for minimize in (False, True):
            b = build_machine_plan(plan, MM, minimize_stops=minimize)
            self.assertFalse(any(e.via == "connect" and e.hidden for e in _pens(b)))
            self.assertTrue(any(isinstance(e, Jump) and e.x == 13 for e in b.events))
            self.assertEqual(len([e for e in _pens(b) if e.via == "stitch"]), 2)

    def test_hidden_travel_uses_quantized_destination_not_nominal_point(self):
        # On the 0.1 mm machine grid these endpoints round in opposite directions.
        for right, nominal, actual_x, trim in ((41, 40.9, 30, 1), (40, 40.1, 28, 0), (41, 39.8, 28, 0)):
            with self.subTest(right=right, nominal=nominal):
                regions = [_region(1, 0, (0, 0, 20, 3)), _region(2, 0, (20, 0, right, 3))]
                plan = _plan([Stitch(4.25, 1.5, 15.2, 1.5, 0, KIND_TATAMI, 1, 1),
                              Stitch(nominal, 1.5, 34, 1.5, 0, KIND_TATAMI, 1, 2)],
                             regions, width=41, height=3)
                self.assertEqual(round((nominal - 20.5) * SCALE), actual_x)
                b = build_machine_plan(plan, MM, minimize_stops=False)
                self.assertEqual(sum(isinstance(e, Trim) for e in b.events), trim)
                connects = [e for e in _pens(b) if e.via == "connect" and e.hidden]
                self.assertEqual(len(connects), 1 - trim)
                if trim:
                    self.assertTrue(any(isinstance(e, Jump) and e.x == actual_x for e in b.events))
                else:
                    self.assertEqual((connects[0].x, connects[0].y), (actual_x, 0))
                self.assertEqual(len([e for e in _pens(b) if e.via == "stitch"]), 2)

    def test_running_stitch_transition_same_region(self):
        plan = _plan([Stitch(50, 50, 55, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(57, 50, 62, 50, 0, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (40, 40, 70, 60))])
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        connects = [p for p in _pens(plan_b) if p.via == "connect"]
        self.assertTrue(connects)
        # тот же регион, короткий путь внутри маски: hidden=True (legacy)
        self.assertTrue(any(p.hidden for p in connects))
        self.assertFalse(any(isinstance(e, Trim) for e in plan_b.events))

    def test_jump_transition_at_start(self):
        plan = _plan([Stitch(80, 50, 85, 50, 0, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (70, 40, 95, 60))])
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        jumps = [e for e in plan_b.events if isinstance(e, Jump)]
        self.assertTrue(jumps)
        self.assertEqual((jumps[-1].x, jumps[-1].y),
                         (round(30 * SCALE), 0))
        # Wave 1.2: travel is never a Penetration
        self.assertFalse(any(p.via == "jump" for p in _pens(plan_b)))
        self.assertNotIn((round(30 * SCALE), 0),
                         [(p.x, p.y) for p in _pens(plan_b) if p.via == "stitch"][:1])

    def test_trim_and_tie_at_block_boundary(self):
        regions = [_region(8, 0, (50, 50, 70, 60)), _region(9, 0, (100, 50, 120, 60))]
        plan = _plan([Stitch(55, 55, 65, 55, 0, KIND_TATAMI, 1, 8),
                      Stitch(105, 55, 115, 55, 0, KIND_TATAMI, 1, 9)], regions,
                     width=120)
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        trim_at = next(i for i, e in enumerate(plan_b.events) if isinstance(e, Trim))
        self.assertTrue(all(isinstance(e, Penetration) and e.tie
                            for e in plan_b.events[trim_at - 3:trim_at]))
        after = plan_b.events[trim_at + 1]
        self.assertIsInstance(after, Jump)  # Wave 1.2: travel is a Jump, not a Penetration
        self.assertNotIsInstance(after, Penetration)

    def test_tie_off_at_final_endpoint(self):
        plan = _plan([Stitch(50, 50, 60, 50, 0, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (40, 40, 70, 60))])
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        last = _pens(plan_b)[-3:]
        self.assertTrue(all(p.via == "tie" and p.tie for p in last))

    def test_color_change(self):
        regions = [_region(1, 0, (40, 40, 60, 60)), _region(2, 0, (60, 40, 80, 60))]
        plan = _plan([Stitch(50, 50, 55, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(65, 50, 70, 50, 1, KIND_TATAMI, 1, 2)], regions)
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        changes = [e for e in plan_b.events if isinstance(e, ColorChange)]
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0].color_id, 1)

    def test_cut_has_one_tie_per_side_with_old_region_and_color(self):
        regions = [_region(1, 0, (20, 40, 40, 60)), _region(2, 1, (85, 40, 110, 60))]
        plan = _plan([Stitch(25, 50, 35, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(90, 50, 100, 50, 1, KIND_TATAMI, 1, 2)], regions,
                     width=120)
        b = build_machine_plan(plan, MM, minimize_stops=False)
        events = b.events
        cut = next(i for i, e in enumerate(events) if isinstance(e, Trim))
        self.assertIsInstance(events[cut + 1], ColorChange)
        self.assertEqual(events[cut + 1].color_id, 1)
        self.assertIsInstance(events[cut + 2], Jump)
        before = events[cut - 3:cut]
        self.assertEqual([(e.color_id, e.region_id) for e in before], [(0, 1)] * 3)
        self.assertTrue(all(isinstance(e, Penetration) and e.tie for e in before))
        self.assertEqual(events[cut - 4].via, "stitch")
        ties = [e for e in events if isinstance(e, Penetration) and e.tie]
        self.assertEqual(len(ties), 12)  # two independent thread runs, two locks each
        self.assertEqual([(e.color_id, e.region_id) for e in ties], [(0, 1)] * 6 + [(1, 2)] * 6)
        # Independent DST interpretation should see the trim before switching thread.
        from pyembroidery import read_dst, TRIM, COLOR_CHANGE
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "colors.dst"
            export_dst(plan, path, MM, minimize_stops=False)
            ops = [e[2] for e in read_dst(str(path)).stitches]
        self.assertEqual([x for x in ops if x in (TRIM, COLOR_CHANGE)], [TRIM, COLOR_CHANGE])

    def test_concealed_same_color_boundary_stays_one_thread_run(self):
        regions = [_region(1, 0, (40, 40, 60, 60)), _region(2, 0, (60, 40, 80, 60))]
        plan = _plan([Stitch(50, 50, 55, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(58, 50, 70, 50, 0, KIND_TATAMI, 1, 2)], regions)
        b = build_machine_plan(plan, MM, minimize_stops=False)
        self.assertFalse(any(isinstance(e, (Trim, ColorChange)) for e in b.events))
        ties = [e for e in _pens(b) if e.tie]
        self.assertEqual(len(ties), 6)  # beginning and end, not at a sewn connection
        self.assertEqual([e.region_id for e in ties], [1] * 3 + [2] * 3)
        self.assertTrue(any(e.hidden and e.via == "connect" for e in _pens(b)))

    def test_same_region_color_change_is_not_silently_skipped(self):
        plan = _plan([Stitch(50, 50, 55, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(55, 50, 60, 50, 1, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (40, 40, 80, 60))])
        b = build_machine_plan(plan, MM, minimize_stops=False)
        ops = [type(e) for e in b.events if isinstance(e, (Trim, ColorChange))]
        self.assertEqual(ops, [Trim, ColorChange])
        active = 0
        for e in b.events:
            if isinstance(e, ColorChange):
                active = e.color_id
            elif isinstance(e, Penetration):
                self.assertEqual(e.color_id, active)

    def test_same_color_cut_and_short_jump_preserve_distinct_lifecycles(self):
        a = _region(1, 0, (20, 40, 110, 60))
        # Same-region 3 mm exposed jump is not by itself a cut in legacy routing.
        plan = _plan([Stitch(25, 50, 30, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(52, 50, 57, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(105, 50, 110, 50, 0, KIND_TATAMI, 1, 1)], [a], width=120)
        # Force exposed travel using separate mask cells; the long transition trims regardless.
        a.mask[:] = bytes(len(a.mask))
        b = build_machine_plan(plan, MM, minimize_stops=False)
        self.assertEqual(sum(isinstance(e, Trim) for e in b.events), 1)
        self.assertGreaterEqual(sum(isinstance(e, Jump) for e in b.events), 3)
        self.assertEqual(len([e for e in _pens(b) if e.tie]), 12)
        self.assertFalse(any(isinstance(e, ColorChange) for e in b.events))

    def test_representable_short_segment_is_not_lost_to_start_snap(self):
        plan = _plan([Stitch(50, 50, 51, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(50, 50, 51, 50, 0, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (40, 40, 70, 60))])
        b = build_machine_plan(plan, 0.1, minimize_stops=False)
        fabric = [(e.via, e.x, e.y) for e in _pens(b) if not e.tie]
        self.assertEqual(fabric, [("stitch", 1, 0), ("connect", 0, 0), ("stitch", 1, 0)])
        self.assertEqual(b.rescued_short_stitch_count, 1)
        self.assertEqual(b.quantized_zero_count, 0)
        self.assertEqual(sum(e.tie for e in _pens(b)), 6)

    def test_quantized_zero_does_not_generate_phantom_locks(self):
        plan = _plan([Stitch(50.05, 50, 50.15, 50, 0, KIND_SATIN, 1, 1)],
                     [_region(1, 0, (40, 40, 70, 60))])
        from src.embroidery.planner import machine_stitches
        self.assertEqual(len(machine_stitches(plan, 0.1)), 1)  # nonzero before grid rounding
        b = build_machine_plan(plan, 0.1, minimize_stops=False)
        self.assertEqual(b.quantized_zero_count, 1)
        self.assertEqual(b.events, ())
        self.assertEqual(b.counts(), (0, 0, 0, 0))
        self.assertEqual(b.bounds, (0, 0, 0, 0))
        self.assertEqual(b.needle_bounds, (0, 0, 0, 0))
        self.assertEqual(b.thread_units, 0.0)

    def test_collapsed_color_is_not_a_phantom_thread_run(self):
        plan = _plan([Stitch(50, 50, 51, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(51.01, 50, 51.05, 50, 1, KIND_SATIN, 1, 2),
                      Stitch(51, 50, 53, 50, 0, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (40, 40, 70, 60)), _region(2, 1, (40, 40, 70, 60))])
        b = build_machine_plan(plan, 0.1, minimize_stops=False)
        self.assertEqual(b.quantized_zero_count, 1)
        self.assertFalse(any(isinstance(e, (Trim, ColorChange)) for e in b.events))
        self.assertEqual(sum(e.tie for e in _pens(b)), 6)
        self.assertEqual([e.x for e in _pens(b) if e.via == "stitch"], [1, 3])

    def test_small_non_destructive_start_snap_is_reported(self):
        plan = _plan([Stitch(50, 50, 51, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(52, 50, 54, 50, 0, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (40, 40, 70, 60))])
        b = build_machine_plan(plan, 0.1, minimize_stops=False)
        self.assertEqual(b.start_snap_count, 1)
        self.assertEqual(b.rescued_short_stitch_count, 0)
        self.assertEqual([e.x for e in _pens(b) if e.via == "stitch"], [1, 4])
        self.assertFalse(any(e.via == "connect" for e in _pens(b)))

    def test_header_bounds_cover_jumps_and_actual_needle_bounds_separately(self):
        r = _region(1, 0, (40, 40, 95, 60))
        r.mask[:] = bytes(len(r.mask))  # exposed same-region jump, below trim threshold
        plan = _plan([Stitch(50, 50, 55, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(85, 50, 75, 50, 0, KIND_TATAMI, 1, 1)], [r])
        b = build_machine_plan(plan, 0.1, minimize_stops=False)
        self.assertEqual(b.bounds, (0, 35, 0, 4))
        self.assertEqual(b.needle_bounds, (0, 30, 0, 4))
        self.assertEqual(b.end_xy, (25, 0))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "envelope.dst"
            export_dst(plan, path, 0.1, minimize_stops=False)
            from src.embroidery.dst_io import inspect_dst
            info = inspect_dst(path, True)
        h = info["header"]
        self.assertEqual((-int(h["-X"]), int(h["+X"]), -int(h["-Y"]), int(h["+Y"])), b.bounds)
        self.assertEqual(info["bounds_01mm"], b.needle_bounds)

    def test_satin_splitting(self):
        plan = _plan([Stitch(10, 50, 90, 50, 0, KIND_SATIN, 1, 1)],
                     [_region(1, 0, (5, 40, 95, 60), mode="satin_straight")])
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        body = [p for p in _pens(plan_b) if p.via == "stitch"]
        self.assertGreaterEqual(len(body), 2)  # 11.6 мм > лимита 7.5 мм

    def test_dst_delta_splitting(self):
        plan = _plan([Stitch(0, 50, 90, 50, 0, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (0, 40, 95, 60))])
        plan_b = build_machine_plan(plan, MM, minimize_stops=False)
        body = [p for p in _pens(plan_b) if p.via == "stitch"]
        self.assertGreater(len(body), 1)
        prev = None
        for pen in _pens(plan_b):
            if pen.via == "stitch" and prev is not None:
                self.assertLessEqual(max(abs(pen.x - prev[0]), abs(pen.y - prev[1])), 40)
            if pen.via == "stitch":
                prev = (pen.x, pen.y)

    def test_background_jump_splitting(self):
        regions = [_region(1, 0, (0, 0, 20, 20))]
        plan = _plan([Stitch(5, 10, 15, 10, 0, KIND_TATAMI, 1, 1),
                      Stitch(80, 10, 90, 10, 0, KIND_TATAMI, 1, 1)], regions)
        plan_b = build_machine_plan(plan, MM, minimize_stops=True)
        self.assertTrue(any(p.region_id < 0 for p in _pens(plan_b)))
        self.assertTrue(any(isinstance(e, Trim) for e in plan_b.events))

    def test_non_mutation_and_determinism(self):
        plan = _plan([Stitch(50, 50, 60, 50, 0, KIND_TATAMI, 1, 1),
                      Stitch(65, 50, 70, 50, 1, KIND_TATAMI, 1, 1)],
                     [_region(1, 0, (40, 40, 80, 60))])
        stitches_before = plan.stitches
        regions_before = plan.regions
        first = build_machine_plan(plan, MM, minimize_stops=False)
        second = build_machine_plan(plan, MM, minimize_stops=False)
        self.assertEqual(first.events, second.events)
        self.assertIs(plan.stitches, stitches_before)
        self.assertIs(plan.regions, regions_before)

    def test_no_penetration_represents_jump(self):
        """Wave 1.2 invariant: isinstance(Penetration) == physical penetrations only."""
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 60">'
               '<rect x="10" y="10" width="40" height="25" fill="#c03"/>'
               '<rect x="20" y="40" width="35" height="12" fill="#2060c0"/></svg>')
        plan_b = build_machine_plan(plan_embroidery(svg), MM, minimize_stops=True)
        pens = _pens(plan_b)
        jumps = [e for e in plan_b.events if isinstance(e, Jump)]
        self.assertEqual(len(pens), plan_b.counts()[0])  # все Penetration — физические
        self.assertTrue(all(p.via in ("stitch", "connect", "tie") for p in pens))
        self.assertEqual(plan_b.counts()[1], len(jumps) + 3 * plan_b.counts()[3])
        ties = [p for p in pens if p.tie]
        self.assertTrue(ties)
        self.assertTrue(all(p.via == "tie" for p in ties))  # tie остаются проколами

    def test_combined_movement_sequence_matches_serialized_records(self):
        """B (penetrations+jumps in order) must decode back from DST body records."""
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 60">'
               '<rect x="10" y="10" width="40" height="25" fill="#c03"/>'
               '<rect x="20" y="40" width="35" height="12" fill="#2060c0"/></svg>')
        plan_b = build_machine_plan(plan_embroidery(svg), MM, minimize_stops=True)
        expected, x, y = [], 0, 0
        for event in plan_b.events:
            if isinstance(event, Penetration):
                expected.append(("stitch", event.x, event.y)); x, y = event.x, event.y
            elif isinstance(event, Jump):
                expected.append(("jump", event.x, event.y)); x, y = event.x, event.y
            elif isinstance(event, Trim):
                expected.extend([("jump", x, y)] * 3)
            elif isinstance(event, ColorChange):
                expected.append(("color", x, y))
        body = serialize_machine_plan(plan_b)
        decoded, x, y = [], 0, 0
        for off in range(0, len(body), 3):
            dx, dy, kind = decode_record(body[off:off + 3])
            x, y = x + dx, y + dy
            decoded.append((kind, x, y))
        self.assertEqual(decoded, expected)

    def test_w3b_rectangles_fixture(self):
        """W3A removed duplicate locks; W3B changes only the bounds header.

        Pre-W3A reference: (385, 9, 1, 2), 359.55262794696375 mm thread,
        SHA256 6eee2273265a86833ae82dfeb45e467c887baf6bf6a3fcd7d5602669818f52dc.
        Two redundant 3-penetration locks = 6 penetrations and 3 mm thread.
        W3A SHA256 c86a5a48af34215c9952efc70e5c072de95997b636c3ff94edfe035058b7b20d.
        W3B keeps the DST body byte-identical while reporting the full envelope.
        """
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 60">'
               '<rect x="10" y="10" width="40" height="25" fill="#c03"/>'
               '<rect x="20" y="40" width="35" height="12" fill="#2060c0"/></svg>')
        plan = plan_embroidery(svg)
        plan_b = build_machine_plan(plan, MM, minimize_stops=True)
        self.assertEqual(plan_b.counts(), (379, 9, 1, 2))
        self.assertEqual(plan_b.bounds, (-37, 39, -31, 40))
        self.assertEqual(plan_b.needle_bounds, plan_b.bounds)
        self.assertEqual(plan_b.end_xy, (-18, -31))
        self.assertAlmostEqual(plan_b.thread_units * 0.1, 356.55262794696375)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rects.dst"
            export_dst(plan, path)
            blob = path.read_bytes()
            digest = hashlib.sha256(blob).hexdigest()
            self.assertEqual(hashlib.sha256(blob[512:]).hexdigest(),
                             "f713809fb902e1f1f7a3ee3bb6436967610aa7e05ad5e8283c12f00b79df1304")
        self.assertEqual(
            digest,
            "84c8dcb9a7097bd4a0fc6c94167d1c6835250a8ce75101e28bff84545ee7dd7a")


if __name__ == "__main__":
    unittest.main()
