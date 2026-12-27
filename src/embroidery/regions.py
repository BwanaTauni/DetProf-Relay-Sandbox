"""Hybrid vector regions (Shapely) with raster masks derived from the same geometry.

World frame (W49): SVG units == world units == working pixels, origin top-left, +X right,
+Y down. The working grid is the document grid (one cell per world unit times
`work_scale`), so the source map and the vector map share one frame. The vector engine is
the authority for SVG: every fill is built with Shapely under its own fill rule (`nonzero`
by default), a stroke is a paint item of its own, and the raster masks are derived from
that geometry. The PNG path keeps the legacy 4-connected component engine.
"""
from __future__ import annotations
import math
from array import array
from dataclasses import dataclass, replace
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.validation import make_valid
from src.embroidery.svg_io import (FILL_RULE_DEFAULT, FILL_RULE_EVENODD, FILL_RULE_NONZERO,
                                    FIT_MARGIN, Point, RGB, SvgDocument, hole_depths, hole_hosts)
from src.embroidery.regions_geometry import (
    TOL, _PRIMARY_ANG, _TATAMI_ANGLES, _ALT_ANGLES, finite_points, polygons_of, _lines_of,
    _ring_polygon, _parts_of, _pieces, _stroke_line, _scan_rows, fill_mask, _raster_box, _stamp_line,
    _chamfer_pass, chamfer_dist, _pca, _is_concave_c, _pick_tatami_angle, fit_document, _grid_size,
    _rounded_ring, _piece_masks, _pieces_of_shape, _shape_parts, _polygon_from_rings, _flood_component,
    _component_mask, _outline_in_box,
)
LEGACY_MM_PER_PX = 0.145      # W2B: single definition of the compatibility default scale
@dataclass(frozen=True)
class PhysicalScale:
    """W2B scale contract: millimetres <-> working-grid cells for one plan.

    ``provenance`` is ``"assumed"`` when the scale is the legacy compatibility
    default (uncalibrated) and ``"caller"`` when a caller explicitly supplied
    ``mm_per_px``. No physical meaning is invented beyond what the caller gave.
    Conversion boundary: ``cells(mm)`` / ``mm(cells)`` / ``area_cells(mm2)``."""
    mm_per_px: float
    provenance: str = "assumed"
    def __post_init__(self) -> None:
        if not math.isfinite(self.mm_per_px) or self.mm_per_px <= 0:
            raise ValueError(f"mm_per_px must be positive and finite: {self.mm_per_px!r}")
        if self.provenance not in ("assumed", "caller"):
            raise ValueError(f"unknown scale provenance: {self.provenance!r}")
    def cells(self, mm: float) -> float:
        return mm / self.mm_per_px
    def mm(self, cells: float) -> float:
        return cells * self.mm_per_px
    def area_cells(self, mm2: float) -> float:
        return mm2 / self.mm_per_px ** 2
# Legacy classification thresholds, re-expressed in millimetres (values unchanged).
_CLASSIFY_AREA_TATAMI_MM2 = 4200 * LEGACY_MM_PER_PX ** 2
_CLASSIFY_AREA_CONCAVE_MM2 = 600 * LEGACY_MM_PER_PX ** 2
_CLASSIFY_MAXD_CONCAVE_MM = 9.5 * LEGACY_MM_PER_PX
_CLASSIFY_SMALL_AREA_MM2 = 180 * LEGACY_MM_PER_PX ** 2
_CLASSIFY_SMALL_DIM_MM = 24 * LEGACY_MM_PER_PX
_CLASSIFY_CURVED_DIM_MM = 32 * LEGACY_MM_PER_PX
_CLASSIFY_CURVED_FILL_DIM_MM = 40 * LEGACY_MM_PER_PX
_REGION_HAIRLINE_MM = 1.5 * LEGACY_MM_PER_PX
@dataclass(frozen=True)
class Region:
    """One connected visible flat-color region: vector rings plus a raster mask."""
    rid: int; shape_id: int; color_id: int; rgb: RGB
    bbox: tuple[int, int, int, int]        # (x0, y0, x1, y1) in grid cells
    area: int                              # filled grid cells
    mask: bytearray                        # area flags, one byte per cell of the box
    max_dist: float                        # half of the widest band, grid cells
    major_angle: float; minor_std: float
    mode: str                              # satin_straight | satin_curved | tatami
    stitch_angle: float                    # radians along the stitch direction
    is_background: bool = False
    outline: tuple[tuple[Point, ...], ...] = ()   # rings in grid cells (absolute)
    rings: tuple[tuple[Point, ...], ...] = ()     # exterior ring in world units
    holes: tuple[tuple[tuple[Point, ...], ...], ...] = ()   # interior rings, world units
    fill_rule: str = FILL_RULE_DEFAULT; is_stroke: bool = False
    bw: int = 0; bh: int = 0                      # the box size, cached (W55)
    piece_index: int = -1   # W2D: source piece index within shape_id (-1 = legacy/unknown)
    hole_outlines: tuple[tuple[Point, ...], ...] = ()   # W2D: interior rings, grid cells (absolute)
    def __post_init__(self) -> None:
        object.__setattr__(self, "bw", self.bbox[2] - self.bbox[0])
        object.__setattr__(self, "bh", self.bbox[3] - self.bbox[1])
