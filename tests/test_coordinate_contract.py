"""Wave 2D.3: browser/server thumbnail coordinate contract.

Simulates the browser faithfully at the ApiState level (the same calls the
HTTP handlers make): regions are held exactly as ``_region_json`` returns
them, edited by shifting thumbnail points in the held frame, and re-sent
whole with a declared ``thumbnail_frame``. Geometry assertions are made on
rendered-plan bboxes (fresh grid) and physical-mm deltas.
"""
import copy
import unittest

from src.web.api import ApiState, _region_json, load_file
from src.web.svg_replan import render_vector_plan


def svg(w, h, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'


DONUT = svg(100, 100, '<path fill-rule="evenodd" fill="#c03030" d="M25 25 H75 V75 H25 Z '
                      'M42 42 H58 V58 H42 Z"/>')
DISC = svg(120, 60, '<path fill="#c03030" d="M10 20 H40 V40 H10 Z M70 20 H100 V40 H70 Z"/>')
OCC = svg(100, 80, '<rect x="10" y="20" width="60" height="40" fill="#2040c0"/>'
                   '<rect x="40" y="30" width="30" height="30" fill="#c03030"/>')

BLUE, RED = (32, 64, 192), (192, 48, 48)
DIAG_KEYS = ("regions_unmapped_edit", "regions_invalid_holes", "edited_pieces_fallback",
             "regions_fragment_edit_rejected", "regions_edit_rejected")


def load(fixture):
    state = ApiState()
    resp = load_file(state, {"filename": "d.svg", "file": fixture.encode()})
    return state, resp


def payload(held_regions, frame=None, width_mm=90.0, height_mm=90.0):
    p = {"width_mm": width_mm, "height_mm": height_mm, "density": 1.22,
         "pull_comp": 0.45, "material": "rayon", "texture": "silky",
         "regions": {str(r["id"]): r for r in held_regions}}
    if frame is not None:
        p["thumbnail_frame"] = {"width": frame[0], "height": frame[1]}
    return p


def shift(held_regions, dx, only_id=None):
    out = copy.deepcopy(held_regions)
    for r in out:
        if only_id is None or r["id"] == only_id:
            r["thumbnail"] = [[[x + dx, y] for x, y in ring] for ring in r["thumbnail"]]
    return out


def diag(plan):
    return {k: plan.stats[k] for k in DIAG_KEYS if k in plan.stats}


def dx_of(plan, pristine, rgb=None, piece=None):
    def pick(regions):
        rs = [r for r in regions if (rgb is None or r.rgb == rgb)
              and (piece is None or r.piece_index == piece)]
        return min(rs, key=lambda r: r.bbox[0])
    return pick(plan.regions).bbox[0] - pick(pristine.regions).bbox[0]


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


class NoOpRoundTripTests(unittest.TestCase):
    def test_a_noop_load_frame_and_render_frame(self):
        state, resp = load(DONUT)
        pristine = render_vector_plan(state.plan, payload([]), state.source_url)
        # load-held thumbnails, unchanged, declared load frame
        held = resp["regions"]
        rp = render_vector_plan(state.plan, payload(held, (resp["width"], resp["height"])),
                                state.source_url)
        self.assertEqual(rp.regions[0].bbox, pristine.regions[0].bbox)
        self.assertEqual(diag(rp), {})
        # adopted render regions, unchanged, declared render frame
        held1 = _region_json(rp.regions)
        rp2 = render_vector_plan(state.plan, payload(held1, (rp.width, rp.height)),
                                 state.source_url)
        self.assertEqual(rp2.regions[0].bbox, pristine.regions[0].bbox)
        self.assertEqual(diag(rp2), {})
        self.assertEqual(hole_filled(rp2.regions[0]), 0)

    def test_a_noop_without_frame_is_clean(self):
        state, resp = load(DONUT)
        pristine = render_vector_plan(state.plan, payload([]), state.source_url)
        rp = render_vector_plan(state.plan, payload(resp["regions"]), state.source_url)
        self.assertEqual(rp.regions[0].bbox, pristine.regions[0].bbox)
        self.assertNotIn("regions_unmapped_edit", rp.stats)


class DisplacementTests(unittest.TestCase):
    def test_b_single_displacement_exactly_once(self):
        state, resp = load(DONUT)
        pristine = render_vector_plan(state.plan, payload([]), state.source_url)
        ratio = pristine.width / state.plan.width           # 900/100 = 9
        # +5 cells in the load frame -> +45 fresh cells, applied once
        rp = render_vector_plan(state.plan, payload(
            shift(resp["regions"], 5), (resp["width"], resp["height"])), state.source_url)
        self.assertEqual(dx_of(rp, pristine), round(5 * ratio))
        self.assertEqual(diag(rp), {})
        # +5 cells in the render frame -> +5 fresh cells (no second scale)
        held1 = _region_json(pristine.regions)
        rp2 = render_vector_plan(state.plan, payload(
            shift(held1, 5), (pristine.width, pristine.height)), state.source_url)
        self.assertEqual(dx_of(rp2, pristine), 5)
        self.assertEqual(diag(rp2), {})

    def test_c_repeated_edits_adopting_responses(self):
        state, resp = load(DONUT)
        pristine = render_vector_plan(state.plan, payload([]), state.source_url)
        held = _region_json(pristine.regions)
        frame = (pristine.width, pristine.height)
        for cycle in (1, 2, 3):
            rp = render_vector_plan(state.plan, payload(shift(held, 5), frame),
                                    state.source_url)
            self.assertEqual(dx_of(rp, pristine), 5 * cycle)
            self.assertEqual(diag(rp), {})
            held = _region_json(rp.regions)
            frame = (rp.width, rp.height)
        self.assertEqual(hole_filled(rp.regions[0]), 0)

    def test_c_repeated_edits_held_load_frame(self):
        # W41-faithful client: regions never replaced by responses; the held
        # load-frame thumbnail accumulates +5 per edit and is re-sent.
        state, resp = load(DONUT)
        pristine = render_vector_plan(state.plan, payload([]), state.source_url)
        ratio = pristine.width / state.plan.width
        held = resp["regions"]
        for cycle in (1, 2, 3):
            held = shift(held, 5)
            rp = render_vector_plan(state.plan, payload(
                held, (resp["width"], resp["height"])), state.source_url)
            self.assertEqual(dx_of(rp, pristine), round(5 * cycle * ratio))


class ScaleVariationTests(unittest.TestCase):
    def test_d_physical_invariance_across_resolutions(self):
        state, resp = load(DONUT)
        p90 = render_vector_plan(state.plan, payload([], width_mm=90.0, height_mm=90.0),
                                 state.source_url)
        p45 = render_vector_plan(state.plan, payload([], width_mm=45.0, height_mm=45.0),
                                 state.source_url)
        # equivalent world edit: +10 cells @900-frame == +5 cells @450-frame
        r90 = render_vector_plan(state.plan, payload(
            shift(_region_json(p90.regions), 10), (p90.width, p90.height),
            width_mm=90.0, height_mm=90.0), state.source_url)
        r45 = render_vector_plan(state.plan, payload(
            shift(_region_json(p45.regions), 5), (p45.width, p45.height),
            width_mm=90.0, height_mm=90.0), state.source_url)
        mm90 = dx_of(r90, p90) * (90.0 / r90.width)
        mm45 = dx_of(r45, p90) * (90.0 / r45.width)
        self.assertAlmostEqual(mm90, mm45, delta=0.25)
        self.assertAlmostEqual(mm90, 1.0, delta=0.25)        # 10 cells @900 = 1mm


class HolesComponentsFragmentTests(unittest.TestCase):
    def test_e_exterior_edit_preserves_hole(self):
        state, resp = load(DONUT)
        rp = render_vector_plan(state.plan, payload(
            shift(resp["regions"], 5), (resp["width"], resp["height"])), state.source_url)
        reg = rp.regions[0]
        self.assertTrue(reg.holes)
        self.assertEqual(hole_filled(reg), 0)

    def test_e_disconnected_piece_mapping(self):
        state, resp = load(DISC)
        pristine = render_vector_plan(state.plan, payload([]), state.source_url)
        target = max(resp["regions"], key=lambda r: r["bbox"][0])   # right piece
        rp = render_vector_plan(state.plan, payload(
            shift(resp["regions"], 3, only_id=target["id"]),
            (resp["width"], resp["height"])), state.source_url)
        ratio = rp.width / state.plan.width
        self.assertEqual(dx_of(rp, pristine, piece=1), round(3 * ratio))
        self.assertEqual(dx_of(rp, pristine, piece=0), 0)

    def test_e_fragment_edit_still_rejected(self):
        state, resp = load(OCC)
        pristine = render_vector_plan(state.plan, payload([]), state.source_url)
        lower = next(r for r in resp["regions"] if r["shape_id"] == 0)
        rp = render_vector_plan(state.plan, payload(
            shift(resp["regions"], 4, only_id=lower["id"]),
            (resp["width"], resp["height"])), state.source_url)
        self.assertGreaterEqual(rp.stats.get("regions_fragment_edit_rejected", 0), 1)
        self.assertEqual(dx_of(rp, pristine, rgb=BLUE), 0)
        self.assertEqual(next(r for r in rp.regions if r.rgb == BLUE).area,
                         next(r for r in pristine.regions if r.rgb == BLUE).area)


class InvalidPayloadTests(unittest.TestCase):
    def _setup(self):
        state, resp = load(DONUT)
        pristine = render_vector_plan(state.plan, payload([]), state.source_url)
        return state, resp, pristine

    def test_f_missing_frame_edit_rejected(self):
        state, resp, pristine = self._setup()
        rp = render_vector_plan(state.plan, payload(shift(resp["regions"], 5)),
                                state.source_url)
        self.assertGreaterEqual(rp.stats.get("regions_unmapped_edit", 0), 1)
        self.assertEqual(rp.regions[0].bbox, pristine.regions[0].bbox)

    def test_f_malformed_frame_rejected(self):
        state, resp, pristine = self._setup()
        for bad in ({"width": "x", "height": 100}, {"width": -3, "height": 100},
                    {"width": 100}, "junk"):
            p = payload(shift(resp["regions"], 5))
            p["thumbnail_frame"] = bad
            rp = render_vector_plan(state.plan, p, state.source_url)
            self.assertGreaterEqual(rp.stats.get("regions_unmapped_edit", 0), 1, bad)
            self.assertEqual(rp.regions[0].bbox, pristine.regions[0].bbox, bad)

    def test_f_mismatched_frame_rejected(self):
        state, resp, pristine = self._setup()
        held1 = _region_json(pristine.regions)              # 900-grid thumbnails
        rp = render_vector_plan(state.plan, payload(
            shift(held1, 5), (resp["width"], resp["height"])), state.source_url)
        self.assertGreaterEqual(rp.stats.get("regions_unmapped_edit", 0), 1)
        self.assertEqual(rp.regions[0].bbox, pristine.regions[0].bbox)

    def test_f_stale_rid_rejected_geometry_preserved(self):
        state, resp, pristine = self._setup()
        held = shift(resp["regions"], 5)
        stale = copy.deepcopy(held[0])
        stale["id"] = 999
        p = payload(held, (resp["width"], resp["height"]))
        p["regions"]["999"] = stale
        rp = render_vector_plan(state.plan, p, state.source_url)
        self.assertGreaterEqual(rp.stats.get("regions_unmapped_edit", 0), 1)
        # the legitimate region edit still applies exactly once
        self.assertEqual(dx_of(rp, pristine), round(5 * pristine.width / state.plan.width))


class NeighbourTests(unittest.TestCase):
    def test_disjoint_edit_preserves_neighbour_hole_and_machine_locks(self):
        from src.embroidery.machine_plan import build_machine_plan
        from src.web.api import _machine_items
        state, resp = load("""<svg xmlns="http://www.w3.org/2000/svg" width="48mm" height="30mm" viewBox="0 0 192 120">
  <path fill="#136a78" d="M12 100 L63 16 L85 52 L56 100 Z"/>
  <path fill="#187786" fill-rule="evenodd" d="M66 100 L111 27 L162 100 Z M100 83 L112 62 L127 83 Z"/>
  <path fill="#dc6238" d="M143 25 L151 17 L163 17 L171 25 L171 37 L163 45 L151 45 L143 37 Z"/>
</svg>""")
        held = resp["regions"]
        frame = resp["width"], resp["height"]

        def render():
            data = payload(held, frame, 48, 30)
            data.update(material="felt_chevron", thread_width_mm=.35)
            return render_vector_plan(state.plan, data, state.source_url)

        def sewn(plan):
            rows = _machine_items(build_machine_plan(plan, plan.scale.mm_per_px))
            return [e for e in rows if e[5] in (1, 2) and e[0] in ("stitch", "underlay")]

        before = render()
        tip = min(held[0]["thumbnail"][0], key=lambda p: p[1])
        tip[0] -= 7 * frame[0] / 480
        tip[1] += 9 * frame[1] / 300
        after = render()
        self.assertNotEqual(before.regions[0].outline, after.regions[0].outline)
        self.assertTrue(before.regions[1].hole_outlines)
        self.assertTrue(any(e[9] for e in sewn(before)))
        self.assertEqual(sewn(before), sewn(after))
        self.assertEqual(before.regions[1:], after.regions[1:])


if __name__ == "__main__":
    unittest.main()
