"""Wave 2B.1: integration boundaries — tatami scale threading, web unit
conversion, and DST export scale resolution.

Tolerances are rasterization tolerances (see test_physical_scale): stitch
counts within ~25% and mean lengths within ~40% across replans/resolutions;
scale metadata and override precedence are asserted exactly.
"""
import math
import tempfile
import unittest
from pathlib import Path

from src.embroidery.dst_io import export_dst
from src.embroidery.machine_plan import build_machine_plan
from src.embroidery.planner import StitchConfig, plan_embroidery
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale, Region
from src.embroidery.tatami import generate_underlay
from src.web.api import ApiState, load_file
from src.web.svg_replan import render_vector_plan

RECT = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="70" viewBox="0 0 100 70">'
        '<rect x="10" y="10" width="70" height="45" fill="#c03030"/></svg>')


def _mean_len_mm(plan, kind=None):
    stitches = [s for s in plan.stitches if kind is None or s.kind == kind]
    if not stitches:
        return 0.0
    return (sum(math.hypot(s.x1 - s.x0, s.y1 - s.y0) for s in stitches)
            / len(stitches) * plan.scale.mm_per_px)


class DstScaleResolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        cfg = StitchConfig(work_scale=2.0, mm_per_px=LEGACY_MM_PER_PX / 2)
        self.plan = plan_embroidery(RECT, cfg)  # caller scale 0.0725

    def _export(self, name, **kw):
        path = Path(self.tmp.name) / name
        export_dst(self.plan, path, **kw)
        return path.read_bytes()

    def test_export_without_override_uses_plan_scale(self):
        omitted = self._export("omitted.dst")
        explicit = self._export("explicit.dst", mm_per_px=self.plan.scale.mm_per_px)
        legacy = self._export("legacy.dst", mm_per_px=LEGACY_MM_PER_PX)
        self.assertEqual(omitted, explicit)       # omitted == plan scale, exactly
        self.assertNotEqual(omitted, legacy)      # never silently 0.145

    def test_build_without_override_records_plan_scale_in_b(self):
        plan_b = build_machine_plan(self.plan)
        self.assertEqual(plan_b.mm_per_px, self.plan.scale.mm_per_px)
        self.assertEqual(plan_b.scale_provenance, "caller")

    def test_explicit_override_wins_and_is_recorded(self):
        plan_b = build_machine_plan(self.plan, LEGACY_MM_PER_PX)
        self.assertEqual(plan_b.mm_per_px, LEGACY_MM_PER_PX)
        self.assertEqual(plan_b.scale_provenance, "caller")

    def test_invalid_override_rejected(self):
        with self.assertRaises(ValueError):
            build_machine_plan(self.plan, 0.0)
        with self.assertRaises(ValueError):
            self._export("bad.dst", mm_per_px=-1.0)

    def test_legacy_plan_export_compatible(self):
        plan = plan_embroidery(RECT, StitchConfig())
        p1 = Path(self.tmp.name) / "a.dst"
        p2 = Path(self.tmp.name) / "b.dst"
        export_dst(plan, p1)
        export_dst(plan, p2, mm_per_px=LEGACY_MM_PER_PX)
        self.assertEqual(p1.read_bytes(), p2.read_bytes())


