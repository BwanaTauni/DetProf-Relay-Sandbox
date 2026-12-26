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
    def __post_init__(self) -> None:
        object.__setattr__(self, "bw", self.bbox[2] - self.bbox[0])
        object.__setattr__(self, "bh", self.bbox[3] - self.bbox[1])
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
    out: list[Polygon] = []
    for i, poly in enumerate(polys):
        solid = (depth[i] % 2 == 0) if evenodd else (chain[i] != 0)
        if not solid: continue
        holes = [polys[c] for c in children[i]]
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
              minor_std: float, satin_max_hw: float) -> str:
    """The stitch family from the mask geometry (the thresholds are unchanged)."""
    solid = mask if isinstance(mask, np.ndarray) else bytes(mask)
    if max_d > satin_max_hw or area > 4200: return "tatami"
    fill = area / max(1, bw * bh)
    if area > 600 and max_d > 9.5 and fill < 0.72 and _is_concave_c(solid):
        return "tatami"        # a concave C/U blob: the fill would fold back on itself
    if max(bw, bh) <= 24 or area <= 180: return "satin_straight"
    if minor_std > max_d * 0.68 and max(bw, bh) > 32: return "satin_curved"
    if fill < 0.48 and max(bw, bh) > 40 and max_d <= satin_max_hw * 0.85: return "satin_curved"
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
def _piece_masks(piece, shape, gw: int, gh: int, sx: float, sy: float):
    """The (bbox, mask, rings) of one painted piece in grid cells."""
    box = _raster_box(piece, sx, sy, gw, gh)
    if box is None: return None
    (x0, y0, x1, y1), local = box
    w, h = x1 - x0, y1 - y0
    if isinstance(piece, LineString):
        mask = np.zeros((h, w), dtype=bool)
        _stamp_line(mask, local, max(0.5, 0.5 * float(shape.stroke_width) * sx))
        rings = (_rounded_ring(local.coords),)
    else:
        poly = _parts_of(local)[0]
        rings = (_rounded_ring(poly.exterior.coords),)
        mask = fill_mask(list(rings), FILL_RULE_NONZERO, w, h)
        for hole in poly.interiors:
            mask &= ~fill_mask([_rounded_ring(hole.coords)], FILL_RULE_NONZERO, w, h)
    return ((x0, y0, x1, y1), mask, rings) if mask.any() else None
def _region_from_piece(rid: int, shape, piece, bbox, mask: np.ndarray, rings, sx: float,
                       sy: float, satin_max_hw: float) -> Region:
    """Classify one painted piece and build its region (vector rings plus raster mask)."""
    x0, y0, x1, y1 = bbox
    area = int(mask.sum())
    bw, bh = x1 - x0, y1 - y0
    ys, xs = np.nonzero(mask)
    major, minor = _pca(list(zip(xs.tolist(), ys.tolist())))
    _, max_d = chamfer_dist(bytearray(mask.astype(np.uint8).tobytes()), bw, bh)
    mode = _classify(mask, area, bw, bh, max_d, minor, satin_max_hw)
    if max_d <= 1.5: mode = "satin_straight"          # a hairline: a column satin
    angle = major + math.pi * 0.5 if mode[0] == "s" else _PRIMARY_ANG
    holes = () if isinstance(piece, LineString) else tuple(
        (_rounded_ring(r.coords),) for r in _parts_of(piece)[0].interiors)
    cells = (tuple((x + x0, y + y0) for x, y in rings[0]),)
    world = (tuple((round((x + x0) / sx, 4), round((y + y0) / sy, 4)) for x, y in rings[0]),)
    return Region(rid, shape.index, shape.color_id, shape.rgb, bbox, area,
                  bytearray(mask.astype(np.uint8).tobytes()), max_d, major, minor, mode, angle,
                  False, cells, world, holes, shape.fill_rule, shape.is_stroke)
