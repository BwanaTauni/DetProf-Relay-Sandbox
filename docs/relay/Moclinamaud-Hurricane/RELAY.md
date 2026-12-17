# RELAY — транспорт передачи (машинный формат)

## META

- session: `Moclinamaud-Hurricane`
- branch: `arena/960d24b8-detprof-relay-sandbox`
- base_commit: `d14caa371a62607059033cdaa2f3586a4434eaf8`
- date_utc: `2026-12-17`
- python: `3.11.2` (stdlib only, I-1 compliant)
- seal_id: `C282E1C8 - Sujarento - Kikimora` (untouched; `SEALS.json` unchanged)
- waves_completed: `22 waves across waves 1..22`; continuation batches waves 8–11, 12–13, 14–16 and 17–22 completed
- push_authorized: `true` (`Одобряю push`)
- seals_approved: `false` (no `seal --approve` invoked)
- input_svg: `/tmp/arena-coding-uploads/Illuminati-Logo.txt` (`762x647`, 69 `<path>`, `M=69 C=1050 Z=69`, 37 raw hex fills -> 2 clustered thread colors)
- input_ref: `/tmp/arena-coding-uploads/Illuminati-Logo-stitch.png` (`2396x2036`, RGBA 8-bit, 4,395,920 bytes)
- note_location: modules live under `src/embroidery/` (namespace package, no `detprof` imports) keeping `src/nodes/` empty without touching `contracts/REGISTRY.json` or `fixtures/`.

## FILE_MAP

| Node ID | Path | LOC | Max Func | Max Col | Role |
| :--- | :--- | ---: | ---: | ---: | :--- |
| `emb_svg_io` | `src/embroidery/svg_io.py` | 246 | <=40 | <=100 | SVG paths, nested transforms, elliptical arcs, Bezier flattener, RGB clustering |
| `emb_png_io` | `src/embroidery/png_io.py` | 179 | <=40 | <=100 | Pure-stdlib 8-bit PNG RGBA reader/writer, composite/crop/hstack/resize |
| `emb_regions` | `src/embroidery/regions.py` | 245 | <=40 | <=100 | Scanline rasterizer, 4-CC, 3-4 Chamfer DT, C-shape `tatami 0°`, `-26°` highlight, `extract_regions_from_maps` |
| `emb_satin` | `src/embroidery/satin.py` | 250 | <=40 | <=100 | Straight/curved satin with short stitches on inner bends |
| `emb_tatami` | `src/embroidery/tatami.py` | 160 | <=40 | <=100 | Rotated-frame tatami, motif wrappers and sparse underlay |
| `emb_motifs` | `src/embroidery/motifs.py` | 164 | <=40 | <=100 | Dense tatami bed with raised motif penetrations, bean outline and satin dots |
| `emb_planner` | `src/embroidery/planner.py` | 250 | <=40 | <=100 | SVG/PNG planner, motif routing, quantization, machine micro-filter and satin Auto-Split |
| `emb_dst_io` | `src/embroidery/dst_io.py` | 250 | <=40 | <=100 | Tajima DST, Brother PES/PEC structure, Melco EXP and reverse reader |
| `emb_shader` | `src/embroidery/shader.py` | 195 | <=40 | <=100 | Texture-dependent thread profiles/specular: silky, plush, heavy, macro relief; matte cotton and tinted metallic |
| `emb_renderer` | `src/embroidery/renderer.py` | 242 | <=40 | <=100 | Fast row-replicated RGBA + `array("H")` height-buffer rasterizer (`z_max` early cull, `bytearray` scalar writes) |
| `emb_cli` | `src/embroidery/cli.py` | 189 | <=40 | <=100 | SVG/PNG CLI, DST/PES/EXP export, metrics and `--tech-sheet` TXT |
| `studio_canvas` | `src/studio/canvas_view.py` | 172 | <=40 | <=100 | Before/After curtain, region click selection, contour/angle overlay, crop box and ruler |
| `studio_app` | `src/studio/app.py` | 228 | <=40 | <=100 | Tk studio with thread-order controls, PNG/DST/PES/EXP exports and operator metrics |
| `studio_layer` | `src/studio/layer_panel.py` | 99 | <=40 | <=100 | Motif modes and per-region stitch type, angle and spacing editor |
| `web_api` | `src/web/api.py` | 158 | <=40 | <=100 | Multipart/JSON load, region render, dimensions/materials/spools and five export formats |
| `web_server` | `src/web/server.py` | 110 | <=40 | <=100 | Threaded stdlib HTTP server, `/api/*` routes and safe `docs/` static serving |
| `MAP` | `MAP.md` | 39/80 | - | - | Updated with all production nodes, exact `loc`, and import links |