class WebScaleTests(unittest.TestCase):
    def _render(self, density, width_mm=90.0):
        state = ApiState()
        load_file(state, {"filename": "t.svg", "file": RECT.encode()})
        payload = {"width_mm": width_mm, "height_mm": width_mm * 0.6,
                   "density": density, "pull_comp": 0.45, "regions": {},
                   "material": "rayon", "texture": "silky"}
        return render_vector_plan(state.plan, payload, state.source_url)

    def test_fabric_preserves_tatami_scale_after_angle_edit(self):
        from unittest.mock import patch
        from src.embroidery import plan_helpers
        state = ApiState()
        load_file(state, {"filename": "t.svg", "file": RECT.encode()})
        # Like _edited_plan_for_quality, replan from the immutable import on each edit.
        for angle in (17, 73, 17):
            payload = dict(width_mm=20, height_mm=14, density=4.2, material="rayon",
                           regions={"0": {"type": "tatami", "angle": angle}})
            control = render_vector_plan(state.plan, payload, state.source_url)
            with patch.object(plan_helpers, "_push_compensate", wraps=plan_helpers._push_compensate) as push:
                base = render_vector_plan(state.plan, dict(payload, fabric="cotton_twill"), state.source_url)
            self.assertEqual(push.call_args.args[2], PhysicalScale(.1, "caller"))
            self.assertTrue(push.call_args.kwargs["rows"])
            self.assertAlmostEqual(base.regions[0].stitch_angle, math.radians(angle))
            self.assertEqual(base.stitches, control.stitches)
            self.assertEqual(build_machine_plan(base).events, build_machine_plan(control).events)

    def test_fabric_distinguishes_assumed_and_explicit_legacy_grid(self):
        from unittest.mock import patch
        from src.embroidery import plan_helpers
        for provenance in ("assumed", "caller"):
            base = plan_embroidery(RECT, StitchConfig(scale_provenance=provenance))
            payload = dict(fabric="cotton_twill", regions={"0": {"type": "tatami", "angle": 17}})
            with patch.object(plan_helpers, "_push_compensate", wraps=plan_helpers._push_compensate) as push:
                render_vector_plan(base, payload)
            self.assertEqual(push.call_args.args[2], base.scale)
            self.assertEqual(push.call_args.kwargs["rows"], provenance == "caller")

    def test_plan_scale_matches_resized_grid(self):
        plan = self._render(1.22, 90.0)
        self.assertAlmostEqual(plan.scale.mm_per_px, 90.0 / plan.width, places=9)
        self.assertEqual(plan.scale.provenance, "caller")

    def test_pixel_density_converted_at_web_boundary(self):
        # UI "density" is the tatami pitch in working px (slider labelled px):
        # doubling it must widen the physical row spacing (fewer rows by ~2x),
        # preserving the pre-W2B UI meaning after the mm conversion.
        tight = self._render(1.22)
        wide = self._render(2.44)
        n_tight = sum(1 for s in tight.stitches if s.kind == 0)
        n_wide = sum(1 for s in wide.stitches if s.kind == 0)
        self.assertGreater(n_tight, n_wide * 1.5)

    def test_physical_pitch_survives_resize(self):
        wide = self._render(1.22, 90.0)
        narrow = self._render(1.22, 45.0)
        # tatami_len default is 9.2 legacy px = 1.334 mm; mean stitch length in mm
        # stays in that physical neighbourhood at both target sizes.
        for plan in (wide, narrow):
            mean_mm = _mean_len_mm(plan, kind=0)
            self.assertGreater(mean_mm, 0.7)
            self.assertLess(mean_mm, 2.0)
        self.assertAlmostEqual(_mean_len_mm(wide, 0), _mean_len_mm(narrow, 0),
                               delta=0.4 * _mean_len_mm(wide, 0))


class TatamiScaleTests(unittest.TestCase):
    def _region(self, area=1000):
        bw, bh = 40, 25
        return Region(1, 0, 0, (0, 0, 0), (0, 0, bw, bh), area,
                      bytearray(b"\x01" * (bw * bh)), 5.0, 0.0, 0.0, "tatami", 0.0)

    def test_underlay_area_gate_uses_physical_scale(self):
        region = self._region()
        legacy = generate_underlay(region, 5.4, 9.2, 1.46,
                                   scale=PhysicalScale(LEGACY_MM_PER_PX))
        fine = generate_underlay(region, 5.4 * 4, 9.2 * 4, 1.46 * 4,
                                 scale=PhysicalScale(LEGACY_MM_PER_PX / 4))
        self.assertTrue(legacy)   # 1000 cells = 21 mm2 >= 9.45 mm2 gate
        self.assertEqual(fine, [])  # same cell area is 1.3 mm2 at the finer scale

    def test_motif_and_underlay_pitch_invariant(self):
        plans = {}
        for ws in (1.0, 2.0):
            cfg = StitchConfig(work_scale=ws, mm_per_px=LEGACY_MM_PER_PX / ws,
                               motif="diamonds", underlay=True)
            plans[ws] = plan_embroidery(RECT, cfg)
        for plan in plans.values():
            self.assertTrue(any(s.kind == 2 for s in plan.stitches))  # underlay present
            self.assertTrue(plan.stitches)
        ratio = len(plans[2.0].stitches) / len(plans[1.0].stitches)
        self.assertGreater(ratio, 0.7)
        self.assertLess(ratio, 1.4)
        self.assertAlmostEqual(_mean_len_mm(plans[2.0]), _mean_len_mm(plans[1.0]),
                               delta=0.35 * _mean_len_mm(plans[1.0]))