def _pieces_of_shape(shape) -> list:
    """The painted pieces of one element: the fill polygons or the stroke centre lines."""
    if shape.is_stroke:
        return [ln for ln in (_stroke_line(r) for r in shape.polygons) if ln is not None]
    return _pieces(shape.polygons, shape.fill_rule)
def _shape_parts(shape, above, gw: int, gh: int, sx: float, sy: float):
    """The visible parts of one element and the geometry this element hides."""
    parts, add = [], []
    for piece in _pieces_of_shape(shape):
        visible = piece.difference(above) if above is not None else piece
        items = _lines_of(visible) if isinstance(piece, LineString) else _parts_of(visible)
        for item in items:
            built = _piece_masks(item, shape, gw, gh, sx, sy)
            if built is not None: parts.append((item, built[0], built[1], built[2]))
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
def _collect(doc: SvgDocument, gw: int, gh: int, satin_max_hw: float, min_area: int):
    """The regions and the colour map of a document: every visible piece in paint order."""
    sx, sy = gw / max(doc.width, 1e-9), gh / max(doc.height, 1e-9)
    smap = np.full((gh, gw), -1, dtype=np.int32)
    cmap = np.full((gh, gw), -1, dtype=np.int64)
    regions, visible, above = [], {}, None
    for shape in reversed(_paint_order(doc)):
        if shape.is_background: continue
        parts, hidden = _shape_parts(shape, above, gw, gh, sx, sy)
        visible[shape.index] = parts
        if hidden is not None:
            above = hidden if above is None else unary_union([above, hidden])
    for shape in _paint_order(doc):
        if shape.is_background:
            for piece in _pieces_of_shape(shape):      # the fabric: the maps only
                built = _piece_masks(piece, shape, gw, gh, sx, sy)
                if built is not None: _paint(smap, cmap, shape, built[0], built[1])
            continue
        for item, bbox, mask, rings in visible.get(shape.index, ()):
            _paint(smap, cmap, shape, bbox, mask)
            region = _region_from_piece(len(regions), shape, item, bbox, mask, rings, sx, sy,
                                        satin_max_hw)
            if region.area >= max(1, min_area): regions.append(region)
    return regions, smap, cmap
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
        _paint(smap, cmap, shape, (x0, y0, x1, y1), mask)
    return gw, gh, array("h", smap.ravel().tolist()), array("b", cmap.ravel().tolist())
def extract_regions(doc: SvgDocument, work_scale: float = 1.0, satin_max_hw: float = 13.5,
                    min_area: int = 4) -> tuple[int, int, array, list[Region]]:
    """Split a flattened SVG into classified regions ready for stitching."""
    gw, gh = _grid_size(doc, work_scale)
    regions, smap, cmap = _collect(doc, gw, gh, satin_max_hw, min_area)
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
                              background_ids: tuple[int, ...] = ()) -> list[Region]:
    """Extract and classify the 4-connected regions from pre-built shape and colour maps."""
    smap_a = np.frombuffer(bytes(smap), dtype=np.int16).reshape(gh, gw) if not isinstance(smap, np.ndarray) else smap
    cmap_a = np.frombuffer(bytes(cmap), dtype=np.int8).reshape(gh, gw) if not isinstance(cmap, np.ndarray) else cmap
    seen, raw, max_area = np.zeros((gh, gw), bool), [], {}
    for y in range(gh):
        for x in np.flatnonzero((smap_a[y] >= 0) & (cmap_a[y] >= 0) & ~seen[y]):
            cells = _flood_component(smap_a, cmap_a, seen, int(x), y)
            if len(cells) < max(4, min_area): continue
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
        mode = _classify(mask, area, bb[2] - bb[0], bb[3] - bb[1], md, ms, satin_max_hw)
        angle = maj + math.pi * 0.5 if mode[0] == "s" else _pick_tatami_angle(cid, area, maj, primary, max_area)
        out.append(Region(rid, sid, cid, palette[cid], bb, area, mask, md, maj, ms, mode, angle,
                          outline, sid in background_ids))
    return out