Total production code: `3,138` lines across 17 Python files (0 external deps, 0 `detprof` imports in `src/`, every file `<=250` LOC, every function `<=40` LOC, every line `<=100` cols). `launch_studio.bat` is 11 lines; `launch_web.bat` is 8 lines.

## DIFFS

Wave commits (each opened with `python -m detprof brief`, verified with `run` + `relay check`):

1. `df4be4e` — `v3.3 : волна 1 — svg_io и png_io`
2. `caee9d7` — `v3.3 : волна 2 — regions и satin` (fixed `.5` scanline double-counting: 532 -> 69 regions)
3. `c10b68c` — `v3.3 : волна 3 — tatami и planner`
4. `1973c97` — `v3.3 : волна 4 — shader и renderer` (normalized LUTs, twist phase, dielectric specular)
5. `5cc760d` — `v3.3 : волна 5 — satin и cli` (L-corner pruning: `rid=34` missed px `36 -> 0`, CLI v1)
6. `1f0bf9e` — `v3.3 : волна 6 — regions и renderer (C-формы в татами 0°, блик -26°, рендер 2397x2036 за 9.03с)`
   - `regions.py`: `_multi_span`/`_is_concave_c` classifies concave C-shapes (`rid=44`) as `tatami 0.0°` while keeping smooth ovals (`rid=52`, `rid=3`) satin; `_ALT_ANGLES` primary-color exclusion sets `rid=33` & `rid=10` to `tatami -26.0°`; exported `extract_regions_from_maps`.
   - `renderer.py`: row-replicated `_paint_recessed_base`, `_stitch_rows` with hoisted LUT/light unpack, `z_max >= oz` early cull, scalar `bytearray` writes, `render_to_png(..., compress_level=3)`. Median `2397x2036` render+PNG write: `9.03s` (`[9.03, 9.16, 8.80]s`, down from `14.97s`).
7. `fa5d496` — `v3.3 : волна 7.1 — экспорт Tajima DST (dst_io) и загрузка PNG с квантованием палитры (planner)`
   - `dst_io.py`: 512B ASCII header + balanced-ternary 3B encoder/decoder (`±121` in `0.1 mm`, `+Y` up), jump splitting, `0xC3` color change, `0x00 0x00 0xF3` EOF, drift-free integer needle tracking, satin-color stop minimization (`18 -> 2` stops on Illuminati), `inspect_dst`.
   - `planner.py`: 5-bit RGB histogram median-cut + 4-iter weighted k-means + distance/tiny-cluster merge + 3x3 majority despeckle + optional border background removal (`drop_bg`), `quantize_rgba`, `plan_embroidery_png`.
8. Wave 7.2 (HEAD commit right after this file is saved) — `v3.3 : волна 7.2 — cli (автодетект PNG, --dst/--colors/--max-dim/--drop-bg), _draw_stitch <=40L, отчёт`
   - `cli.py`: `.png` suffix & magic-byte auto-detect, `--dst`, `--dst-label`, `--no-min-stops`, `--colors`, `--max-dim`, `--drop-bg`, `--color-tol`, `--mm-per-px`, input validation, DST summary line.
   - `renderer.py`: compacted `_draw_stitch` from `42` to `<=40` lines (zero functions `>40` lines repo-wide in `src/embroidery/`).

