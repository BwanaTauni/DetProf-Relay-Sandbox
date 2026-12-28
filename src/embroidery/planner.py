"""Core digitizer; behavior is guarded by tests/test_core_regression.py."""
from __future__ import annotations
import json, math; from array import array
from dataclasses import asdict, dataclass, replace; from pathlib import Path
from src.embroidery.png_io import read_png_rgba, resize_nn
from src.embroidery.regions import (LEGACY_MM_PER_PX, PhysicalScale, Region,
                                    extract_regions, extract_regions_from_maps)
from src.embroidery.tracer import trace_color_map
from src.embroidery.satin import (KIND_SATIN, KIND_TATAMI, KIND_UNDERLAY, Stitch,
                                  generate_curved_satin, generate_straight_satin)
from src.embroidery.satin_safety import smart_corner_fan
from src.embroidery.svg_io import RGB, load_svg; from src.embroidery.motifs import MOTIFS
from src.embroidery.tatami import (generate_bean_outline, generate_motif_tatami,
                                    generate_satin_dot, generate_tatami, generate_underlay)
class RenderCancelled(RuntimeError):
    """W04: отмена по токену (AbortController на сервере) — частичной записи не будет."""


def _check_cancel(cancel, where: str) -> None:
    if cancel is not None and cancel():
        raise RenderCancelled(where)


@dataclass(frozen=True)
class StitchConfig:
    """Digitization parameters (W2B: physical lengths in millimetres).

    Pitches/widths/thresholds below are physical millimetre values; generators
    receive grid cells converted once at the planner boundary via ``scale``.
    Default values are the legacy cell values at ``LEGACY_MM_PER_PX`` re-expressed
    in mm (physical meaning unchanged). ``color_tol``/``tatami_stagger`` are
    dimensionless. ``min_area`` is in mm2."""
    work_scale: float = 1.0; color_tol: float = 28.0
    satin_max_hw: float = 11.5 * LEGACY_MM_PER_PX
    tatami_pitch: float = 1.22 * LEGACY_MM_PER_PX; tatami_len: float = 9.2 * LEGACY_MM_PER_PX
    tatami_width: float = 1.46 * LEGACY_MM_PER_PX
    tatami_stagger: tuple[float, ...] = (0.0, 0.25, 0.50, 0.75)
    satin_pitch: float = 0.84 * LEGACY_MM_PER_PX; satin_width: float = 1.10 * LEGACY_MM_PER_PX
    pull_comp: float = 0.45 * LEGACY_MM_PER_PX
    underlay: bool = True; underlay_pitch: float = 5.4 * LEGACY_MM_PER_PX
    min_area: float = 4 * LEGACY_MM_PER_PX ** 2
    mm_per_px: float = LEGACY_MM_PER_PX; scale_provenance: str = "assumed"
    material: str = "rayon"; texture: str = "silky"
    motif: str = "none"; motif_pitch: float = 8.0 * LEGACY_MM_PER_PX
    @property
    def scale(self) -> PhysicalScale:
        """The plan's physical scale. An explicitly supplied non-legacy
        ``mm_per_px`` (or ``scale_provenance="caller"``) counts as caller-supplied;
        the legacy default is ``"assumed"`` (uncalibrated compatibility)."""
        prov = ("caller" if self.scale_provenance == "caller"
                or self.mm_per_px != LEGACY_MM_PER_PX else "assumed")
        return PhysicalScale(self.mm_per_px, prov)
@dataclass(frozen=True)
class StitchPlan:
    """Complete resolution-independent embroidery stitch plan.

    ``scale`` (W2B) is carried with the plan: working coordinates are grid cells
    of ``plan.width`` x ``plan.height``; multiply by ``scale.mm_per_px`` for mm.
    Defaults to the legacy assumed scale for plans built without one."""
    width: int; height: int; palette: tuple[RGB, ...]; color_map: array
    regions: tuple[Region, ...]; stitches: tuple[Stitch, ...]; stats: dict[str, object]
    scale: PhysicalScale = PhysicalScale(LEGACY_MM_PER_PX, "assumed")
    sources: tuple = ()   # W2D: (doc_w, doc_h, SourceShape records) in paint order; () for raster plans
def _sewing_order(regions: list[Region]) -> list[Region]:
    """Preserve source paint order and stable component order within shapes."""
    return sorted(regions, key=lambda r: (r.shape_id, r.rid))
