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
TOL = 1e-9                    # world units: the collapse threshold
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
_PRIMARY_ANG = math.radians(-52.0)
_TATAMI_ANGLES = tuple(math.radians(d) for d in (-52.0, -26.0, 0.0, 28.0, 56.0))
_ALT_ANGLES = tuple(a for a in _TATAMI_ANGLES if abs(a - _PRIMARY_ANG) > 0.2)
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
def finite_points(ring) -> list[Point]:
    """The finite points of a ring; the repeated closing vertex is dropped."""
    clean = [(float(p[0]), float(p[1])) for p in ring
             if math.isfinite(p[0]) and math.isfinite(p[1])]
    if len(clean) > 1 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < TOL:
        clean = clean[:-1]
    return clean
def polygons_of(geom) -> list[Polygon]:
    """All polygons with area inside any Shapely geometry (input or Boolean result)."""
    if geom is None or geom.is_empty: return []
    if isinstance(geom, Polygon): return [geom] if geom.area > TOL else []
    return [p for g in getattr(geom, "geoms", ()) for p in polygons_of(g)]
def _lines_of(geom) -> list[LineString]:
    """The non-empty linear parts (stroke centre lines) inside any Shapely geometry."""
    if geom is None or geom.is_empty: return []
    if isinstance(geom, LineString): return [geom] if geom.length > TOL else []
    return [ln for g in getattr(geom, "geoms", ()) for ln in _lines_of(g)]
def _ring_polygon(ring) -> Polygon | None:
    """One simple polygon from one ring; a self-crossing outline is repaired, never raised."""
    out = []
    for p in finite_points(ring):
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > TOL: out.append(p)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= TOL: out.pop()
    if len(out) < 3: return None
    if abs(0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, out[1:] + out[:1]))) <= TOL:
        return None
    poly = Polygon(out)
    if poly.is_valid: return poly if poly.area > TOL else None
    geom = poly.buffer(0)
    if not geom.is_valid: geom = make_valid(geom)
    parts = [orient(p, 1.0) for p in polygons_of(geom)]
    if not parts: return None
    fixed = parts[0] if len(parts) == 1 else unary_union(parts)
    if not (isinstance(fixed, Polygon) and fixed.is_valid and fixed.area > TOL): return None
    return fixed
def _parts_of(geom) -> list[Polygon]:
    """The connected polygons of a geometry, largest first, with normalised orientation."""
    return [orient(p, 1.0) for p in sorted(polygons_of(geom), key=lambda p: (-p.area, p.bounds))]
def _pieces(rings, rule: str) -> list[Polygon]:
    """The paint of the rings of one element under `rule`, one polygon per painted piece.

    `evenodd`: a ring at an even nesting level is solid, the ring below it is a hole.
    `nonzero` (the SVG default): the fill is the area with a non-zero winding number."""
    pairs = [(r, p) for r in rings if (p := _ring_polygon(r)) is not None]
    if not pairs: return []
    polys = [p for _, p in pairs]
    hosts = hole_hosts([r for r, _ in pairs]) if len(pairs) > 1 else [-1] * len(pairs)
    depth = hole_depths(hosts)
    chain = [0.0] * len(polys)          # the winding sum along the chain of hosts
    for i in sorted(range(len(polys)), key=depth.__getitem__):
        sign = 1.0 if polys[i].exterior.is_ccw else -1.0
        chain[i] = (chain[hosts[i]] if hosts[i] >= 0 else 0.0) + sign
    evenodd = rule == FILL_RULE_EVENODD
    children: dict[int, list[int]] = {i: [] for i in range(len(polys))}
    for i, host in enumerate(hosts):
        if host >= 0: children[host].append(i)
    solid = [(depth[i] % 2 == 0) if evenodd else (chain[i] != 0) for i in range(len(polys))]
    out: list[Polygon] = []
    for i, poly in enumerate(polys):
        if not solid[i] or (hosts[i] >= 0 and solid[hosts[i]]):
            continue            # a solid child is already inside its solid ancestor's piece
        holes = []
        stack = list(children[i])
        while stack:
            j = stack.pop()
            if not solid[j]:
                holes.append(polys[j])
            stack.extend(children[j])
        out.extend(_parts_of(poly.difference(unary_union(holes)) if holes else poly))
    return out