9. `59a5259` — `v3.3 : волна 8 SVG transforms and curved satin` — nested transforms and `A/a` arcs; short stitches on tight satin bends; Illuminati regression retained 69 regions.
10. `327bfc9` — `v3.3 : волна 9 thread materials and textures` — added four thread materials and four textures to `RenderConfig`/`StitchConfig`; all 16 combinations checked. Visual sheet: `artifacts/13_materials_matrix.png`.
11. `3a72997` — `v3.3 : волна 10 tkinter comparison canvas` — pure-stdlib canvas with draggable Before/After curtain, Region/Crop Box, 1:1 scale and millimeter ruler.
12. `d439706` — `v3.3 : волна 11 embroidery studio and exports` — Simple/Pro toggle, materials/textures, per-region stitch type/angle/spacing, transparent/fabric PNG and Tajima DST actions.

13. `11a8c38` — `v3.3 : волна 12 DST route safety and trims` — three 0.5 mm tie stitches per region start/end, three-jump TRIM, near same-color running links, `<0.4 mm` filtering, `>10 mm` satin split, operator metrics.
14. `5f70af7` — `v3.3 : волна 13 operator tech sheet output` — studio status panel metrics and CLI `--tech-sheet` UTF-8 `.txt` beside `.dst`.
15. `531cbf0` — `v3.3 : волна 14 embroidery motif generators` — five tatami fills, bean outline and satin dot.
16. `9fa5ab1` — `v3.3 : волна 15 motif planning and shader support` — motif routing through preview/render and DST.
17. `62d517e` — `v3.3 : волна 16 click-to-select motif layers` — canvas selection/overlay and layer motif controls.
18. `423a191` — `v3.3: wave 17 dense motif bed and PES EXP writers` — tatami bed, motif relief and binary exporters.
19. `0216ecd` — `v3.3: wave 17 CLI PES and EXP options` — optional CLI paths for PES/EXP.
20. `2a5c60a` — `v3.3: wave 18 studio thread order and Windows launcher` — spool ordering, machine export buttons and BAT launcher.
21. `1d35985` — `v3.3: wave 17 deepen raised motif relief` — broadened motif penetration relief for the comparison render.
22. `8225863` — `v3.3: wave 19 distinguish thread materials and textures` — material/texture shading matrix.
23. `a026b39` — `v3.3: wave 20 stdlib web API and server` — multipart/JSON routes and static docs server.
24. `087ab6e` — `v3.3: wave 21 dark web embroidery studio layout` — responsive browser controls.
25. `5c37da6` — exposed region bounds for browser-canvas selection.
26. `6493f00` — `v3.3: wave 22 browser client and one-click web launcher`.
27. `10d174f` — lazy render before direct PNG/TXT export after API load.

Sibling relay folders untouched: `docs/relay/Amamake-Legion/` unchanged.

## BENCH

### Waves 12–13 machine route and operator sheet
- Illuminati route: 29,993 source-plan stitches -> 29,522 safe route segments before DST transition connectors/ties; minimum kept stitch `>=0.4 mm`, satin maximum `<=10.0 mm`.
- Regenerated `artifacts/illuminati.dst`: `126,431 B`, `41,972` header records; decoded counts `36,604` stitch, `5,366` jump, `2` color records; `66` verified consecutive zero-delta triple-jump trims; EOF present.
- Operator sheet `artifacts/illuminati.txt`: `110.5 x 93.8 mm`, `36,604` stitches, `66` trims, `2` color changes, `45.43 m`, `43.1 min @ 850 stitches/min`; LF-only UTF-8.
- CLI test with `--tech-sheet`: PASS; adjacent `.txt` created and metrics printed. `detprof run`: YELLOW, 0 violations; `detprof relay check`: GREEN.

