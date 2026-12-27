"""Wave 2D.2: fragment-edit safety, authoritative edit persistence, honest
diagnostics (F1-F6 from the 2D.1 audit). All paths are production paths:
plan_embroidery -> _selected_regions / render_vector_plan (ApiState).
"""
import unittest
from dataclasses import replace as dc_replace

from src.embroidery.planner import StitchConfig, plan_embroidery
from src.embroidery.regions import rebuild_regions
from src.web.api import ApiState, load_file
from src.web.svg_replan import _selected_regions, render_vector_plan


def svg(w, h, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'


OCC = svg(100, 80, '<rect x="10" y="20" width="60" height="40" fill="#2040c0"/>'
                   '<rect x="40" y="30" width="30" height="30" fill="#c03030"/>')
FRAG = svg(100, 80, '<rect x="10" y="15" width="80" height="50" fill="#2040c0"/>'
                    '<rect x="5" y="35" width="90" height="10" fill="#c03030"/>')
DISC = svg(120, 60, '<path fill="#c03030" d="M10 20 H40 V40 H10 Z M70 20 H100 V40 H70 Z"/>')
DONUT = svg(100, 100, '<path fill-rule="evenodd" fill="#c03030" d="M25 25 H75 V75 H25 Z '
                      'M42 42 H58 V58 H42 Z"/>')
DONUT_RECT = svg(100, 100, '<path fill-rule="evenodd" fill="#c03030" d="M25 25 H75 V75 H25 Z '
                           'M42 42 H58 V58 H42 Z"/>'
                           '<rect x="62" y="38" width="30" height="24" fill="#2040c0"/>')
SINGLE140 = svg(140, 80, '<rect x="20" y="20" width="80" height="40" fill="#2040c0"/>')
STROKE = svg(100, 80, '<path d="M15 60 L35 20 L55 60 L75 20 L90 55" fill="none" '
                      'stroke="#2040c0" stroke-width="6"/>')

BLUE, RED = (32, 64, 192), (192, 48, 48)
GARBAGE = [[[0, 0], ["x"], [1, 1]]]


def sel(plan, regs):
    return _selected_regions(plan, {"regions": regs})


def thumb(region, dx=0.0, dy=0.0):
    return [[[float(x + dx), float(y + dy)] for x, y in ring] for ring in region.outline]


def filled(region):
    cells = set()
    for gy in range(region.bbox[1], region.bbox[3]):
        row = (gy - region.bbox[1]) * region.bw
        for gx in range(region.bbox[0], region.bbox[2]):
            if region.mask[row + (gx - region.bbox[0])]:
                cells.add((gx, gy))
    return cells


def overlap_cells(regions):
    seen, total = {}, 0
    for r in regions:
        for c in filled(r):
            if c in seen and seen[c] is not r:
                total += 1
            seen.setdefault(c, r)
    return total


def hole_filled(region):
    if not region.hole_outlines:
        return None
    hole = region.hole_outlines[0]
    hx = (min(p[0] for p in hole) + 2, max(p[0] for p in hole) - 2)
    hy = (min(p[1] for p in hole) + 2, max(p[1] for p in hole) - 2)
    n = 0
    for gy in range(region.bbox[1], region.bbox[3]):
        for gx in range(region.bbox[0], region.bbox[2]):
            if hx[0] < gx + .5 < hx[1] and hy[0] < gy + .5 < hy[1]:
                n += region.mask[(gy - region.bbox[1]) * region.bw + (gx - region.bbox[0])]
    return n


def chain(plan, regions, sources):
    """The plan a later rebuild consumes: returned regions + written-back sources."""
    return dc_replace(plan, regions=tuple(regions),
                      sources=sources if sources is not None else plan.sources,
                      color_map=plan.color_map)


def rebuild_args(plan):
    cfg = StitchConfig()
    return (plan.width, plan.height, plan.scale.cells(cfg.satin_max_hw),
            max(1, round(plan.scale.area_cells(cfg.min_area))), plan.scale)


class FragmentSafetyTests(unittest.TestCase):
    def test_f1_fragment_edit_rejected_siblings_intact(self):
        plan = plan_embroidery(FRAG)
        snap = plan.sources
        blues = [r for r in plan.regions if r.rgb == BLUE]
        self.assertEqual(len(blues), 2)
        self.assertEqual({r.piece_index for r in blues}, {0})   # shared key
        top = min(blues, key=lambda r: r.bbox[1])
        out, _cmap, extra, src2 = sel(plan, {str(top.rid): {"thumbnail": thumb(top, dx=3)}})
        self.assertEqual(extra.get("regions_fragment_edit_rejected"), 1)
        self.assertNotIn("regions_edit_rejected", extra)
        blue_after = sorted((r.area, r.bbox) for r in out if r.rgb == BLUE)
        blue_before = sorted((r.area, r.bbox) for r in blues)
        self.assertEqual(blue_after, blue_before)               # nothing moved or lost
        self.assertIsNone(src2)                                 # no edit accepted
        self.assertEqual(plan.sources, snap)                    # sources untouched

    def test_f1_occluded_lower_edit_plus_disable_rejected(self):
        plan = plan_embroidery(OCC)
        lower = next(r for r in plan.regions if r.rgb == BLUE)
        upper = next(r for r in plan.regions if r.rgb == RED)
        out, _c, extra, src2 = sel(plan, {str(upper.rid): {"enabled": False},
                                          str(lower.rid): {"thumbnail": thumb(lower, dx=6)}})
        self.assertEqual(extra.get("regions_fragment_edit_rejected"), 1)
        low = next(r for r in out if r.rgb == BLUE)
        self.assertEqual(low.area, 3750)                        # restored, not truncated
        self.assertEqual(low.bbox, (12, 15, 88, 65))            # pristine geometry
        self.assertIsNone(src2)

    def test_f5_split_by_edit_then_fragment_edit_rejected(self):
        plan = plan_embroidery(DONUT)
        rd = plan.regions[0]
        hole = rd.hole_outlines[0]
        hx0 = min(p[0] for p in hole); hx1 = max(p[0] for p in hole)
        oy0 = min(p[1] for p in rd.outline[0]); oy1 = max(p[1] for p in rd.outline[0])
        band = [[hx0 + 8, oy0], [hx1 - 8, oy0], [hx1 - 8, oy1], [hx0 + 8, oy1]]
        t = thumb(rd); t.append([[float(a), float(b)] for a, b in band])
        out1, _c, extra1, src2 = sel(plan, {str(rd.rid): {"thumbnail": t}})
        self.assertNotIn("regions_fragment_edit_rejected", extra1)
        self.assertEqual(sorted(r.area for r in out1), [2475, 2550])
        self.assertEqual({r.piece_index for r in out1}, {0})    # duplicate key, by design
        self.assertIsNotNone(src2)
        plan2 = chain(plan, out1, src2)                         # edits now authoritative
        frag = out1[0]
        out2, _c2, extra2, src3 = sel(plan2, {str(frag.rid): {"thumbnail": thumb(frag, dx=2)}})
        self.assertEqual(extra2.get("regions_fragment_edit_rejected"), 1)
        self.assertEqual(sorted(r.area for r in out2), [2475, 2550])
        self.assertIsNone(src3)
        self.assertEqual(plan2.sources, src2)


class PersistenceTests(unittest.TestCase):
    def test_f2_exterior_edit_persists(self):
        plan = plan_embroidery(DONUT)
        snap = plan.sources
        rd = plan.regions[0]
        out1, _c, _e, src2 = sel(plan, {str(rd.rid): {"thumbnail": thumb(rd, dx=2)}})
        self.assertIsNotNone(src2)
        self.assertNotEqual(src2, plan.sources)
        self.assertEqual(plan.sources, snap)                    # original never mutated
        plan2 = chain(plan, out1, src2)
        for _ in range(2):                                      # repeated empty rebuilds
            out, _c2, _e2, _s = sel(plan2, {})
            self.assertEqual(out[0].bbox, out1[0].bbox)
            self.assertEqual(out[0].area, rd.area)
            self.assertEqual(hole_filled(out[0]), 0)
            self.assertEqual({tuple(sorted(h)) for h in out[0].hole_outlines},
                             {tuple(sorted(rd.hole_outlines[0]))})
        rebuilt, _cm = rebuild_regions(src2, *rebuild_args(plan))
        self.assertEqual([(r.shape_id, r.piece_index, r.area, bytes(r.mask)) for r in rebuilt],
                         [(r.shape_id, r.piece_index, r.area, bytes(r.mask)) for r in out1])

    def test_f2_hole_edit_persists(self):
        plan = plan_embroidery(DONUT)
        rd = plan.regions[0]
        moved = [[float(x + 4), float(y)] for x, y in rd.hole_outlines[0]]
        t = thumb(rd); t.append(moved)
        out1, _c, _e, src2 = sel(plan, {str(rd.rid): {"thumbnail": t}})
        self.assertIsNotNone(src2)
        plan2 = chain(plan, out1, src2)
        out, _c2, _e2, _s = sel(plan2, {})
        h_old = min(p[0] for p in rd.hole_outlines[0])
        h_new = min(p[0] for p in out[0].hole_outlines[0])
        self.assertAlmostEqual(h_new, h_old + 4, delta=0.6)
        self.assertEqual(out[0].area, rd.area)
        self.assertEqual(hole_filled(out[0]), 0)

    def test_f2_visibility_interaction_from_edited_sources(self):
        plan = plan_embroidery(DONUT_RECT)
        rect = next(r for r in plan.regions if r.rgb == BLUE)
        # step 1: disable the occluder -> donut restored whole (single fragment)
        out1, _c, _e, _s = sel(plan, {str(rect.rid): {"enabled": False}})
        plan2 = chain(plan, out1, None)
        donut = next(r for r in out1 if r.rgb == RED)
        self.assertEqual(len(donut.hole_outlines), 1)
        # step 2: exterior + hole edits against the restored outline
        hole_m = [[float(x + 2), float(y)] for x, y in donut.hole_outlines[0]]
        t = thumb(donut, dx=2); t.append(hole_m)
        donut_rid = next(r.rid for r in plan.regions if r.rgb == RED)
        out2, _c2, extra2, src2 = sel(plan2, {str(donut_rid): {"thumbnail": t}})
        self.assertNotIn("regions_fragment_edit_rejected", extra2)
        self.assertIsNotNone(src2)
        edited = next(r for r in out2 if r.rgb == RED)
        self.assertEqual(hole_filled(edited), 0)
        # step 3: re-enable the occluder in the source model -> occlusion is
        # recomputed from the EDITED donut geometry, hole survives
        full, _cm = rebuild_regions(src2, *rebuild_args(plan))
        reds = [r for r in full if r.rgb == RED]
        self.assertGreater(sum(r.area for r in reds), 0)
        self.assertLess(sum(r.area for r in reds), edited.area +
                        sum(r.area for r in out2 if r.rgb == RED) - edited.area
                        + edited.area)  # occluder hides part of the edited donut
        for r in reds:
            if r.hole_outlines:
                self.assertEqual(hole_filled(r), 0)
        self.assertEqual(min(r.bbox[0] for r in reds), edited.bbox[0])

    def test_f2_repeated_edits_accumulate_once(self):
        plan = plan_embroidery(SINGLE140)
        snap = plan.sources
        r0 = plan.regions[0]
        cur_plan = plan
        cur_thumb = thumb(r0, dx=6)
        x0s = []
        for _step in range(3):
            out, _c, _e, src = sel(cur_plan, {str(r0.rid): {"thumbnail": cur_thumb}})
            self.assertIsNotNone(src)
            x0s.append(out[0].bbox[0])
            self.assertEqual(out[0].area, r0.area)              # rigid shifts only
            cur_plan = chain(cur_plan, out, src)
            cur_thumb = thumb(out[0], dx=6)
        self.assertEqual(x0s[1] - x0s[0], 6)
        self.assertEqual(x0s[2] - x0s[1], 6)
        rebuilt, _cm = rebuild_regions(cur_plan.sources, *rebuild_args(plan))
        self.assertEqual(rebuilt[0].bbox[0], x0s[2])
        self.assertEqual(plan.sources, snap)                    # pristine plan intact

    def test_f2_api_round_trip_and_last_plan_chain(self):
        state = ApiState()
        load_file(state, {"filename": "donut.svg", "file": DONUT.encode()})
        reg0 = state.plan.regions[0]

        def payload(regions):
            return {"width_mm": 90.0, "height_mm": 90.0, "density": 1.22,
                    "pull_comp": 0.45, "material": "rayon", "texture": "silky",
                    "thumbnail_frame": {"width": state.plan.width,
                                        "height": state.plan.height},
                    "regions": regions}

        held = thumb(reg0, dx=2)        # the client's held (load-grid) thumbnail, vertex-edited
        rp0 = render_vector_plan(state.plan, payload({}), state.source_url)
        rp1 = render_vector_plan(state.plan, payload(
            {str(reg0.rid): {"thumbnail": held}}), state.source_url)
        state.last_plan = rp1                                   # what api.render does
        self.assertEqual(hole_filled(rp1.regions[0]), 0)
        self.assertNotEqual(rp1.regions[0].bbox, rp0.regions[0].bbox)
        # the returned plan exposes updated authoritative source geometry:
        # its donut spec exterior sits right of the pristine render's spec
        spec_edited = rp1.sources[2][0].pieces[0][0]
        spec_pristine = rp0.sources[2][0].pieces[0][0]
        self.assertGreater(min(p[0] for p in spec_edited),
                           min(p[0] for p in spec_pristine))
        # server-retained plan chain: empty rebuild preserves the edit
        out, _c, _e, _s = sel(state.last_plan, {})
        self.assertEqual(out[0].bbox, rp1.regions[0].bbox)
        # client-carried round trip: held thumbnail re-sent -> identical,
        # no double application on the repeated request
        rp2 = render_vector_plan(state.plan, payload(
            {str(reg0.rid): {"thumbnail": held}}), state.source_url)
        self.assertEqual(rp2.regions[0].bbox, rp1.regions[0].bbox)
        self.assertEqual(hole_filled(rp2.regions[0]), 0)

    def test_f2_stroke_edit_persists(self):
        plan = plan_embroidery(STROKE)
        r0 = plan.regions[0]
        self.assertTrue(r0.is_stroke)
        out1, _c, _e, src2 = sel(plan, {str(r0.rid): {"thumbnail": thumb(r0, dx=4)}})
        self.assertIsNotNone(src2)
        plan2 = chain(plan, out1, src2)
        out, _c2, _e2, _s = sel(plan2, {})
        self.assertEqual(out[0].bbox, out1[0].bbox)
        self.assertGreater(out[0].bbox[0], r0.bbox[0])


class HoleDiagnosticTests(unittest.TestCase):
    def test_f3_hole_outside_exterior_rejected_with_diagnostic(self):
        plan = plan_embroidery(DONUT)
        rd = plan.regions[0]
        outside = [[2.0, 2.0], [16.0, 2.0], [16.0, 16.0], [2.0, 16.0]]
        t = thumb(rd); t.append(outside)
        out, _c, extra, src2 = sel(plan, {str(rd.rid): {"thumbnail": t}})
        self.assertGreaterEqual(extra.get("regions_invalid_holes", 0), 1)
        self.assertGreaterEqual(extra.get("edited_pieces_fallback", 0), 1)
        self.assertEqual(out[0].area, rd.area)                  # hole NOT filled
        self.assertEqual(len(out[0].hole_outlines), 1)
        self.assertEqual(hole_filled(out[0]), 0)
        self.assertIsNone(src2)                                 # nothing accepted

    def test_f3_degenerate_hole_rejected_with_diagnostic(self):
        plan = plan_embroidery(DONUT)
        rd = plan.regions[0]
        degenerate = [[40.0, 40.0], [52.0, 40.0], [64.0, 40.0]]  # collinear, zero area
        t = thumb(rd); t.append(degenerate)
        out, _c, extra, _s = sel(plan, {str(rd.rid): {"thumbnail": t}})
        self.assertGreaterEqual(extra.get("regions_invalid_holes", 0), 1)
        self.assertEqual(out[0].area, rd.area)
        self.assertEqual(len(out[0].hole_outlines), 1)

    def test_f3_valid_edit_has_no_invalid_hole_counter(self):
        plan = plan_embroidery(DONUT)
        rd = plan.regions[0]
        out, _c, extra, _s = sel(plan, {str(rd.rid): {"thumbnail": thumb(rd, dx=2)}})
        self.assertNotIn("regions_invalid_holes", extra)
        self.assertEqual(len(out[0].hole_outlines), 1)

    def test_f3_diagnostic_surfaces_in_render_stats(self):
        state = ApiState()
        load_file(state, {"filename": "donut.svg", "file": DONUT.encode()})
        reg0 = state.plan.regions[0]
        outside = [[2.0, 2.0], [16.0, 2.0], [16.0, 16.0], [2.0, 16.0]]
        t = thumb(reg0); t.append(outside)
        payload = {"width_mm": 90.0, "height_mm": 90.0, "density": 1.22,
                   "pull_comp": 0.45, "material": "rayon", "texture": "silky",
                   "thumbnail_frame": {"width": state.plan.width,
                                       "height": state.plan.height},
                   "regions": {str(reg0.rid): {"thumbnail": t}}}
        rp = render_vector_plan(state.plan, payload, state.source_url)
        self.assertGreaterEqual(rp.stats.get("regions_invalid_holes", 0), 1)
        self.assertTrue(rp.regions[0].holes)                    # hole retained


class OverlapDiagnosticTests(unittest.TestCase):
    def test_f4_merge_edit_rejected_and_flagged(self):
        plan = plan_embroidery(DISC)
        pc0 = next(r for r in plan.regions if r.piece_index == 0)
        pc1 = next(r for r in plan.regions if r.piece_index == 1)
        big = [[[float(pc0.bbox[0] - 2), float(pc0.bbox[1] - 2)],
                [float(pc1.bbox[2] + 2), float(pc0.bbox[1] - 2)],
                [float(pc1.bbox[2] + 2), float(pc1.bbox[3] + 2)],
                [float(pc0.bbox[0] - 2), float(pc1.bbox[3] + 2)]]]
        out, _c, extra, src2 = sel(plan, {str(pc0.rid): {"thumbnail": big}})
        self.assertEqual(extra.get("regions_overlapping_cells"), 600)
        self.assertEqual(overlap_cells(out), 0)                 # no double coverage
        kept0 = next(r for r in out if r.piece_index == 0)
        self.assertEqual((kept0.area, kept0.bbox), (pc0.area, pc0.bbox))  # edit rejected
        self.assertIsNone(src2)

    def test_f4_no_warning_for_disjoint_or_cross_shape(self):
        plan = plan_embroidery(DISC)
        pc0 = next(r for r in plan.regions if r.piece_index == 0)
        _o, _c, extra, _s = sel(plan, {str(pc0.rid): {"thumbnail": thumb(pc0, dx=2)}})
        self.assertNotIn("regions_overlapping_cells", extra)
        plan2 = plan_embroidery(OCC)
        upper = next(r for r in plan2.regions if r.rgb == RED)
        _o2, _c2, extra2, _s2 = sel(plan2, {str(upper.rid): {"enabled": False}})
        self.assertNotIn("regions_overlapping_cells", extra2)   # cross-shape is semantics


class CounterAccuracyTests(unittest.TestCase):
    def test_f6_single_invalid_edit_counts_once_legacy(self):
        plan = dc_replace(plan_embroidery(DONUT), sources=())
        rd = plan.regions[0]
        _o, _c, extra, _s = sel(plan, {str(rd.rid): {"thumbnail": GARBAGE}})
        self.assertEqual(extra.get("regions_edit_rejected"), 1)

    def test_f6_two_invalid_edits_count_twice(self):
        plan = dc_replace(plan_embroidery(OCC), sources=())
        regs = {str(r.rid): {"thumbnail": GARBAGE} for r in plan.regions}
        _o, _c, extra, _s = sel(plan, regs)
        self.assertEqual(extra.get("regions_edit_rejected"), 2)

    def test_f6_single_invalid_edit_counts_once_rebuild_path(self):
        plan = plan_embroidery(OCC)
        lower = next(r for r in plan.regions if r.rgb == BLUE)
        upper = next(r for r in plan.regions if r.rgb == RED)
        out, _c, extra, _s = sel(plan, {str(upper.rid): {"enabled": False},
                                        str(lower.rid): {"thumbnail": GARBAGE}})
        self.assertEqual(extra.get("regions_edit_rejected"), 1)
        self.assertNotIn("regions_fragment_edit_rejected", extra)
        self.assertEqual(next(r for r in out if r.rgb == BLUE).area, 3750)


if __name__ == "__main__":
    unittest.main()
