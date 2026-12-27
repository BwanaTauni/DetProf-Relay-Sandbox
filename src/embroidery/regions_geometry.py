"""Pure vector geometry and raster-mask primitives for DetProf regions.

Extracted intact from regions.py during Relay reconciliation. Public region
classes and the existing import surface remain in regions.py; no algorithm,
threshold or coordinate contract is changed here.
"""
from __future__ import annotations
import math
from array import array
from dataclasses import replace
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.validation import make_valid
from src.embroidery.svg_io import (FILL_RULE_EVENODD, FILL_RULE_NONZERO, FIT_MARGIN,
                                    Point, SvgDocument, hole_depths, hole_hosts)
TOL = 1e-9                    # world units: the collapse threshold
_PRIMARY_ANG = math.radians(-52.0)
_TATAMI_ANGLES = tuple(math.radians(d) for d in (-52.0, -26.0, 0.0, 28.0, 56.0))
_ALT_ANGLES = tuple(a for a in _TATAMI_ANGLES if abs(a - _PRIMARY_ANG) > 0.2)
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