### Waves 8–11 checks
- SVG transforms (`translate`, `scale`, `rotate` about origin/center, `matrix`, nested groups) and `A/a` elliptical arcs: `PASS`; hidden definitions and display-none groups skipped.
- Tight U-bend satin: `147` curved-satin stitches, with short inner-radius spans starting at `8.0 px`; Illuminati remains `69` regions and `29,993` stitches.
- Material/texture matrix: all `4 x 4 = 16` shader configuration pairs rendered; `13_materials_matrix.png` is the visual comparison sheet.
- Disk output: transparent PNG, fabric-background PNG, and Tajima DST exported; PNG rereads and `inspect_dst` EOF/record-size checks: `PASS`.
- Desktop launch attempt `python -m src.studio.app`: blocked by environment (`ModuleNotFoundError: tkinter`, Python 3.11.2); no Xvfb/X server available. Tkinter window cannot be visually launched or captured in this sandbox. Studio modules compile and satisfy line/function/column limits.

### End-to-end CLI — SVG -> PNG + DST + JSON (`--quality fine --padding 2`)
```
Input:    /tmp/arena-coding-uploads/Illuminati-Logo.txt [SVG] (762x647 px)
Palette:  #6f9a5d, #060805
Regions:  69 {'tatami': 11, 'satin_straight': 55, 'satin_curved': 3}
Stitches: 29993 (tatami=23961, satin=2288, underlay=3744)
Thread:   37.46 m | avg=1.25 mm | jumps=9548
Output:   docs/relay/Moclinamaud-Hurricane/artifacts/02_render_rgba.png (2397x2036 px, scale=3.14)
DST:      docs/relay/Moclinamaud-Hurricane/artifacts/illuminati.dst (139409 B, 46298 rec, 41088 st, 5208 jmp, 2 stops, 110.4x93.8 mm)
Plan:     docs/relay/Moclinamaud-Hurricane/artifacts/stitch_plan.json
Timing:   plan=1.23s | render=8.66s | dst=0.12s | total=10.01s
```

### End-to-end CLI — PNG -> PNG + DST (`01_source_flat.png`, `--quality draft`)
```
Input:    docs/relay/Moclinamaud-Hurricane/artifacts/01_source_flat.png [PNG] (762x647 px)
Palette:  #709a5d, #060805
Regions:  69 {'tatami': 11, 'satin_straight': 55, 'satin_curved': 3}
Stitches: 29978 (tatami=23950, satin=2285, underlay=3743)
Thread:   37.46 m | avg=1.25 mm | jumps=9540
DST:      /tmp/from_png.dst (139328 B, 46271 rec, 41061 st, 5208 jmp, 2 stops, 110.4x93.8 mm)
Timing:   plan=1.69s | render=3.32s | dst=0.12s | total=5.13s
```

### End-to-end CLI — Noisy 3-color opaque PNG (`--scale 2.0 --colors 6 --max-dim 280 --drop-bg`)
```
Palette:  #1b3d93, #c22832, #eac02c (collapsed +/-3 noise + stripped off-white bg)
Regions:  3 {'tatami': 3, 'satin_straight': 0, 'satin_curved': 0}
Stitches: 2752 (tatami=2388, satin=0, underlay=364) | 3.49 m | 0.61s total
```

### Reference vs Output RGB Percentiles (sampled stride=32 px / 128 B, alpha>200)
- Green REF (`n=35989`): `avg=[119.6, 157.3, 103.3]`, `p50=154`, `p95=217`
- Green OUR (`n=38771`): `avg=[106.3, 144.6, 90.2]`, `p50=144`, `p95=217`
- Black REF (`n=36497`): `avg=[30.5, 31.0, 30.1]`, `p50=24`, `p95=67`
- Black OUR (`n=37913`): `avg=[27.8, 29.3, 26.8]`, `p50=25`, `p95=58`
- Foreground silhouette IoU (`alpha>64`, step 2): `0.9838`