@dataclass(frozen=True)
class SourceShape:
    """W2D: the retained source geometry of one painted SVG shape.

    ``pieces`` are the shape's unoccluded painted pieces in world units:
    fills as ``(exterior, holes)`` ring tuples, strokes as ``(centre_line,)``.
    Visibility is derived from these records plus the enabled-piece set, so
    disabling or editing an upper shape can recompute lower regions instead
    of permanently losing their geometry to the initial occlusion bake."""
    index: int; color_id: int; rgb: RGB
    is_background: bool; is_stroke: bool; stroke_width: float; fill_rule: str
    pieces: tuple
def _classify(mask, area: int, bw: int, bh: int, max_d: float,
              minor_std: float, satin_max_hw: float, scale: PhysicalScale) -> str:
    """The stitch family from the mask geometry.

    ``area``/``bw``/``bh``/``max_d``/``satin_max_hw`` are in grid cells; the
    classification thresholds themselves are physical (mm/mm2) values converted
    through ``scale`` (W2B). Dimensionless ratios (fill, minor/max_d) unchanged."""
    solid = mask if isinstance(mask, np.ndarray) else bytes(mask)
    if max_d > satin_max_hw or area > scale.area_cells(_CLASSIFY_AREA_TATAMI_MM2):
        return "tatami"
    fill = area / max(1, bw * bh)
    if (area > scale.area_cells(_CLASSIFY_AREA_CONCAVE_MM2)
            and max_d > scale.cells(_CLASSIFY_MAXD_CONCAVE_MM)
            and fill < 0.72 and _is_concave_c(solid)):
        return "tatami"        # a concave C/U blob: the fill would fold back on itself
    if (max(bw, bh) <= scale.cells(_CLASSIFY_SMALL_DIM_MM)
            or area <= scale.area_cells(_CLASSIFY_SMALL_AREA_MM2)):
        return "satin_straight"
    if minor_std > max_d * 0.68 and max(bw, bh) > scale.cells(_CLASSIFY_CURVED_DIM_MM):
        return "satin_curved"
    if (fill < 0.48 and max(bw, bh) > scale.cells(_CLASSIFY_CURVED_FILL_DIM_MM)
            and max_d <= satin_max_hw * 0.85):
        return "satin_curved"
    return "satin_straight"
def _region_from_piece(rid: int, shape, piece, bbox, mask: np.ndarray, rings, sx: float,
                       sy: float, satin_max_hw: float, scale: PhysicalScale,
                       piece_index: int = -1, hole_rings: tuple = ()) -> Region:
    """Classify one painted piece and build its region (vector rings plus raster mask)."""
    x0, y0, x1, y1 = bbox
    area = int(mask.sum())
    bw, bh = x1 - x0, y1 - y0
    ys, xs = np.nonzero(mask)
    major, minor = _pca(list(zip(xs.tolist(), ys.tolist())))
    _, max_d = chamfer_dist(bytearray(mask.astype(np.uint8).tobytes()), bw, bh)
    mode = _classify(mask, area, bw, bh, max_d, minor, satin_max_hw, scale)
    if max_d <= scale.cells(_REGION_HAIRLINE_MM): mode = "satin_straight"  # a hairline: a column satin
    angle = major + math.pi * 0.5 if mode[0] == "s" else _PRIMARY_ANG
    holes = () if isinstance(piece, LineString) else tuple(
        (_rounded_ring(r.coords),) for r in _parts_of(piece)[0].interiors)
    cells = (tuple((x + x0, y + y0) for x, y in rings[0]),)
    world = (tuple((round((x + x0) / sx, 4), round((y + y0) / sy, 4)) for x, y in rings[0]),)
    hole_outlines = tuple(tuple((x + x0, y + y0) for x, y in ring) for ring in hole_rings)
    return Region(rid, shape.index, shape.color_id, shape.rgb, bbox, area,
                  bytearray(mask.astype(np.uint8).tobytes()), max_d, major, minor, mode, angle,
                  False, cells, world, holes, shape.fill_rule, shape.is_stroke,
                  piece_index=piece_index, hole_outlines=hole_outlines)
