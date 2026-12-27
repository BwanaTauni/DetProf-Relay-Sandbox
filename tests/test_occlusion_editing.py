"""Wave 2D: occlusion recomputation, hole-preserving edits, source identity.

Tests exercise the real paths: plan_embroidery -> web render (ApiState +
render_vector_plan) for occlusion/edit behaviour, and plan_embroidery ->
_selected_regions / edited_region for topology and identity. Areas are
compared in mm^2 (grid-invariant) or as exact cell counts at a fixed grid.
"""
import unittest

from src.embroidery.dst_io import export_dst
from src.embroidery.machine_plan import build_machine_plan
from src.embroidery.planner import plan_embroidery
from src.web.api import ApiState, load_file
from src.web.svg_replan import _selected_regions, edited_region, render_vector_plan

OCC = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 80">'
       '<rect x="10" y="20" width="60" height="40" fill="#2040c0"/>'
       '<rect x="40" y="30" width="30" height="30" fill="#c03030"/></svg>')
DONUT = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
         '<path fill-rule="evenodd" fill="#c03030" d="M25 25 H75 V75 H25 Z '
         'M42 42 H58 V58 H42 Z"/></svg>')
NESTED_EO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">'
             '<path fill-rule="evenodd" fill="#c03030" d="M20 20 H100 V100 H20 Z '
             'M35 35 H85 V85 H35 Z M50 50 H70 V70 H50 Z M57 57 H63 V63 H57 Z"/></svg>')
NESTED_NZ = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">'
             '<path fill-rule="nonzero" fill="#c03030" d="M20 20 H100 V100 H20 Z '
             'M35 35 H85 V85 H35 Z M50 50 H70 V70 H50 Z M57 57 H63 V63 H57 Z"/></svg>')
DISC = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60">'
        '<path fill="#c03030" d="M10 20 H40 V40 H10 Z M70 20 H100 V40 H70 Z"/></svg>')

LOWER = (32, 64, 192)
UPPER = (192, 48, 48)


def _area_mm2(plan, rgb):
    regs = [r for r in plan.regions if r.rgb == rgb]
    if not regs:
        return 0.0
    return sum(r.area for r in regs) * plan.scale.mm_per_px ** 2


class OcclusionRenderTests(unittest.TestCase):
    def _render(self, settings):
        state = ApiState()
        load_file(state, {"filename": "occ.svg", "file": OCC.encode()})
        payload = {"width_mm": 90.0, "height_mm": 72.0, "density": 1.22,
                   "pull_comp": 0.45, "material": "rayon", "texture": "silky",
                   "thumbnail_frame": {"width": state.plan.width,
                                       "height": state.plan.height},
                   "regions": settings}
        return state, render_vector_plan(state.plan, payload, state.source_url)

    def _rid(self, state, rgb):
        return next(r.rid for r in state.plan.regions if r.rgb == rgb)

    def test_disable_upper_restores_lower(self):
        _s, baseline = self._render({})
        occ_mm2 = _area_mm2(baseline, LOWER)
        self.assertGreater(occ_mm2, 0)
        state, disabled = self._render(
            {str(self._rid(_s, UPPER)): {"enabled": False}})
        # the upper region is gone and the lower one regains its full extent
        self.assertEqual(_area_mm2(disabled, UPPER), 0.0)
        ratio = _area_mm2(disabled, LOWER) / occ_mm2
        self.assertGreater(ratio, 1.45)
        self.assertLess(ratio, 1.75)
        # determinism: identical repeat render, identical mask bytes
        _s2, again = self._render({str(self._rid(state, UPPER)): {"enabled": False}})
        m1 = next(r.mask for r in disabled.regions if r.rgb == LOWER)
        m2 = next(r.mask for r in again.regions if r.rgb == LOWER)
        self.assertEqual(bytes(m1), bytes(m2))
        # re-enabling restores the occluded result
        _s3, restored = self._render({str(self._rid(state, UPPER)): {"enabled": True}})
        self.assertAlmostEqual(_area_mm2(restored, LOWER), occ_mm2,
                               delta=0.02 * occ_mm2)

    def test_edit_upper_recomputes_lower(self):
        state, baseline = self._render({})
        occ_mm2 = _area_mm2(baseline, LOWER)
        upper = next(r for r in state.plan.regions if r.rgb == UPPER)
        thumb = [[[float(x + 15), float(y)] for x, y in ring] for ring in upper.outline]
        _s, edited = self._render({str(upper.rid): {"thumbnail": thumb}})
        # overlap shrank: lower visible area grows; upper moved right
        self.assertGreater(_area_mm2(edited, LOWER), occ_mm2 * 1.15)
        new_upper = next(r for r in edited.regions if r.rgb == UPPER)
        old_cx = (upper.bbox[0] + upper.bbox[2]) / 2 * state.plan.scale.mm_per_px
        new_cx = (new_upper.bbox[0] + new_upper.bbox[2]) / 2 * edited.scale.mm_per_px
        self.assertGreater(new_cx, old_cx)