def _merge_motif_stitches(stitches: list[Stitch], limit: float | None = None,
                          bean: bool = False,
                          scale: PhysicalScale | None = None) -> list[Stitch]:
    # W2B.1: the merge cap is physical (5.5 legacy cells); without a scale the
    # legacy cell value is kept for direct callers.
    if limit is None:
        limit = scale.cells(5.5 * LEGACY_MM_PER_PX) if scale is not None else 5.5
    if bean: stitches = stitches[::3]
    out = []
    for s in stitches:
        if out:
            p = out[-1]; ax, ay = p.x1-p.x0, p.y1-p.y0; bx, by = s.x1-s.x0, s.y1-s.y0
            la, lb = math.hypot(ax, ay), math.hypot(bx, by)
            linked = math.hypot(p.x1-s.x0, p.y1-s.y0) < 0.01
            turn = -0.25 if bean else 0.25
            smooth = la*lb > 1e-8 and (ax*bx+ay*by)/(la*lb) >= turn
            if linked and smooth and la+lb <= limit:
                out[-1] = Stitch(p.x0,p.y0,s.x1,s.y1,p.color_id,p.kind,p.width,p.region_id)
                continue
        out.append(s)
    if bean:
        return [v for s in out for v in (s, Stitch(s.x1, s.y1, s.x0, s.y0, s.color_id,
                                                   s.kind, s.width, s.region_id), s)]
    return out
def _digitize_region(reg: Region, cfg: StitchConfig) -> list[Stitch]:
    from src.embroidery.plan_helpers import digitize_region
    return digitize_region(reg, cfg)
def _compute_stats(regions: list[Region], stitches: list[Stitch],
                   palette: tuple[RGB, ...], cfg: StitchConfig) -> dict[str, object]:
    by_kind = {KIND_TATAMI: 0, KIND_SATIN: 0, KIND_UNDERLAY: 0}
    by_mode = {"tatami": 0, "satin_straight": 0, "satin_curved": 0}
    by_color = [0] * len(palette)
    total_px, jumps, prev = 0.0, 0, None
    for r in regions: by_mode[r.mode] = by_mode.get(r.mode, 0) + 1
    for s in stitches:
        by_kind[s.kind] += 1; by_color[s.color_id] += 1
        total_px += math.hypot(s.x1-s.x0, s.y1-s.y0)
        jumps += int(prev is not None and (prev.region_id != s.region_id or
                     math.hypot(s.x0-prev.x1, s.y0-prev.y1) > cfg.scale.cells(4.5 * LEGACY_MM_PER_PX)))
        prev = s
    cnt = max(1, len(stitches)); avg = total_px * cfg.mm_per_px / cnt
    return {"regions_total": len(regions), "regions_by_mode": by_mode,
            "stitches_total": len(stitches), "stitches_tatami": by_kind[KIND_TATAMI],
            "stitches_satin": by_kind[KIND_SATIN], "stitches_underlay": by_kind[KIND_UNDERLAY],
            "stitches_by_color": by_color, "jumps": jumps,
            "thread_meters": round(total_px * cfg.mm_per_px / 1000.0, 2),
            "avg_stitch_mm": round(avg, 2), "motif": cfg.motif}