def _paint_order(doc: SvgDocument) -> list:
    """The shapes in paint order: the fabric first, then the artwork in document order."""
    return sorted(doc.shapes, key=lambda s: (not s.is_background, s.index))
def _paint(smap: np.ndarray, cmap: np.ndarray, shape, bbox, mask: np.ndarray) -> None:
    """Paint the cells of one piece into the shape and colour maps."""
    x0, y0, x1, y1 = bbox
    smap[y0:y1, x0:x1][mask] = shape.index; cmap[y0:y1, x0:x1][mask] = shape.color_id
def _collect_core(doc_w: float, doc_h: float, gw: int, gh: int, satin_max_hw: float,
                  min_area: int, scale: PhysicalScale, diag, items,
                  enabled_pieces: set | None = None):
    """Visible regions and colour map from source pieces in paint order (W2D core).

    ``items`` are ``(shape_like, [(piece_index, geometry), ...])`` in paint
    order; occlusion is derived here from the enabled pieces only, so the
    same core serves initial extraction and post-edit recomputation."""
    sx, sy = gw / max(doc_w, 1e-9), gh / max(doc_h, 1e-9)
    smap = np.full((gh, gw), -1, dtype=np.int32)
    cmap = np.full((gh, gw), -1, dtype=np.int64)
    regions, visible, above = [], {}, None
    for shape, pieces in reversed(items):
        if shape.is_background: continue
        parts, hidden = _shape_parts(shape, pieces, above, gw, gh, sx, sy, diag,
                                     enabled_pieces)
        visible[shape.index] = parts
        if hidden is not None:
            above = hidden if above is None else unary_union([above, hidden])
    for shape, pieces in items:
        if shape.is_background:
            for _pi, piece in pieces:      # the fabric: the maps only
                built = _piece_masks(piece, shape, gw, gh, sx, sy, diag)
                if built is not None: _paint(smap, cmap, shape, built[0], built[1])
            continue
        for item, bbox, mask, rings, hole_rings, piece_index in visible.get(shape.index, ()):
            _paint(smap, cmap, shape, bbox, mask)
            region = _region_from_piece(len(regions), shape, item, bbox, mask, rings, sx, sy,
                                        satin_max_hw, scale, piece_index, hole_rings)
            if region.area >= max(1, min_area):
                regions.append(region)
            elif diag is not None:
                diag["regions_below_min_area"] = diag.get("regions_below_min_area", 0) + 1
    return regions, smap, cmap
def _collect(doc: SvgDocument, gw: int, gh: int, satin_max_hw: float, min_area: int,
             scale: PhysicalScale, diag: dict[str, int] | None = None,
             sources_out: list | None = None):
    """The regions and the colour map of a document: every visible piece in paint order.

    When ``sources_out`` is given (W2D), the retained unoccluded source
    pieces are appended to it as ``(doc.width, doc.height, records)``."""
    ordered = _paint_order(doc)
    items, records = [], []
    for shape in ordered:
        pieces = list(enumerate(_pieces_of_shape(shape)))
        items.append((shape, pieces))
        if sources_out is not None:
            records.append(_source_record(shape, pieces))
    result = _collect_core(doc.width, doc.height, gw, gh, satin_max_hw, min_area,
                           scale, diag, items)
    if sources_out is not None:
        sources_out.append((doc.width, doc.height, tuple(records)))
    return result