class HolePreservationTests(unittest.TestCase):
    def test_donut_exterior_edit_keeps_hole(self):
        plan = plan_embroidery(DONUT)
        reg = plan.regions[0]
        self.assertEqual(len(reg.hole_outlines), 1)
        thumb = [[[float(x + 2), float(y)] for x, y in ring] for ring in reg.outline]
        edited = edited_region(reg, {"thumbnail": thumb}, plan.width, plan.height)
        self.assertEqual(edited.area, reg.area)          # rigid shift, same area
        self.assertEqual(len(edited.hole_outlines), 1)
        # no filled cell inside the retained hole (inset window)
        hole = edited.hole_outlines[0]
        hx = (min(p[0] for p in hole), max(p[0] for p in hole))
        hy = (min(p[1] for p in hole), max(p[1] for p in hole))
        filled = 0
        for gy in range(edited.bbox[1], edited.bbox[3]):
            for gx in range(edited.bbox[0], edited.bbox[2]):
                if (hx[0] + 2 < gx + .5 < hx[1] - 2 and hy[0] + 2 < gy + .5 < hy[1] - 2):
                    filled += edited.mask[(gy - edited.bbox[1]) * edited.bw
                                          + (gx - edited.bbox[0])]
        self.assertEqual(filled, 0)

    def test_donut_hole_ring_edit_moves_hole(self):
        plan = plan_embroidery(DONUT)
        reg = plan.regions[0]
        old_hole = reg.hole_outlines[0]
        moved_hole = [[float(x + 3), float(y)] for x, y in old_hole]
        thumb = [[[float(x + 2), float(y)] for x, y in ring] for ring in reg.outline]
        thumb.append(moved_hole)
        edited = edited_region(reg, {"thumbnail": thumb}, plan.width, plan.height)
        self.assertEqual(len(edited.hole_outlines), 1)
        new_min_x = min(p[0] for p in edited.hole_outlines[0])
        self.assertAlmostEqual(new_min_x, min(p[0] for p in old_hole) + 3.0, places=6)
        # the vacated strip of the old hole (left of the moved hole) is now filled
        ox = (min(p[0] for p in old_hole), min(p[0] for p in old_hole) + 3)
        oy = (min(p[1] for p in old_hole) + 3, max(p[1] for p in old_hole) - 3)
        filled = 0
        for gy in range(edited.bbox[1], edited.bbox[3]):
            for gx in range(edited.bbox[0], edited.bbox[2]):
                if ox[0] + 1 < gx + .5 < ox[1] and oy[0] < gy + .5 < oy[1]:
                    filled += edited.mask[(gy - edited.bbox[1]) * edited.bw
                                          + (gx - edited.bbox[0])]
        self.assertGreater(filled, 20)
        # the interior of the moved hole stays empty
        nx = (new_min_x + 3, max(p[0] for p in edited.hole_outlines[0]) - 3)
        still_empty = 0
        for gy in range(edited.bbox[1], edited.bbox[3]):
            for gx in range(edited.bbox[0], edited.bbox[2]):
                if nx[0] < gx + .5 < nx[1] and oy[0] < gy + .5 < oy[1]:
                    still_empty += edited.mask[(gy - edited.bbox[1]) * edited.bw
                                               + (gx - edited.bbox[0])]
        self.assertEqual(still_empty, 0)

    def test_donut_render_exterior_edit_keeps_hole(self):
        state = ApiState()
        load_file(state, {"filename": "donut.svg", "file": DONUT.encode()})
        reg = state.plan.regions[0]
        thumb = [[[float(x + 2), float(y)] for x, y in ring] for ring in reg.outline]
        payload = {"width_mm": 90.0, "height_mm": 90.0, "density": 1.22,
                   "pull_comp": 0.45, "material": "rayon", "texture": "silky",
                   "thumbnail_frame": {"width": state.plan.width,
                                       "height": state.plan.height},
                   "regions": {str(reg.rid): {"thumbnail": thumb}}}
        rendered = render_vector_plan(state.plan, payload, state.source_url)
        out = rendered.regions[0]
        self.assertTrue(out.holes)
        hole = out.hole_outlines[0]
        hx = (min(p[0] for p in hole), max(p[0] for p in hole))
        hy = (min(p[1] for p in hole), max(p[1] for p in hole))
        filled = 0
        for gy in range(out.bbox[1], out.bbox[3]):
            for gx in range(out.bbox[0], out.bbox[2]):
                if (hx[0] + 3 < gx + .5 < hx[1] - 3 and hy[0] + 3 < gy + .5 < hy[1] - 3):
                    filled += out.mask[(gy - out.bbox[1]) * out.bw + (gx - out.bbox[0])]
        self.assertEqual(filled, 0)
        self.assertGreater(len(rendered.stitches), 0)

    def test_nested_topology_preserved(self):
        plan = plan_embroidery(NESTED_EO)
        self.assertEqual(len(plan.regions), 2)     # frame + island
        frame, island = plan.regions
        self.assertEqual(len(frame.hole_outlines), 1)
        self.assertEqual(len(island.hole_outlines), 1)
        thumb = [[[float(x + 2), float(y)] for x, y in ring] for ring in frame.outline]
        regions, _cmap, _extra, _src = _selected_regions(
            plan, {"regions": {str(frame.rid): {"thumbnail": thumb}}})
        self.assertEqual(len(regions), 2)
        new_island = min(regions, key=lambda r: r.area)
        self.assertEqual(new_island.area, island.area)   # untouched piece, exact
        self.assertEqual(len(new_island.hole_outlines), 1)

    def test_nonzero_nested_has_no_invented_hole(self):
        plan = plan_embroidery(NESTED_NZ)
        self.assertEqual(len(plan.regions), 1)
        reg = plan.regions[0]
        self.assertEqual(reg.hole_outlines, ())
        thumb = [[[float(x + 2), float(y)] for x, y in ring] for ring in reg.outline]
        edited = edited_region(reg, {"thumbnail": thumb}, plan.width, plan.height)
        self.assertEqual(edited.area, reg.area)
        self.assertEqual(edited.hole_outlines, ())