### Functional, Roundtrip & Gate Checks
- DST balanced-ternary exhaustive `243 x 243 x 3 = 177,147` records + spec vectors `(1,1)->0x810003`, `(-1,-1)->0x420003`, `EOF->0x0000F3`, out-of-range `ValueError`: `PASS`
- DST `illuminati.dst` full roundtrip via `inspect_dst`: `eof=True`, `ST=46298 == 41088+5208+2`, `CO=2`, `bounds=(-553, 551, -468, 470)`, `end=(-51, -460) == (AX, AY)`, `bytes=139409 == 512 + 46299*3` (`0.0 mm` drift): `PASS`
- DST `minimize_stops=False` (`18` stops) vs `True` (`2` stops): `PASS`
- Empty transparent PNG & empty DST (`515 B`, `eof=True`): `PASS`
- CLI `--help` + 6 negative flag tests (`--colors 0/65`, `--max-dim 0`, `--mm-per-px -1`, `--scale -1`, `--bg bogus`): `PASS`
- `detprof run` after wave 22: G1 0 violations (14 existing advisories), G2 0 violations (1 advisory); baseline YELLOW.
- `detprof relay check` after waves 19–22: GREEN.
- 16 material/texture renders produced 16 distinct RGBA buffers; refreshed matrix: `artifacts/13_materials_matrix.png`.
- Web API: multipart SVG load, JSON render/size/material/angle/spool options and all five exports `PASS`; static docs and JS syntax checked.
- PES remains structurally checked only (`#PES0001` plus PEC signature); Brother interoperability is unverified.
- Source and web-asset LOC/column limits `PASS`; desktop GUI and Windows launchers not tested on target OS.

## NEXT_PROMPT

```text
Волны 8–13 завершены и закоммичены. Проверьте графическую студию на системе с tkinter; текущая среда лишена Tk/X-сервера.
```


```text
Продолжить работу в ветке arena/960d24b8-detprof-relay-sandbox (сессия docs/relay/Moclinamaud-Hurricane/, DetProf v3.3, stdlib only, <=2 файлов/волна, brief -> run -> relay check -> commit).
Все цели волн 1–7.2 выполнены (SVG + PNG с квантованием, 3D-рендер 2397x2036 за 8.66с, Tajima DST с проверкой обратного чтения).
Опциональные улучшения для волны 8:
1. Поддержка SVG-атрибута `transform` и эллиптических дуг `A/a` в `src/embroidery/svg_io.py`.
2. Укороченные стежки (short stitches) на внутренних радиусах крутых изгибов сатина в `src/embroidery/satin.py`.
3. Дополнительный экспорт Brother PES / Melco EXP или цветовая таблица `.EDR`/`.INF` рядом с `.DST`.
```

## ATTACH

- [ATTACH: artifacts/01_source_flat.png]
- [ATTACH: artifacts/02_render_rgba.png]
- [ATTACH: artifacts/03_render_black.png]
- [ATTACH: artifacts/04_compare_full.png]
- [ATTACH: artifacts/05_cmp_apex.png]
- [ATTACH: artifacts/06_cmp_oval.png]
- [ATTACH: artifacts/07_cmp_eye.png]
- [ATTACH: artifacts/08_evolution_apex.png]
- [ATTACH: artifacts/09_synthetic_test.png]
- [ATTACH: artifacts/10_dst_verify.png]
- [ATTACH: artifacts/11_png_input_roundtrip.png]
- [ATTACH: artifacts/12_png_badge_dropbg.png]
- [ATTACH: artifacts/13_materials_matrix.png] (updated waves 19)
- [ATTACH: artifacts/14_art_motifs.png]
- [ATTACH: artifacts/illuminati.dst]
- [ATTACH: artifacts/illuminati.txt]
- [ATTACH: artifacts/stitch_plan.json]