def _source_record(shape, pieces) -> SourceShape:
    """Serialise one shape's unoccluded pieces to world-unit rings (W2D)."""
    specs = []
    for _pi, piece in pieces:
        if isinstance(piece, LineString):
            specs.append((_rounded_ring(piece.coords),))
        else:
            specs.append((_rounded_ring(piece.exterior.coords),
                          tuple(_rounded_ring(r.coords) for r in piece.interiors)))
    return SourceShape(shape.index, shape.color_id, shape.rgb, shape.is_background,
                       shape.is_stroke, float(shape.stroke_width), shape.fill_rule,
                       tuple(specs))
def _pieces_from_source(record: SourceShape, edited: dict | None = None,
                        diag: dict[str, int] | None = None,
                        applied: dict | None = None):
    """``(piece_index, geometry)`` pairs for one source shape (W2D rebuild).

    ``edited`` maps ``(shape_id, piece_index)`` to replacement world rings:
    fills ``(exterior, holes)``, strokes ``(centre_line,)``. An edit that
    cannot be reconstructed — or whose holes are invalid (W2D.2/F3) — falls
    back to the source piece (counted in ``diag`` as
    ``edited_pieces_fallback``, invalid holes as ``regions_invalid_holes``)
    instead of vanishing silently. When ``applied`` is given it records, per
    edited key, the effective spec actually used (the edit spec when
    accepted, the source spec when fallen back): the authoritative source
    write-back (W2D.2/F2) persists exactly that, never a rejected edit."""
    def _bump(key, n=1):
        if diag is not None: diag[key] = diag.get(key, 0) + n
    out = []
    for pi, spec in enumerate(record.pieces):
        edit = edited.get((record.index, pi)) if edited else None
        key = (record.index, pi)
        if record.is_stroke:
            line = _stroke_line(edit[0]) if edit else _stroke_line(spec[0])
            if line is None and edit:
                _bump("edited_pieces_fallback")
                line = _stroke_line(spec[0])
                if applied is not None: applied[key] = spec
            elif edit and applied is not None:
                applied[key] = edit
            if line is not None:
                out.append((pi, line))
            else:
                _bump("source_pieces_dropped")
        else:
            geoms, invalid = _polygon_from_rings(*(edit if edit else spec))
            if invalid: _bump("regions_invalid_holes", invalid)
            if edit and (invalid or not geoms):
                _bump("edited_pieces_fallback")
                geoms, spec_invalid = _polygon_from_rings(*spec)
                if spec_invalid: _bump("regions_invalid_holes", spec_invalid)
                if applied is not None: applied[key] = spec
            elif edit and applied is not None:
                applied[key] = edit
            if not geoms:
                _bump("source_pieces_dropped")
            out.extend((pi, g) for g in geoms)
    return out
def rebuild_regions(sources, gw: int, gh: int, satin_max_hw: float, min_area: int,
                    scale: PhysicalScale, enabled_pieces: set | None = None,
                    edited_pieces: dict | None = None,
                    diag: dict[str, int] | None = None,
                    applied_out: dict | None = None):
    """Recompute visible regions from retained source pieces (W2D).

    ``sources`` is the ``(doc_w, doc_h, records)`` value captured at
    extraction. ``enabled_pieces`` (``(shape_id, piece_index)`` set) selects
    which pieces render and occlude; ``None`` enables everything.
    ``edited_pieces`` replaces individual pieces' world geometry. Returns
    ``(regions, cmap)`` at the requested grid, deterministically.
    ``applied_out`` (W2D.2/F2), when given, collects the effective spec per
    edited piece key for authoritative source write-back."""
    doc_w, doc_h, records = sources
    items = [(rec, _pieces_from_source(rec, edited_pieces, diag, applied_out))
             for rec in records]
    regions, _smap, cmap = _collect_core(doc_w, doc_h, gw, gh, satin_max_hw, min_area,
                                         scale, diag, items, enabled_pieces)
    return regions, array("b", cmap.ravel().tolist())
