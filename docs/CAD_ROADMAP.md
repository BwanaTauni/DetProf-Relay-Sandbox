# CAD digitizing engineering audit and wave roadmap

**Scope:** read-only audit of `src/embroidery/`, web integration, and current tests.
**Baseline:** branch `arena/960d24b8-detprof-relay-sandbox`, commit `10b743a`.
**Status:** no embroidery-core source was changed for this audit.

> This is an implementation-gap audit against the professional workflow categories
> named by the team (Wilcom EmbroideryStudio / Hatch and Tajima DG/ML by Pulse).
> It is not a compatibility claim, certification, or statement of proprietary
> vendor internals. The numeric targets below are project acceptance targets, not
> vendor specifications. The reviewed Owl files `1000015502`–`1000015506` are not
> present in this checkout; findings are from source inspection and existing tests.

## Executive assessment

The engine already has raster/vector segmentation, automatic satin/tatami
classification, straight and curved satin, one perpendicular tatami underlay,
limited travel-stitch routing, DST tie stitches, and a machine-export filter.
These are useful foundations, but the design is primarily geometry-driven and
uses pixel-space parameters. It is not yet a complete production digitizing
workflow with material-aware preparation, robust object routing, or operator
control of stitch entry and exit.

Important observed limits:

- Web digitizing sets `underlay=False` in both load and edited-plan paths.
- DST ordering groups fill before satin and sorts satin by color/region; it does
  not globally choose nearest entry/exit endpoints.
- `machine_stitches()` filters segments shorter than 0.4 mm and splits satin at
  10 mm, but these rules are export-side and not a complete corner safety system.
- Pull compensation is one scalar applied in working-pixel coordinates. The web
  control is labelled in mm, so the physical-unit conversion needs explicit tests.
- The source classifier chooses stitch families from mask geometry; text, border,
  and semantic object recognition are not implemented.
- Several core files are already at the line ceiling: `dst_io.py` 250,
  `satin.py` 250, `regions.py` 249; `planner.py` is 237. New logic must be
  extracted before these files grow. `docs/app.js` is also 250 lines.

## Eight standards: current state, gap, wave, acceptance

### 1. Routing, closest-point connections, and travel runs

- **Current:** `dst_io._order_for_dst()` batches non-satin before satin and sorts
  satin by color/region. `_route_start()` sews a short same-color boundary move
  (at most 30 DST units) and otherwise jumps; region boundaries can trim.
- **Gap:** no nearest-neighbor route search, endpoint reversal, global route cost,
  or explicit safe hidden travel-run planner. Route ordering can create avoidable
  jumps/trims; stitch source order is not considered as a route cost.
- **Wave:** 74–75. **Files:** W74 `src/embroidery/dst_io.py`,
  `src/embroidery/dst_routes.py`; W75 `tests/test_dst_routes.py`,
  `tests/test_dst_io.py`.
- **Acceptance:** deterministic route fixtures reduce jumps versus input order;
  same-color travel stays inside allowed filled geometry; forbidden cross-object
  travel is encoded as jump/trim; decoded DST endpoints, bounds, and EOV agree.

### 2. Underlay system

- **Current:** `tatami.generate_underlay()` skips regions below 450 px and creates
  one sparse perpendicular tatami pass. Motif fills reuse it. Core config has a
  global enable flag; web paths explicitly disable underlay.
- **Gap:** no `Center Run`, `Edge Run`, satin zig-zag, or 90-degree lattice
  selection; no width/material thresholds or underlay inset/coverage policy.
- **Wave:** 76. **Files:** `src/embroidery/tatami.py`,
  `tests/test_underlay_methods.py`.
- **Acceptance:** table-driven narrow/medium/wide regions choose the documented
  underlay family; center/edge paths remain within masks; lattice is orthogonal
  to top fill; tiny objects avoid excessive underlay; web and CLI defaults tested.

### 3. Pull/push compensation and fabric presets

- **Current:** one `pull_comp` scalar expands fill span endpoints. Curved satin
  has `_shorten_inner()` for selected inner turns. `texture` changes render width;
  it is not a fabric-tension model. No fabric preset table exists.
- **Gap:** no anisotropic cross-stitch expansion plus along-stitch shortening,
  no presets for felt/chevron, cotton/twill, or knit/fleece, and pixel/mm behavior
  is not locked down between SVG scale, web settings, and machine export.
- **Wave:** 77–79. **Files:** W77 `src/embroidery/plan_helpers.py`,
  `src/embroidery/planner.py`; W78 `docs/app.js`, `docs/editor.js`;
  W79 `tests/test_fabric_comp.py`, `tests/test_fabric_ui.py`.
- **Acceptance:** named presets are deterministic and user-selectable; a fixed
  physical design keeps compensation in mm across resolutions; compensation
  expands across stitch direction and applies bounded shortening along it; tests
  cover satin, tatami, and all three requested fabric families.