def _stroke_line(ring) -> LineString | None:
    """The centre line of a stroke ring (None when it has no length)."""
    pts = finite_points(ring)
    if len(pts) < 2: return None
    line = LineString(pts)
    return line if line.is_valid and line.length > TOL else None
def _scan_rows(rings, count: int) -> list[list[tuple[float, int]]]:
    """Per scanline row: the crossing x positions and the winding delta of every ring."""
    rows: list[list[tuple[float, int]]] = [[] for _ in range(count)]
    for ring in rings:
        pts = finite_points(ring)
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            if y0 == y1: continue
            w = 1 if y1 > y0 else -1
            if y0 > y1: x0, y0, x1, y1 = x1, y1, x0, y0
            for y in range(max(0, math.ceil(y0 - 0.5)), min(count, math.ceil(y1 - 0.5))):
                rows[y].append((x0 + (y + 0.5 - y0) * (x1 - x0) / (y1 - y0), w))
    return rows
def fill_mask(rings, rule: str, w: int, h: int, scale=1.0,
              offset: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    """The (h, w) boolean mask of rings in cell space.

    Cell (x, y) samples the world point ((x + 0.5) / sx, (y + 0.5) / sy)."""

    sx, sy = scale if isinstance(scale, tuple) else (scale, scale)
    ox, oy = offset
    scaled = [[((x + ox) * sx, (y + oy) * sy) for x, y in ring] for ring in rings]
    out = np.zeros((h, w), dtype=bool)
    winding = rule != FILL_RULE_EVENODD
    for y, hits in enumerate(_scan_rows(scaled, h)):
        if len(hits) < 2: continue
        hits.sort(key=lambda e: e[0])
        xs = np.array([e[0] for e in hits])
        acc = np.cumsum(np.array([e[1] for e in hits]))
        spans = (acc[:-1] != 0) if winding else (np.arange(1, acc.size) % 2 == 1)
        left = np.ceil(xs - 0.5).astype(np.int64)
        edges = np.flatnonzero(np.diff(np.concatenate(([0], spans.astype(np.int8), [0]))))
        for xa, xb in zip(left[edges[0::2]], left[edges[1::2]]):
            xa, xb = max(0, int(xa)), min(w, int(xb))
            if xb > xa: out[y, xa:xb] = True
    return out
def _raster_box(geom, sx: float, sy: float, gw: int, gh: int):
    """The clamped integer cell box and the geometry moved into box-local cell coordinates."""
    bx0, by0, bx1, by1 = geom.bounds
    pad = 1 if isinstance(geom, LineString) else 0   # a horizontal line has no height
    x0, y0 = max(0, math.floor(bx0 * sx) - pad), max(0, math.floor(by0 * sy) - pad)
    x1, y1 = min(gw, math.ceil(bx1 * sx) + pad), min(gh, math.ceil(by1 * sy) + pad)
    if x1 <= x0 or y1 <= y0: return None
    return (x0, y0, x1, y1), affinity.affine_transform(geom, (sx, 0.0, 0.0, sy, -x0, -y0))
def _stamp_line(mask: np.ndarray, line, pen: float) -> None:
    """Draw a centre line on the mask: every cell within `pen` cells of the line is painted."""
    ys, xs = np.nonzero(~mask)
    reach = max(0.5, float(pen))
    pts = np.asarray(line.coords, dtype=np.float64)
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        dx, dy = bx - ax, by - ay
        span = dx * dx + dy * dy
        t = np.clip(((xs + 0.5 - ax) * dx + (ys + 0.5 - ay) * dy) / span, 0.0, 1.0) if span > 0 else 0.0
        mask[ys, xs] |= (xs + 0.5 - ax - t * dx) ** 2 + (ys + 0.5 - ay - t * dy) ** 2 <= reach * reach
def _chamfer_pass(dist: array, bw: int, bh: int, rev: bool) -> int:
    """One 3-4 chamfer sweep (forward or reverse) in place; returns the peak in thirds."""
    ys, xs = (range(bh - 1, -1, -1), range(bw - 1, -1, -1)) if rev else (range(bh), range(bw))
    dx, dy, peak = (1, bw, 0) if rev else (-1, -bw, 0)
    for y in ys:
        row, has_y = y * bw, (y + 1 < bh if rev else y > 0)
        for x in xs:
            cur = dist[row + x]
            if not cur: continue
            if not rev and (x == 0 or y == 0 or x == bw - 1 or y == bh - 1):
                cur = 3                        # the canvas border counts as outside the region
            hl, hr = (x + 1 < bw if rev else x > 0), (x > 0 if rev else x + 1 < bw)
            if hl and dist[row + x + dx] + 3 < cur: cur = dist[row + x + dx] + 3
            if has_y:
                nb = row + dy + x
                if dist[nb] + 3 < cur: cur = dist[nb] + 3
                if hl and dist[nb + dx] + 4 < cur: cur = dist[nb + dx] + 4
                if hr and dist[nb - dx] + 4 < cur: cur = dist[nb - dx] + 4
            dist[row + x] = cur
            if cur > peak: peak = cur
    return peak
def chamfer_dist(mask: bytearray, bw: int, bh: int) -> tuple[array, float]:
    """The 3-4 Chamfer distance transform inside a tight binary mask (in thirds)."""
    dist = array("H", [30000 if v else 0 for v in bytes(mask)])
    _chamfer_pass(dist, bw, bh, False)
    return dist, _chamfer_pass(dist, bw, bh, True) / 3.0
def _pca(points) -> tuple[float, float]:
    """The (major angle, minor standard deviation) of a point cloud (PCA), vectorised."""
    px = np.asarray(points, dtype=np.float64)
    n = max(1, len(px))
    dx, dy = px[:, 0] - px[:, 0].mean(), px[:, 1] - px[:, 1].mean()
    sxx, syy, sxy = float((dx * dx).sum()) / n, float((dy * dy).sum()) / n, float((dx * dy).sum()) / n
    major = 0.5 * math.atan2(2.0 * sxy, sxx - syy)
    minor = math.sqrt(max(0.25, 0.5 * (sxx + syy - math.hypot(sxx - syy, 2.0 * sxy))))
    return major, minor
def _is_concave_c(mask) -> bool:
    """A concave C/U-shaped blob: rows and columns cut into several spans along both axes."""
    bh, bw = (mask.shape if hasattr(mask, "shape") else (mask[1], mask[2]))
    cells = bytes(mask) if not hasattr(mask, "shape") else mask.astype(np.uint8).tobytes()
    def spans(outer: int, inner: int, s_out: int, s_in: int) -> int:
        count = 0
        for i in range(outer):
            base, n, prev = i * s_out, 0, 0
            for j in range(inner):
                v = cells[base + j * s_in]
                if v and not prev: n += 1
                prev = v
            count += n >= 2
        return count
    return spans(bh, bw, bw, 1) >= bh * 0.20 and spans(bw, bh, 1, bw) >= bw * 0.15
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
def _pick_tatami_angle(cid: int, area: float, major: float, primary_cid: int,
                       max_area: dict[int, float]) -> float:
    """The fill angle of one tatami region (the primary colour keeps -52 degrees)."""
    if cid == primary_cid and area >= max_area[cid] * 0.25: return _PRIMARY_ANG
    if cid != primary_cid and area == max_area[cid]: return 0.0
    cands = _ALT_ANGLES if cid == primary_cid else _TATAMI_ANGLES
    return min(cands, key=lambda a: abs(math.sin(a - major)))
def fit_document(doc: SvgDocument, margin: float = FIT_MARGIN) -> SvgDocument:
    """W11: centre the artwork and fit it to the canvas by its true vector bounding box.

    The SVG -> world transform is p' = k * p + (dx, dy) on every non-background point."""
    from src.embroidery.plan_helpers import fit_transform
    pts = [p for s in doc.shapes if not s.is_background for r in s.polygons for p in r]
    if not pts: return doc
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    k, dx, dy = fit_transform(min(xs), min(ys), max(xs), max(ys), doc.width, doc.height, margin)
    def move(ring):
        return tuple((x * k + dx, y * k + dy) for x, y in ring)
    shapes = tuple(s if s.is_background else replace(
        s, polygons=tuple(move(r) for r in s.polygons)) for s in doc.shapes)
    return replace(doc, shapes=shapes)
def _grid_size(doc: SvgDocument, work_scale: float) -> tuple[int, int]:
    """The working grid of a document: one cell per world unit (times `work_scale`)."""
    return (max(16, int(math.ceil(doc.width * work_scale))), max(16, int(math.ceil(doc.height * work_scale))))
def _rounded_ring(coords) -> tuple[Point, ...]:
    """A closed Shapely ring -> an open tuple of world points rounded to 1e-4."""
    return tuple((round(float(x), 4), round(float(y), 4)) for x, y in list(coords)[:-1])
def _piece_masks(piece, shape, gw: int, gh: int, sx: float, sy: float,
                 diag: dict[str, int] | None = None):
    """The (bbox, mask, rings) of one painted piece in grid cells."""
    box = _raster_box(piece, sx, sy, gw, gh)
    if box is None: return None
    (x0, y0, x1, y1), local = box
    w, h = x1 - x0, y1 - y0
    if isinstance(piece, LineString):
        mask = np.zeros((h, w), dtype=bool)
        _stamp_line(mask, local, max(0.5, 0.5 * float(shape.stroke_width) * sx))
        if not mask.any():
            # W2C: a stroke narrower than a cell can miss every cell centre;
            # recover it at 4x supersampling instead of losing the piece.
            dense = np.zeros((h * 4, w * 4), dtype=bool)
            _stamp_line(dense, affinity.scale(local, xfact=4.0, yfact=4.0),
                        max(2.0, 2.0 * float(shape.stroke_width) * sx))
            mask = dense.reshape(h, 4, w, 4).any(axis=(1, 3))
            if mask.any() and diag is not None:
                diag["raster_rescued_empty_masks"] = diag.get("raster_rescued_empty_masks", 0) + 1
        rings = (_rounded_ring(local.coords),)
        hole_rings: tuple = ()
    else:
        poly = _parts_of(local)[0]
        rings = (_rounded_ring(poly.exterior.coords),)
        mask = fill_mask(list(rings), FILL_RULE_NONZERO, w, h)
        if not mask.any():
            # W2C: centre sampling can miss a sub-cell piece entirely; recover
            # it at 4x supersampling so a nonempty vector piece never vanishes.
            dense = fill_mask(list(rings), FILL_RULE_NONZERO, w * 4, h * 4, scale=4.0)
            mask = dense.reshape(h, 4, w, 4).any(axis=(1, 3))
            if mask.any() and diag is not None:
                diag["raster_rescued_empty_masks"] = diag.get("raster_rescued_empty_masks", 0) + 1
        hole_rings = tuple(_rounded_ring(hole.coords) for hole in poly.interiors)
        for hole_ring in hole_rings:
            mask &= ~fill_mask([hole_ring], FILL_RULE_NONZERO, w, h)
    return ((x0, y0, x1, y1), mask, rings, hole_rings) if mask.any() else None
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
def _pieces_of_shape(shape) -> list:
    """The painted pieces of one element: the fill polygons or the stroke centre lines."""
    if shape.is_stroke:
        return [ln for ln in (_stroke_line(r) for r in shape.polygons) if ln is not None]
    return _pieces(shape.polygons, shape.fill_rule)
def _shape_parts(shape, pieces, above, gw: int, gh: int, sx: float, sy: float,
                 diag: dict[str, int] | None = None,
                 enabled_pieces: set | None = None):
    """The visible parts of one element and the geometry this element hides.

    ``pieces`` are ``(piece_index, geometry)`` pairs (W2D source pieces); a
    piece absent from ``enabled_pieces`` (when given) neither renders nor
    occludes, so disabling an upper piece restores what it covered."""
    parts, add = [], []
    for piece_index, piece in pieces:
        if (enabled_pieces is not None and not shape.is_background
                and (shape.index, piece_index) not in enabled_pieces):
            continue
        visible = piece.difference(above) if above is not None else piece
        items = _lines_of(visible) if isinstance(piece, LineString) else _parts_of(visible)
        for item in items:
            built = _piece_masks(item, shape, gw, gh, sx, sy, diag)
            if built is not None:
                parts.append((item, built[0], built[1], built[2], built[3], piece_index))
        add.append(piece.buffer(0.5 * float(shape.stroke_width))
                   if isinstance(piece, LineString) else piece)
    return parts, (unary_union(add) if add else None)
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
def _polygon_from_rings(exterior, holes) -> tuple[list, int]:
    """Polygons of one fill piece from world rings (repaired like extraction pieces).

    Returns ``(polygons, invalid_holes)`` (W2D.2/F3): a hole is invalid when
    its ring cannot be built (degenerate) or when it is not contained in
    the shell — lying outside the exterior or crossing its boundary beyond
    rounding dust (ring coordinates are rounded to 4 decimals). Invalid
    holes are skipped here and counted, so the caller can reject an edit
    instead of silently filling a hole that was previously valid. A hole
    covering the whole shell is contained-boundary-equal and yields an
    empty result, which the caller likewise rejects via fallback."""
    shell = _ring_polygon(exterior)
    if shell is None: return [], 0
    poly = shell
    invalid = 0
    for hole in holes:
        hp = _ring_polygon(hole)
        if hp is None or hp.difference(shell).area > max(1e-2, 1e-4 * shell.area):
            invalid += 1
            continue
        poly = poly.difference(hp)
    return ([] if poly.is_empty else _parts_of(poly)), invalid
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
def _flood_component(smap, cmap: np.ndarray, seen: np.ndarray, x: int, y: int) -> list[tuple[int, int]]:
    """The cells of the 4-connected component of equal (shape, colour) label around (x, y)."""
    sid, cid = int(smap[y, x]), int(cmap[y, x])
    stack, cells = [(x, y)], []
    seen[y, x] = True
    while stack:
        px, py = stack.pop()
        cells.append((px, py))
        for nx, ny in ((px + 1, py), (px - 1, py), (px, py + 1), (px, py - 1)):
            if 0 <= nx < smap.shape[1] and 0 <= ny < smap.shape[0] and not seen[ny, nx] \
                    and smap[ny, nx] == sid and cmap[ny, nx] == cid:
                seen[ny, nx] = True
                stack.append((nx, ny))
    return cells
def _component_mask(cells: list[tuple[int, int]]) -> tuple[tuple[int, int, int, int], bytearray]:
    """The tight bounding box and the binary mask (one byte per cell) of a component."""
    xs, ys = [c[0] for c in cells], [c[1] for c in cells]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs) + 1, max(ys) + 1
    mask = np.zeros((y1 - y0, x1 - x0), np.uint8)
    mask[np.array(ys) - y0, np.array(xs) - x0] = 1
    return (x0, y0, x1, y1), bytearray(mask.tobytes())
def _outline_in_box(rings, bbox: tuple[int, int, int, int]) -> tuple[tuple[Point, ...], ...]:
    """The outline rings lying inside a component box (grid cells), without duplicates."""
    x0, y0, x1, y1 = bbox
    selected, seen = [], set()
    for ring in rings or ():
        clean = tuple(dict.fromkeys(ring))
        if len(clean) < 3 or frozenset(clean) in seen: continue
        xs, ys = [p[0] for p in clean], [p[1] for p in clean]
        if min(xs) >= x0 - 1 and max(xs) <= x1 + 1 and min(ys) >= y0 - 1 and max(ys) <= y1 + 1:
            selected.append(clean); seen.add(frozenset(clean))
    return tuple(selected)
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