def fragmented_piece_keys(regions, sources) -> set[tuple[int, int]]:
    """Piece keys whose visible geometry is only a fragment of the source piece.

    W2D.2/F1: a piece is fragmented when several visible regions share its
    ``(shape_id, piece_index)`` key (occlusion split it), or when the summed
    visible area (fills) / length (strokes) falls materially below the
    source piece — i.e. part of the piece is currently hidden. Edits
    submitted against a fragment thumbnail are ambiguous: installing them
    as the whole piece would silently delete sibling fragments and hidden
    geometry, so callers must reject them. ``piece_index`` identifies a
    source piece, never one post-occlusion fragment."""
    if not sources: return set()
    _doc_w, _doc_h, records = sources
    by_key: dict[tuple[int, int], list] = {}
    for region in regions:
        if region.piece_index >= 0:
            by_key.setdefault((region.shape_id, region.piece_index), []).append(region)
    out: set[tuple[int, int]] = set()
    for record in records:
        for pi, spec in enumerate(record.pieces):
            regs = by_key.get((record.index, pi))
            if not regs: continue
            key = (record.index, pi)
            if len(regs) > 1:
                out.add(key); continue
            try:
                if record.is_stroke:
                    want = LineString(spec[0]).length
                    have = sum(LineString(r.rings[0]).length for r in regs if r.rings)
                else:
                    polys, _invalid = _polygon_from_rings(*spec)
                    if not polys: continue
                    want = sum(p.area for p in polys)
                    have = 0.0
                    for r in regs:
                        if not r.rings: continue
                        poly = Polygon(r.rings[0], [h[0] for h in r.holes if h])
                        if not poly.is_valid: poly = poly.buffer(0)
                        have += sum(p.area for p in polygons_of(poly))
            except Exception:
                out.add(key); continue   # unmeasurable: treat as fragmented (safe)
            if want > 0 and have < want - max(0.002 * want, 1e-6):
                out.add(key)
    return out
def rasterize_document(doc: SvgDocument, work_scale: float = 1.0, min_supersample: int = 0
                       ) -> tuple[int, int, array, array]:
    """The source map of a vector document: every element painted as the parser read it.

    Returns (gw, gh, smap, cmap): the shape index and its palette entry per grid cell,
    -1 = bare canvas, painted in the Z-order of the document."""
    gw, gh = _grid_size(doc, work_scale)
    sx, sy = gw / max(doc.width, 1e-9), gh / max(doc.height, 1e-9)
    smap = np.full((gh, gw), -1, dtype=np.int32)
    cmap = np.full((gh, gw), -1, dtype=np.int64)
    for shape in _paint_order(doc):
        if not shape.polygons: continue
        if shape.is_stroke:
            for line in (_stroke_line(r) for r in shape.polygons):
                box = _raster_box(line, sx, sy, gw, gh) if line is not None else None
                if box is None: continue
                (x0, y0, x1, y1), local = box
                mask = np.zeros((y1 - y0, x1 - x0), dtype=bool)
                _stamp_line(mask, local, max(0.5, 0.5 * float(shape.stroke_width) * sx))
                if not mask.any():
                    dense = np.zeros(((y1 - y0) * 4, (x1 - x0) * 4), dtype=bool)
                    _stamp_line(dense, affinity.scale(local, xfact=4.0, yfact=4.0),
                                max(2.0, 2.0 * float(shape.stroke_width) * sx))
                    mask = dense.reshape(y1 - y0, 4, x1 - x0, 4).any(axis=(1, 3))
                _paint(smap, cmap, shape, (x0, y0, x1, y1), mask)
            continue
        rings = [r for r in shape.polygons if len(finite_points(r)) >= 3]
        pts = [p for r in rings for p in finite_points(r)]
        if not pts: continue
        x0 = max(0, math.floor(min(p[0] for p in pts) * sx))
        y0 = max(0, math.floor(min(p[1] for p in pts) * sy))
        x1 = min(gw, math.ceil(max(p[0] for p in pts) * sx) + 1)
        y1 = min(gh, math.ceil(max(p[1] for p in pts) * sy) + 1)
        if x1 <= x0 or y1 <= y0: continue
        mask = fill_mask(rings, shape.fill_rule, x1 - x0, y1 - y0, scale=(sx, sy),
                         offset=(-x0 / sx, -y0 / sy))
        if not mask.any():
            # W2C: same sub-cell rescue as _piece_masks (source-map consistency).
            dense = fill_mask(rings, shape.fill_rule, (x1 - x0) * 4, (y1 - y0) * 4,
                              scale=(sx * 4, sy * 4), offset=(-x0 / sx, -y0 / sy))
            mask = dense.reshape(y1 - y0, 4, x1 - x0, 4).any(axis=(1, 3))
        _paint(smap, cmap, shape, (x0, y0, x1, y1), mask)
    return gw, gh, array("h", smap.ravel().tolist()), array("b", cmap.ravel().tolist())