class SourceIdentityTests(unittest.TestCase):
    def test_disconnected_pieces_share_source_identity(self):
        plan = plan_embroidery(DISC)
        self.assertEqual(len(plan.regions), 2)
        self.assertEqual({r.shape_id for r in plan.regions}, {0})
        self.assertEqual({r.piece_index for r in plan.regions}, {0, 1})
        doc_w, doc_h, records = plan.sources
        self.assertEqual((doc_w, doc_h), (120.0, 60.0))
        self.assertEqual(len(records), 1)
        self.assertEqual(len(records[0].pieces), 2)
        # disable one piece: the other survives untouched
        target = plan.regions[0]
        regions, _c, _e, _src = _selected_regions(
            plan, {"regions": {str(target.rid): {"enabled": False}}})
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0].piece_index, 1 - target.piece_index)
        self.assertEqual(regions[0].area, plan.regions[1].area)

    def test_paint_order_recoverable_and_stable(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 80">'
               '<rect x="5" y="5" width="20" height="20" fill="#ff0000"/>'
               '<rect x="60" y="5" width="20" height="20" fill="#00aa00"/>'
               '<rect x="30" y="40" width="20" height="20" fill="#0000ff"/></svg>')
        plan = plan_embroidery(svg)
        _w, _h, records = plan.sources
        self.assertEqual([r.index for r in records], [0, 1, 2])   # document order
        self.assertEqual([r.shape_id for r in plan.regions], [0, 1, 2])
        # machine-plan building must not disturb source order on the plan
        build_machine_plan(plan)
        self.assertEqual([r.shape_id for r in plan.regions], [0, 1, 2])
        self.assertEqual([r.index for r in plan.sources[2]], [0, 1, 2])

    def test_invalid_edit_rejected_not_applied(self):
        plan = plan_embroidery(DONUT)
        reg = plan.regions[0]
        regions, _c, extra, _src = _selected_regions(
            plan, {"regions": {str(reg.rid): {"thumbnail": [[0, 0], ["x"], [1, 1]]}}})
        self.assertGreaterEqual(extra.get("regions_edit_rejected", 0), 1)
        self.assertEqual(regions[0].area, reg.area)
        # a degenerate edit is rejected loudly, never silently emptied
        degenerate = {"thumbnail": [[[10.0, 10.0], [20.0, 10.0], [30.0, 10.0]]]}
        with self.assertRaises(ValueError):
            edited_region(reg, degenerate, plan.width, plan.height)


if __name__ == "__main__":
    unittest.main()
