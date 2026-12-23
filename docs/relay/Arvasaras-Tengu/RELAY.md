# RELAY — транспорт передачи (машинный формат)

## META

- session: `Arvasaras-Tengu`
- branch: `arena/960d24b8-detprof-relay-sandbox`
- base_commit: `d14caa371a62607059033cdaa2f3586a4434eaf8`
- date_utc: `2026-12-17`
- python: `3.11.2` (stdlib only, I-1 compliant)
- seal_id: `C282E1C8 - Sujarento - Kikimora` (untouched; `SEALS.json` unchanged)
- waves_completed: `waves 90–95 (bug-hunt fix batch) + merge wave (main absorbed into branch)`
- push_authorized: `true` (`Одобряю push`; merge explicitly requested: «Please merge the pull request»)
- seals_approved: `false` (no `seal --approve` invoked)
- predecessor: relay session `Moclinamaud-Hurricane` (same branch, waves 1–22); new seal name issued after sandbox rebuild (local git history re-created at `d14caa3`, workspace files preserved as source of truth)
- merge_note: branch and `main` had unrelated histories; merge commit `63bf91a` unions them, keeping branch state for 15 shared files and absorbing 77 main-only files

## FILE_MAP

| Node ID | Path | LOC | Max Func | Max Col | Role |
| :--- | :--- | ---: | ---: | ---: | :--- |
| `emb_svg_io` | `src/embroidery/svg_io.py` | 246 | <=40 | <=100 | SVG paths, nested transforms, hairline/background stroke filter |
| `emb_png_io` | `src/embroidery/png_io.py` | 179 | <=40 | <=100 | Pure-stdlib 8-bit PNG RGBA reader/writer |
| `emb_regions` | `src/embroidery/regions.py` | 245 | <=40 | <=100 | Scanline rasterizer, connected components, distance transform, tatami fills |
| `emb_satin` | `src/embroidery/satin.py` | 228 | <=40 | <=100 | Satin generators; width/pull-comp limits for details < 12 mm² |
| `emb_tatami` | `src/embroidery/tatami.py` | 164 | <=40 | <=100 | Rotated-frame tatami with added edge run before fill |
| `emb_motifs` | `src/embroidery/motifs.py` | 187 | <=40 | <=100 | Motif wrappers, bean outline, satin dots |
| `emb_planner` | `src/embroidery/planner.py` | 237 | <=40 | <=100 | SVG/PNG planner, quantization, machine micro-filter |
| `emb_dst_io` | `src/embroidery/dst_io.py` | 250 | <=40 | <=100 | Tajima DST/PES/EXP export; long-travel split routing |
| `emb_dst_routes` | `src/embroidery/dst_routes.py` | 86 | <=40 | <=100 | Transition routing helpers for DST export |
| `emb_shader` | `src/embroidery/shader.py` | 195 | <=40 | <=100 | Texture-dependent thread profiles and specular |
| `emb_renderer` | `src/embroidery/renderer.py` | 245 | <=40 | <=100 | Height-buffer RGBA rasterizer |
| `emb_cli` | `src/embroidery/cli.py` | 189 | <=40 | <=100 | SVG/PNG CLI, machine-format exports, tech sheet |
| `web_api` | `src/web/api.py` | 224 | <=40 | <=100 | Multipart/JSON API for the studio |
| `web_server` | `src/web/server.py` | 118 | <=40 | <=100 | Threaded stdlib HTTP server on `:8765` |
| `web_svg_replan` | `src/web/svg_replan.py` | 130 | <=40 | <=100 | SVG replan at edited physical size |
| `web_vector_plan` | `src/web/vector_plan.py` | 82 | <=40 | <=100 | Vector plan helpers for the studio |
| `MAP` | `MAP.md` | 40/80 | - | - | Root map; merge absorbed main-only files outside this map |

Total: production embroidery core unchanged by the merge (0 source edits in `src/embroidery/`); merge absorbed main-only files (`src/nodes/site_check.py`, `src/site_rules.py`, `src/web/*` platform files, `supabase/`, `.github/`) which pass G1 limits (max width 88 chars).

## DIFFS

- `63bf91a` «Merge main: keep approved embroidery studio state, absorb main-only files»:
  merge of unrelated histories (`git merge -X ours --allow-unrelated-histories origin/main`).
- Kept (ours): 15 shared files differing between branch tip `18b8db6` and `origin/main` —
  `.clinerules`, `.gitignore`, `HEATMAP.md`, `MAP.md`, `SEALS.json`, `STATUS.md`,
  `demo/MAP.md`, `detprof/reports/*`, `docs/app.js`, `docs/editor.js`, `docs/index.html`,
  `docs/style.css`, `tests/test_core_regression.py` — the user-approved branch state.
- Absorbed (main-only, 77 files): `src/nodes/`, `src/site_rules.py`, `src/web/` platform
  files, `supabase/migrations/`, `.github/workflows/deploy-site.yml`, `docs/CAD_ROADMAP.md`,
  extra `docs/relay/*` sessions, `dist/` build artifacts.
- Branch-only files (48) retained unchanged; all common `.py` files byte-identical to `18b8db6`.

## BENCH

- `G4 ok: site_check/run: мед 0.119ms / бюджет None` (без блокировки), прогон после слияния.
- Regression: `python3 -m unittest tests.test_bug_hunt tests.test_auto_digitizer` — 5 tests OK за 33.96 с, включая аудит всех 8 SVG из `fixtures/showcase_batch/`.

## NEXT_PROMPT

Merge PR #1 (`arena/960d24b8-detprof-relay-sandbox` → `main`) after this bookkeeping commit;
merged `main` keeps the approved embroidery studio state and gains main-only platform files.
Next waves, if any, start from the merged state with a fresh `detprof brief`.

## ATTACH

(none)