def _build_plan(gw: int, gh: int, palette: tuple[RGB, ...], cmap: array,
                regions: list[Region], conf: StitchConfig, cancel=None,
                diag: dict[str, int] | None = None, sources: tuple = ()) -> StitchPlan:
    valid = MOTIFS + ("bean_outline", "satin_dot")
    if conf.motif != "none" and conf.motif not in valid: raise ValueError(conf.motif)
    if conf.motif != "none": regions = [replace(r, mode=conf.motif) for r in regions]
    ordered = _sewing_order(regions)
    factor = {"silky": 0.78, "plush": 1.65, "heavy": 2.35,
              "macro_relief": 1.45}.get(conf.texture, 1.0)
    stitches, skipped = [], []  # W20: журнал пропусков с кодами причин
    for reg in ordered:
        _check_cancel(cancel, "plan")
        if reg.area <= 0:  # W08: пустой регион пропускается до оцифровки
            skipped.append({"rid": reg.rid, "shape_id": reg.shape_id, "reason": "empty_area"})
            continue
        raw = _digitize_region(reg, conf)
        mm_lens = [math.hypot(s.x1-s.x0, s.y1-s.y0) * conf.mm_per_px for s in raw]
        got = [Stitch(*s[:6], s.width*factor, s.region_id)
               for s, length in zip(raw, mm_lens) if length >= 0.4]
        if raw and len(got) < len(raw) and all(s.kind == KIND_SATIN for s in raw) \
                and sorted(mm_lens)[len(mm_lens) // 2] < 0.4:
            # W2C: the 0.4 mm debris filter must not erase (or bias) a narrow
            # satin column: when the median generated stitch is itself below
            # 0.4 mm the feature is legitimately narrow — the generator already
            # enforced its physical minimum segment length, so its output stands.
            got = [Stitch(*s[:6], s.width*factor, s.region_id) for s in raw]
        if not got:
            skipped.append({"rid": reg.rid, "shape_id": reg.shape_id, "reason": "no_stitches"})
        stitches.extend(got)
    stats = _compute_stats(ordered, stitches, palette, conf)
    if diag: stats.update(diag)   # W2C raster-stage rejection counters
    stats["skipped"], stats["skipped_count"] = skipped, len(skipped)
    return StitchPlan(gw, gh, palette, cmap, tuple(ordered), tuple(stitches), stats,
                      scale=conf.scale, sources=sources)
def machine_stitches(plan: StitchPlan, mm_per_px: float | None = None) -> tuple[Stitch, ...]:
    """Plan stitches split for machine limits; scale defaults to the plan's own."""
    if mm_per_px is None:
        mm_per_px = (plan.scale.mm_per_px if isinstance(getattr(plan, "scale", None), PhysicalScale)
                     else LEGACY_MM_PER_PX)
    out = []
    for st in plan.stitches:
        dx, dy = st.x1 - st.x0, st.y1 - st.y0
        length = math.hypot(dx, dy) * mm_per_px
        pieces = max(1, int(math.ceil(length / 7.5))) if st.kind == KIND_SATIN else 1
        for i in range(pieces):
            a, b = i / pieces, (i + 1) / pieces
            out.append(Stitch(st.x0+dx*a, st.y0+dy*a, st.x0+dx*b, st.y0+dy*b,
                              st.color_id, st.kind, st.width, st.region_id))
    # A fan can join the last underlay midpoint to the second satin bar.
    # Split the fan input only at a proven excursion. Keep every original bar.
    regions = {r.rid: r for r in plan.regions}
    result, start = [], 0
    for i in range(1, len(out)-1):
        if out[i-1].kind != KIND_UNDERLAY or out[i].kind != KIND_SATIN:
            continue
        if _bridge_outside(out[i-1:i+2], regions.get(out[i].region_id), mm_per_px):
            result.extend(smart_corner_fan(tuple(out[start:i]), mm_per_px))
            start = i
    return tuple(result) + smart_corner_fan(tuple(out[start:]), mm_per_px)


def _bridge_outside(triple, region, scale):
    """Test the proposed center chord in grid units, including interior rings."""
    if region is None or len(region.outline) != 1 or any(s.region_id != region.rid for s in triple):
        return False
    from src.embroidery.satin_safety import _mid, _is_corner, _split
    from shapely.geometry import LineString, Polygon
    parts = [piece for s in triple for piece in _split(s, scale)]
    if len(parts) < 3 or not _is_corner(*parts[:3]):
        return False
    chord = LineString([_mid(parts[0]), _mid(parts[2])])
    if len(region.outline[0]) < 3 or chord.length == 0:
        return False
    polygon = Polygon(region.outline[0], region.hole_outlines)
    return polygon.is_valid and not polygon.covers(chord)
def tech_summary(plan: StitchPlan, mm_per_px: float, stitches: int, trims: int,
                 color_changes: int, thread_m: float) -> dict[str, object]:
    """Return operator dimensions, counts, thread use and estimated machine time."""
    minutes = stitches / 850.0
    return {"width_mm": round(plan.width * mm_per_px, 1),
            "height_mm": round(plan.height * mm_per_px, 1), "stitches": stitches,
            "trims": trims, "color_changes": color_changes,
            "thread_m": round(thread_m, 2), "minutes_at_850_spm": round(minutes, 1)}
def plan_embroidery(svg_text: str, cfg: StitchConfig | None = None) -> StitchPlan:
    """Convert raw SVG text into an ordered embroidery StitchPlan."""
    conf = StitchConfig() if cfg is None else cfg
    doc = load_svg(svg_text, color_tol=conf.color_tol)
    diag: dict[str, int] = {}
    sources_out: list = []
    gw, gh, cmap, regions = extract_regions(doc, work_scale=conf.work_scale,
                                            satin_max_hw=conf.scale.cells(conf.satin_max_hw),
                                            min_area=max(1, round(conf.scale.area_cells(conf.min_area))),
                                            scale=conf.scale, diag=diag,
                                            sources_out=sources_out)
    return _build_plan(gw, gh, doc.palette, cmap, regions, conf, diag=diag,
                       sources=sources_out[0] if sources_out else ())
def _nearest(r: float, g: float, b: float, cents: list[tuple[float, float, float]]) -> int:
    return min(range(len(cents)), key=lambda i: (r - cents[i][0]) ** 2
               + (g - cents[i][1]) ** 2 + (b - cents[i][2]) ** 2)
def _median_cut_kmeans(bins: list[tuple[int, float, float, float]], k: int,
                       color_tol: float) -> list[tuple[float, float, float]]:
    if not bins: return []
    boxes = [sorted(bins, key=lambda b: b[1])]
    while len(boxes) < k:
        best_i, best_sc, best_ch = -1, 0.0, 1
        for i, bx in enumerate(boxes):
            if len(bx) < 2:
                continue
            spans = [max(b[c] for b in bx) - min(b[c] for b in bx) for c in (1, 2, 3)]
            ch = 1 + spans.index(max(spans))
            sc = spans[ch - 1] * math.sqrt(sum(b[0] for b in bx))
            if spans[ch - 1] > 10.0 and sc > best_sc:
                best_i, best_sc, best_ch = i, sc, ch
        if best_i < 0:
            break
        bx = sorted(boxes.pop(best_i), key=lambda b: b[best_ch])
        half, acc, mid = sum(b[0] for b in bx) * 0.5, 0, 1
        for j, b in enumerate(bx, 1):
            acc += b[0]
            if acc >= half and j < len(bx): mid = j; break
        boxes.extend((bx[:mid], bx[mid:]))
    cents = [tuple(sum(b[0] * b[i] for b in bx) / w for i in (1, 2, 3))
             for bx in boxes for w in (sum(b[0] for b in bx),)]
    return _refine_palette(bins, cents, color_tol)
def _refine_palette(bins: list[tuple[int, float, float, float]],
                    cents: list[tuple[float, float, float]],
                    color_tol: float) -> list[tuple[float, float, float]]:
    for _ in range(4):
        acc = [[0, 0.0, 0.0, 0.0] for _ in cents]
        for n, r, g, b in bins:
            a = acc[_nearest(r, g, b, cents)]
            a[0] += n; a[1] += n * r; a[2] += n * g; a[3] += n * b
        cents = [(a[1] / a[0], a[2] / a[0], a[3] / a[0]) for a in acc if a[0] > 0]
    total_n, t2, kept = sum(b[0] for b in bins), color_tol * color_tol, []
    weights = [0] * len(cents)
    for n, r, g, b in bins:
        weights[_nearest(r, g, b, cents)] += n
    for ci in sorted(range(len(cents)), key=lambda i: -weights[i]):
        if kept and weights[ci] < total_n * 0.004:
            continue
        c = cents[ci]
        if not any((c[0] - q[0]) ** 2 + (c[1] - q[1]) ** 2 + (c[2] - q[2]) ** 2 <= t2
                   for q in kept):
            kept.append(c)
    return kept if kept else cents[:1]
def _despeckle(cmap: array, gw: int, gh: int) -> None:
    snap = array("b", cmap)
    for y in range(1, gh - 1):
        row = y * gw
        for x in range(1, gw - 1):
            c = snap[row + x]
            if c < 0: continue
            counts: dict[int, int] = {}
            for off in (-gw - 1, -gw, -gw + 1, -1, 1, gw - 1, gw, gw + 1):
                v = snap[row + x + off]
                if v >= 0:
                    counts[v] = counts.get(v, 0) + 1
            if counts:
                top_v, top_n = max(counts.items(), key=lambda kv: kv[1])
                if top_v != c and top_n >= 6:
                    cmap[row + x] = top_v
def quantize_rgba(gw: int, gh: int, rgba: bytearray, max_colors: int = 8,
                  color_tol: float = 28.0, alpha_thresh: int = 128,
                  drop_bg: bool = False) -> tuple[tuple[RGB, ...], array]:
    """Quantize an RGBA raster buffer into a thread palette and color_map."""
    bg = None
    if drop_bg and gw > 1 and gh > 1:
        ids = (0, (gw-1)*4, ((gh-1)*gw)*4, (gw*gh-1)*4)
        corners = [tuple(rgba[i:i+3]) for i in ids if rgba[i+3] >= alpha_thresh]
        bg = corners[0] if corners else None
    hist: dict[int, list[int]] = {}
    t2 = color_tol * color_tol
    for i in range(0, len(rgba), 4):
        if rgba[i + 3] < alpha_thresh: continue
        r, g, b = rgba[i], rgba[i + 1], rgba[i + 2]
        if bg and (r-bg[0])**2+(g-bg[1])**2+(b-bg[2])**2<=t2: continue
        key = ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)
        entry = hist.setdefault(key, [0, 0, 0, 0])
        entry[0] += 1; entry[1] += r; entry[2] += g; entry[3] += b
    bins = [(v[0], v[1] / v[0], v[2] / v[0], v[3] / v[0]) for v in hist.values()]
    cents = _median_cut_kmeans(bins, max(1, min(64, max_colors)), color_tol)
    palette = tuple((round(c[0]), round(c[1]), round(c[2])) for c in cents)
    lut = {k: _nearest(v[1] / v[0], v[2] / v[0], v[3] / v[0], cents) for k, v in hist.items()}
    cmap = array("b", [-1] * (gw * gh))
    for px in range(gw * gh):
        i = px * 4
        if rgba[i + 3] >= alpha_thresh:
            r, g, b = rgba[i], rgba[i + 1], rgba[i + 2]
            if bg is not None and (r-bg[0])**2+(g-bg[1])**2+(b-bg[2])**2 <= t2: continue
            cmap[px] = lut[((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)]
    _despeckle(cmap, gw, gh)
    return palette, cmap
def plan_embroidery_png(path: str | Path, cfg: StitchConfig | None = None, max_colors: int = 8,
                        max_dim: int = 800, drop_bg: bool = False, cancel=None) -> StitchPlan:
    """Load an 8-bit PNG, quantize its thread palette, and build a StitchPlan."""
    conf = StitchConfig() if cfg is None else cfg
    _check_cancel(cancel, "load")
    gw, gh, rgba = read_png_rgba(path)
    if max_dim > 0 and max(gw, gh) > max_dim:
        scale = max_dim / max(gw, gh)
        nw, nh = max(16, round(gw*scale)), max(16, round(gh*scale))
        rgba = resize_nn(gw, gh, rgba, nw, nh); gw, gh = nw, nh
    palette, cmap = quantize_rgba(gw, gh, rgba, max_colors=max_colors,
                                  color_tol=conf.color_tol, drop_bg=drop_bg)
    smap, cmap, outlines = trace_color_map(gw, gh, cmap)
    diag: dict[str, int] = {}
    regions = extract_regions_from_maps(gw, gh, smap, cmap, palette,
        conf.scale.cells(conf.satin_max_hw),
        max(1, round(conf.scale.area_cells(conf.min_area))), outlines, scale=conf.scale,
        diag=diag)
    return _build_plan(gw, gh, palette, cmap, regions, conf, cancel, diag=diag)
def export_plan_json(plan: StitchPlan, path: str | Path,
                     cfg: StitchConfig | None = None) -> None:
    """Write a compact machine-readable stitch plan JSON (UTF-8, LF)."""
    payload = {"width": plan.width, "height": plan.height,
               "palette": [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in plan.palette],
               "config": asdict(cfg) if cfg is not None else {}, "stats": plan.stats,
               "stitches": [[round(s.x0, 2), round(s.y0, 2), round(s.x1, 2), round(s.y1, 2),
                             s.color_id, s.kind, round(s.width, 2)] for s in plan.stitches]}
    out = Path(path); out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, separators=(",", ":"))
        fh.write("\n")