### 4. Tie-in/tie-off and trim safety

- **Current:** DST `_tie()` emits a fixed three-stitch lock. `_encode_body()` ties
  region ends; `_route_start()` adds a tie at a new region and emits a triple-jump
  trim at selected boundaries. `_tie_end()` is currently a no-op coordinate step.
- **Gap:** tie geometry is not configurable or shaped to stitch direction/material;
  tie policy is coupled to region boundaries, not represented as explicit
  start/end events, and trim preconditions/accounting need focused validation.
- **Wave:** 80. **Files:** `src/embroidery/dst_routes.py`,
  `tests/test_tie_sequence.py`.
- **Acceptance:** decoded DST has tie-in after a trim/color stop and tie-off before
  every trim/end; lock stitches stay within the selected region and machine move
  limits; counts and thread length include locks exactly once.

### 5. Short-stitch safety and radial relief

- **Current:** `machine_stitches()` discards moves under 0.4 mm before machine
  export. `generate_satin_dot()` emits center-to-edge radial spokes.
- **Gap:** filtering is not angle/curvature-aware and render plans can still show
  stitches that machine export removes. Radial spokes converge at one center,
  concentrating penetrations and risking a bird's nest.
- **Wave:** 81–82. **Files:** W81 `src/embroidery/planner.py`,
  `src/embroidery/motifs.py`; W82 `tests/test_machine_stitch_safety.py`,
  `tests/test_radial_relief.py`.
- **Acceptance:** no exported non-lock stitch is below 0.4 mm; corners retain
  silhouette without duplicate penetrations; a radial relief ring removes the
  central stitch pile while keeping coverage and bounded stitch count; preview
  and DST use the same filtered machine-stitch stream.

### 6. Smart corners and satin splitting

- **Current:** curved satin builds medial-axis chains and `_shorten_inner()` may
  shorten one side at tight turns. `machine_stitches()` splits satin at 10 mm;
  web `_split_stitch()` uses the same 10 mm limit.
- **Gap:** no explicit corner classes, miter/turn policy, or stitch-width-aware
  split. The split target is 10 mm, not the requested 7.5 mm, and one path can
  still produce dense sharp-corner penetrations.
- **Wave:** 83–84. **Files:** W83 `src/embroidery/satin.py`,
  `src/embroidery/satin_safety.py`; W84 `tests/test_satin_safety.py`.
- **Acceptance:** satin spans over 7.5 mm split into valid segments; corner test
  masks preserve outline and avoid overlap/spikes; degenerate masks fall back
  safely; source modules stay at or below 250 lines by extracting helpers.

### 7. Manual entry/exit handles

- **Current:** web region payloads expose ID, color, type, angle, bbox, enable,
  and polygon thumbnail. The editor supports selection, contour vertices, and an
  angle handle, but no thread entry/exit coordinates.
- **Gap:** operators cannot place, move, serialize, or validate region start/end
  points; replanning may change route starts without an editable anchor.
- **Wave:** 85–86. **Files:** W85 `src/web/api.py`, `docs/editor.js`;
  W86 `tests/test_entry_exit_api.py`, `tests/test_entry_exit_ui.py`.
- **Acceptance:** entry and exit survive load/render/replan/export, remain inside
  region bounds, and visibly map to DST route starts/ends; invalid points reject
  cleanly and absent points preserve automatic routing.

### 8. Smart auto-digitizer classification

- **Current:** `_classify()` uses area, max distance, fill ratio, concavity, and
  PCA spread to choose tatami, straight satin, or curved satin. SVG parsing
  retains fill geometry; background detection is a canvas-corner heuristic.
- **Gap:** no text/lettering detection, border/cante recognition, large-fill
  semantic rule, or robust background role. Geometry-only classification can
  confuse narrow fill, small lettering, and outline objects.
- **Wave:** 87–88. **Files:** W87 `src/embroidery/auto_digitizer.py`,
  `src/embroidery/planner.py`; W88 `tests/test_auto_digitizer.py`,
  `tests/test_auto_digitizer_cases.py`.
- **Acceptance:** labeled SVG fixtures classify text, border, broad fill, and
  background deterministically; unsupported/ambiguous geometry falls back to
  existing modes; manual overrides always win; no classifier path drops visible
  components silently.

## Wave execution contract

- Wave order: 74–88 as mapped above; finish and validate each before the next.
- Every wave starts with a fresh `python3 -m detprof brief` and ends with
  `python3 -m detprof run`, `python3 -m detprof relay check`, then a commit.
- No wave edits more than two listed files; generated/helper files stay at
  250 lines max, functions at 40 lines max, and lines at 100 columns max.
- Use stdlib-only fixtures/tests. Verify DST by decoding records, including trim,
  jump, tie, bounds, and EOV—not just by checking file existence.
- This document is a proposal only. Do not start Wave 74 until the team approves
  the roadmap; review machine-format limits and fabric calibration before coding.
