"""Deterministic object classification table tests."""
import unittest
from src.embroidery.plan_helpers import classify_auto_region
from src.embroidery.regions import Region


def make_region(width, height, area, max_dist, background=False):
    """Build a compact rectangular classifier fixture."""
    return Region(1, 0, 0, (0, 0, 0), (0, 0, width, height), area,
                  bytearray(width * height), max_dist, 0, 0, "tatami", 0,
                  is_background=background)


class AutoDigitizerTests(unittest.TestCase):
    """Cover background, contour, narrow satin, and broad fill classes."""
    def test_mode_table(self):
        cases = ((make_region(20, 20, 400, 1), "bean_outline"),
                 (make_region(8, 80, 640, 5), "satin_straight"),
                 (make_region(100, 100, 9000, 30), "tatami"),
                 (make_region(100, 100, 3000, 6), "satin_curved"),
                 (make_region(20, 20, 400, 10, True), "disabled"))
        for region, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(classify_auto_region(region), expected)


class AutoOverrideTests(unittest.TestCase):
    def _render(self, state, regions):
        from src.web.api import render, plan_data
        payload = {"width_mm": 30, "height_mm": 15, "density": 2,
                   "quality": "high", "digitizer_mode": "auto",
                   "thumbnail_frame": {"width": state.plan.width, "height": state.plan.height},
                   "regions": regions}
        render(state, payload)
        return plan_data(state)

    def _load(self, shapes):
        from src.web.api import ApiState, load_file
        svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">' + shapes + '</svg>'
        state = ApiState()
        result = load_file(state, {"filename": "pin.svg", "file": svg})
        return state, {str(r["id"]): r for r in result["regions"]}

    def _events(self, plan, color):
        rid = next(r["id"] for r in plan["regions"] if r["color"] == color)
        return [s[3:5] + s[7:] for s in plan["machine_events"] if s[0] == "stitch" and s[6] == rid]

    def _mode(self, plan, color):
        return next(r["type"] for r in plan["regions"] if r["color"] == color)

    def test_auto_pin_reset_rebuild_and_neighbor(self):
        state, held = self._load('<rect x="10" y="10" width="36" height="28" fill="#aa0000"/>'
                                 '<rect x="65" y="8" width="20" height="32" fill="#0000aa"/>')
        a = next(r for r in held.values() if r["color"] == "#aa0000")
        a["type"] = "satin_straight"
        base = self._render(state, held)
        self.assertEqual(self._mode(base, "#aa0000"), "tatami")
        a["type_override"] = True
        pinned = self._render(state, held)
        self.assertEqual(self._mode(pinned, "#aa0000"), "satin_straight")
        self.assertNotEqual(base["machine_events"], pinned["machine_events"])
        a["type"] = "tatami"
        self.assertEqual(self._mode(self._render(state, held), "#aa0000"), "tatami")
        x0 = a["bbox"][0]
        a["thumbnail"] = [[[x0 + (x-x0)*.13, y] for x, y in ring] for ring in a["thumbnail"]]
        edited = self._render(state, held)
        self.assertEqual(self._mode(edited, "#aa0000"), "tatami")
        self.assertEqual(edited["machine_events"], self._render(state, held)["machine_events"])
        a["type_override"] = False
        reset = self._render(state, held)
        self.assertEqual(self._mode(reset, "#aa0000"), "satin_straight")
        self.assertNotEqual(edited["machine_events"], reset["machine_events"])
        self.assertTrue(self._events(edited, "#0000aa"))
        self.assertEqual(self._events(edited, "#0000aa"), self._events(reset, "#0000aa"))
        a.update(type_override=True, type="disabled")
        self.assertNotIn("#aa0000", [r["color"] for r in self._render(state, held)["regions"]])

    def test_split_does_not_inherit_pin(self):
        state, held = self._load('<rect x="10" y="10" width="50" height="28" fill="#aa0000"/>'
                                 '<rect x="35" y="5" width="8" height="40" fill="#0000aa"/>')
        reds = [r for r in held.values() if r["color"] == "#aa0000"]
        self.assertEqual(len(reds), 2)
        a = reds[0]
        a.update(type="diamonds", type_override=True)
        pinned = self._render(state, held)
        reds = [r for r in pinned["regions"] if r["color"] == "#aa0000"]
        self.assertEqual(len(reds), 2)
        self.assertTrue(all(r["type"] != "diamonds" for r in reds))
        a["type_override"] = False
        self.assertEqual(pinned["machine_events"], self._render(state, held)["machine_events"])


class AutoOverrideUiTests(unittest.TestCase):
    def test_editor_ambiguous_pin_contract(self):
        """Run actual editor helpers and controls under a small mock DOM, not a browser."""
        import shutil
        import subprocess
        from pathlib import Path
        node = shutil.which("node")
        if not node:
            self.skipTest("Node unavailable for editor contract")
        script = r"""
const assert=require('assert'), fs=require('fs'), vm=require('vm');
const elements={};
function element(){
  const e={style:{},classList:{toggle(){}},append(){},prepend(){},replaceChildren(){},
    add(){},after(){},parentElement:{after(){}}};
  Object.defineProperty(e,'id',{set(id){elements[id]=e;}});
  return e;
}
for(const id of ['material','stitchType','areaList'])elements[id]=element();
const r={id:1,shape_id:2,color:'#aa0000',type:'diamonds',type_override:true};
const s={regions:[r],selected:1}; let renders=0;
const ctx=vm.createContext({S:s,$:id=>elements[id],document:{createElement:element},
  Option:function(){},drawObjectThumb(){},drawOverlay(){},renderNow(){renders++;return Promise.resolve();}});
vm.runInContext(fs.readFileSync('docs/editor.js','utf8'),ctx);
ctx.initFabricPreset(); const mode=elements.digitizerMode, pin=elements.typePin, menu=elements.stitchType;
mode.value='auto';
ctx.syncAutoTypes({regions:[{...r,type:'tatami'},{...r,id:3,type:'satin_straight'}]});ctx.drawAreas();
assert.equal(ctx.displayedType(r),'');assert.equal(menu.disabled,true);assert.equal(menu.value,'');
assert.equal(pin.disabled,false);assert.equal(pin.checked,true);assert.match(pin.title,/не применено/);
assert.equal(ctx.setStitchType(r,'cross'),false);assert.equal(r.type,'diamonds');
assert.match(ctx.regionLabel(r),/Авто · неизвестно/);
pin.checked=false;pin.onchange();assert.equal(r.type_override,false);ctx.drawAreas();
assert.equal(pin.disabled,true);pin.checked=true;pin.onchange();
assert.equal(r.type_override,false);assert.equal(renders,1);
ctx.syncAutoTypes({regions:[{...r,type:'tatami'}]});ctx.drawAreas();
assert.equal(menu.disabled,false);assert.equal(menu.value,'tatami');
pin.checked=true;pin.onchange();assert.equal(r.type,'tatami');assert.equal(r.type_override,true);
mode.value='manual';ctx.syncAutoTypes({regions:[]});ctx.drawAreas();
assert.equal(menu.disabled,false);assert.equal(ctx.setStitchType(r,'cross'),true);
assert.equal(ctx.displayedType(r),'cross');
"""
        subprocess.run([node, "-e", script], cwd=Path(__file__).resolve().parents[1], check=True)


if __name__ == "__main__":
    unittest.main()