class PullOverrideTests(unittest.TestCase):
    def _bar(self, size=12):
        state = ApiState()
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
               '<rect x="8" y="6" width="4" height="8" fill="#aa0000"/></svg>')
        data = load_file(state, {"filename": "bar.svg", "file": svg})
        r = data["regions"][0]
        r.update(type="satin_straight", angle=0)
        payload = dict(quality="high", width_mm=size, height_mm=size, density=2,
                       fabric="felt_chevron", format="DST", regions={str(r["id"]): r},
                       thumbnail_frame={"width": state.plan.width, "height": state.plan.height})
        return state, payload

    def _export_measure(self, state, payload):
        import base64
        from io import BytesIO
        from unittest.mock import patch
        from pyembroidery import EmbPattern, STITCH, COMMAND_MASK
        from pyembroidery.DstReader import read
        from src.embroidery import plan_helpers
        from src.web.api import export, plan_data

        actual_comp = []
        grid_config = plan_helpers._grid_config

        def capture(cfg):
            grid, scale, push = grid_config(cfg)
            actual_comp.append((grid.pull_comp * scale.mm_per_px, push))
            return grid, scale, push

        with patch.object(plan_helpers, "_grid_config", side_effect=capture):
            blob = base64.b64decode(export(state, payload)["data"])
        pattern = EmbPattern()
        read(BytesIO(blob), pattern, {})
        decoded = [(int(x), -int(y)) for x, y, c in pattern.stitches if c & COMMAND_MASK == STITCH]
        plan = plan_data(state)
        expected = [(e[3], e[4]) for e in plan["machine_events"] if e[0] in ("stitch", "underlay")]
        self.assertEqual(decoded, expected)
        self.assertGreater(state.last_plan.regions[0].area * state.last_plan.scale.mm_per_px**2, 12)
        self.assertEqual(state.last_plan.scale.mm_per_px, .1)
        rid = plan["regions"][0]["id"]
        interior = [e[3] for e in plan["machine_events"] if e[0] == "stitch" and
                    e[6] == rid and e[8] == "stitch" and not e[9] and abs(e[4]) < 15]
        self.assertTrue(interior)
        return blob, (min(interior), max(interior)), actual_comp[-1], len(decoded)

    def test_explicit_pull_and_reset_actual_dst(self):
        state, base = self._bar()
        default = self._export_measure(state, dict(base, pull_comp=.45))
        zero = self._export_measure(state, dict(base, pull_comp=0, pull_comp_override=True))
        medium = self._export_measure(state, dict(base, pull_comp=.60, pull_comp_override=True))
        reset = self._export_measure(state, dict(base, pull_comp=.60, pull_comp_override=False))
        self.assertEqual(default, reset)
        for result, endpoints, pull in ((default, (-30, 28), .75), (zero, (-22, 20), 0),
                                        (medium, (-28, 26), .60)):
            self.assertEqual(result[1], endpoints)
            self.assertAlmostEqual(result[2][0], pull, places=9)
            self.assertAlmostEqual(result[2][1], .18, places=9)
            self.assertEqual(result[3], 170)
        self.assertNotEqual(default[0], zero[0])
        self.assertNotEqual(zero[0], medium[0])

    def test_manual_pull_validation_and_legacy_behavior(self):
        state, base = self._bar()

        def run(**settings):
            return render_vector_plan(state.plan, dict(base, **settings), state.source_url)

        default = run(pull_comp=.45)
        for flag in (False, None, "true", 1):
            self.assertEqual(default.stitches, run(pull_comp=0, pull_comp_override=flag).stitches)
        for value in (None, "bad", float("nan"), float("inf"), -.1, 1.51):
            with self.subTest(value=value), self.assertRaises(ValueError):
                run(pull_comp=value, pull_comp_override=True)
        with self.assertRaises(ValueError):
            run(pull_comp_override=True)
        base.pop("fabric")
        self.assertEqual(run(pull_comp=0).stitches, run(pull_comp=.6, pull_comp_override=False).stitches)
        self.assertNotEqual(run(pull_comp=0, pull_comp_override=True).stitches, run(pull_comp=0).stitches)

    def test_small_satin_cap_retained(self):
        state, base = self._bar(size=4)
        legacy = render_vector_plan(state.plan, dict(base, pull_comp=.45), state.source_url)
        explicit = render_vector_plan(state.plan, dict(base, pull_comp=.60, pull_comp_override=True),
                                      state.source_url)
        region = legacy.regions[0]
        self.assertLess(region.area * legacy.scale.mm_per_px**2, 12)
        self.assertTrue(legacy.stitches)
        self.assertEqual(legacy.stitches, explicit.stitches)


class PullOverrideUiTests(unittest.TestCase):
    def test_pull_checkbox_and_slider_contract(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("Node unavailable for pull control contract")
        script = r"""
const assert=require('assert'), fs=require('fs'), vm=require('vm');
const source=fs.readFileSync('docs/app.js','utf8');
const fields={pullComp:{value:'.45'},pullOverride:{checked:false},pullValue:{}};
const $=id=>fields[id]||{value:'12'};
let renders=0;
const ctx=vm.createContext({$,S:{regions:[],spools:[]},currentLayer:()=> 'full',
  renderNow(){renders++;return Promise.resolve();}});
for(const [start,end] of [['function requestData()','function machineDataKey('],
                          ['function bindPullControl()','function bind()']]){
  vm.runInContext(source.slice(source.indexOf(start),source.indexOf(end)),ctx);}
ctx.bindPullControl();
assert.equal(fields.pullValue.textContent,'По ткани');
assert.equal(ctx.requestData().pull_comp_override,false);
fields.pullComp.value='0';fields.pullComp.oninput();
assert.equal(ctx.requestData().pull_comp_override,true);
assert.equal(ctx.requestData().pull_comp,0);assert.equal(fields.pullValue.textContent,'0 мм');
fields.pullOverride.checked=false;fields.pullOverride.onchange();
assert.equal(ctx.requestData().pull_comp_override,false);
assert.equal(fields.pullValue.textContent,'По ткани');assert.equal(renders,1);
fields.pullOverride.checked=true;fields.pullOverride.onchange();
assert.equal(ctx.requestData().pull_comp_override,true);
assert.equal(ctx.requestData().pull_comp,0);assert.equal(renders,2);
"""
        subprocess.run([node, "-e", script], cwd=Path(__file__).resolve().parents[1], check=True)


if __name__ == "__main__":
    unittest.main()