def extract_regions(doc: SvgDocument, work_scale: float = 1.0, satin_max_hw: float = 13.5,
                    min_area: int = 4, scale: PhysicalScale | None = None,
                    diag: dict[str, int] | None = None,
                    sources_out: list | None = None,
                    ) -> tuple[int, int, array, list[Region]]:
    """Split a flattened SVG into classified regions ready for stitching.

    ``satin_max_hw`` and ``min_area`` are in grid cells (the planner converts
    physical mm values through ``scale`` at its boundary). ``scale=None`` is the
    documented legacy-compatibility entry point: thresholds then use the legacy
    default scale, exactly as before W2B. ``diag`` (W2C) optionally collects
    raster-stage counters: pieces below the minimum area and empty masks
    recovered by supersampling. ``sources_out`` (W2D) optionally collects the
    retained unoccluded source pieces for later visibility recomputation."""
    gw, gh = _grid_size(doc, work_scale)
    regions, smap, cmap = _collect(doc, gw, gh, satin_max_hw, min_area,
                                   scale or PhysicalScale(LEGACY_MM_PER_PX), diag,
                                   sources_out)
    return gw, gh, array("b", cmap.ravel().tolist()), regions
def point_in_region(region: Region, x: float, y: float) -> bool:
    """Even-odd containment of a point in the rings of a region (grid cells or world units)."""
    rings = region.outline or region.rings
    inside = False
    for ring in rings:
        pts = finite_points(ring)
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                inside = not inside
    return inside
def extract_regions_from_maps(gw: int, gh: int, smap: array, cmap: array, palette: tuple[RGB, ...],
                              satin_max_hw: float = 13.5, min_area: int = 4, shape_outlines=(),
                              background_ids: tuple[int, ...] = (),
                              scale: PhysicalScale | None = None,
                              diag: dict[str, int] | None = None) -> list[Region]:
    """Extract and classify the 4-connected regions from pre-built shape and colour maps.

    ``satin_max_hw``/``min_area`` are in grid cells; ``scale`` carries the physical
    classification thresholds (legacy compatibility default when omitted, as in
    ``extract_regions``). ``diag`` optionally counts components below ``min_area``."""
    scale = scale or PhysicalScale(LEGACY_MM_PER_PX)
    smap_a = np.frombuffer(bytes(smap), dtype=np.int16).reshape(gh, gw) if not isinstance(smap, np.ndarray) else smap
    cmap_a = np.frombuffer(bytes(cmap), dtype=np.int8).reshape(gh, gw) if not isinstance(cmap, np.ndarray) else cmap
    seen, raw, max_area = np.zeros((gh, gw), bool), [], {}
    for y in range(gh):
        for x in np.flatnonzero((smap_a[y] >= 0) & (cmap_a[y] >= 0) & ~seen[y]):
            cells = _flood_component(smap_a, cmap_a, seen, int(x), y)
            if len(cells) < max(1, min_area):
                if diag is not None:
                    diag["regions_below_min_area"] = diag.get("regions_below_min_area", 0) + 1
                continue
            sid, cid = int(smap_a[y, x]), int(cmap_a[y, x])
            bbox, mask = _component_mask(cells)
            major, minor = _pca(cells)
            _, max_d = chamfer_dist(mask, bbox[2] - bbox[0], bbox[3] - bbox[1])
            rings = shape_outlines[sid] if sid < len(shape_outlines) else ()
            raw.append((sid, cid, bbox, mask, len(cells), max_d, major, minor,
                        _outline_in_box(rings, bbox)))
            max_area[cid] = max(max_area.get(cid, 0), len(cells))
    if not raw: return []
    primary = max(max_area, key=lambda c: (sum(palette[c]) > 90, max_area[c]))
    out = []
    for rid, (sid, cid, bb, mask, area, md, maj, ms, outline) in enumerate(raw):
        mode = _classify(mask, area, bb[2] - bb[0], bb[3] - bb[1], md, ms, satin_max_hw, scale)
        angle = maj + math.pi * 0.5 if mode[0] == "s" else _pick_tatami_angle(cid, area, maj, primary, max_area)
        out.append(Region(rid=rid, shape_id=sid, color_id=cid, rgb=palette[cid], bbox=bb,
                          area=area, mask=mask, max_dist=md, major_angle=maj, minor_std=ms,
                          mode=mode, stitch_angle=angle,
                          is_background=sid in background_ids, outline=outline))
    return out
