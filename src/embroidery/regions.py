"""Region rasterization, connected components, distance transform, and stitch classification."""
from __future__ import annotations

import math
from array import array
from collections import deque
from dataclasses import dataclass

from src.embroidery.svg_io import Point, RGB, SvgDocument

_TATAMI_ANGLES = tuple(math.radians(d) for d in (-52.0, -26.0, 0.0, 28.0, 56.0))


@dataclass(frozen=True)
class Region:
    """Single connected visible flat-color region with tight binary mask."""
    rid: int
    shape_id: int
    color_id: int
    rgb: RGB
    bbox: tuple[int, int, int, int]
    area: int
    mask: bytearray
    max_dist: float
    major_angle: float
    minor_std: float
    mode: str
    stitch_angle: float

    @property
    def bw(self) -> int:
        return self.bbox[2] - self.bbox[0]

    @property
    def bh(self) -> int:
        return self.bbox[3] - self.bbox[1]


def _scanline_edges(polys: tuple[tuple[Point, ...], ...], gw: int,
                    gh: int) -> list[list[tuple[float, float, float, int]]]:
    buckets: list[list[tuple[float, float, float, int]]] = [[] for _ in range(gh)]
    for ring in polys:
        n = len(ring)
        for i in range(n):
            x0, y0 = ring[i]
            x1, y1 = ring[(i + 1) % n]
            if y0 == y1:
                continue
            winding = 1 if y1 > y0 else -1
            if y0 > y1:
                x0, y0, x1, y1 = x1, y1, x0, y0
            ys = max(0, int(math.ceil(y0 - 0.5)))
            ye = min(gh - 1, int(math.ceil(y1 - 0.5)) - 1)
            if ys > ye:
                continue
            slope = (x1 - x0) / (y1 - y0)
            xs = x0 + (ys + 0.5 - y0) * slope
            buckets[ys].append((xs, slope, float(ye), winding))
    return buckets


def _fill_row(smap: array, cmap: array, row_off: int, gw: int,
              active: list[tuple[float, float, float, int]], nonzero: bool,
              sid: int, cid: int) -> None:
    if not active:
        return
    active.sort(key=lambda e: e[0])
    if not nonzero:
        for i in range(0, len(active) - 1, 2):
            xa = max(0, int(math.ceil(active[i][0] - 0.5)))
            xb = min(gw, int(math.ceil(active[i + 1][0] - 0.5)))
            for x in range(xa, xb):
                smap[row_off + x] = sid
                cmap[row_off + x] = cid
        return
    acc, start_x = 0, 0
    for xval, _, _, w in active:
        prev = acc
        acc += w
        if prev == 0 and acc != 0:
            start_x = max(0, int(math.ceil(xval - 0.5)))
        elif prev != 0 and acc == 0:
            end_x = min(gw, int(math.ceil(xval - 0.5)))
            for x in range(start_x, end_x):
                smap[row_off + x] = sid
                cmap[row_off + x] = cid


def rasterize_document(doc: SvgDocument, work_scale: float = 1.0
                       ) -> tuple[int, int, array, array]:
    """Rasterize SVG shapes in painter's order onto (shape_map, color_map)."""
    gw = max(16, int(math.ceil(doc.width * work_scale)))
    gh = max(16, int(math.ceil(doc.height * work_scale)))
    smap = array("h", [-1] * (gw * gh))
    cmap = array("b", [-1] * (gw * gh))
    for shape in doc.shapes:
        polys = shape.polygons
        if work_scale != 1.0:
            polys = tuple(tuple((x * work_scale, y * work_scale) for x, y in r) for r in polys)
        buckets = _scanline_edges(polys, gw, gh)
        active: list[tuple[float, float, float, int]] = []
        nonzero = shape.fill_rule == "nonzero"
        for y in range(gh):
            if buckets[y]:
                active.extend(buckets[y])
            _fill_row(smap, cmap, y * gw, gw, active, nonzero, shape.index, shape.color_id)
            if active:
                active = [(x + s, s, ye, w) for x, s, ye, w in active if ye > y]
    return gw, gh, smap, cmap


def _chamfer_pass(dist: array, bw: int, bh: int, rev: bool) -> int:
    ys = range(bh - 1, -1, -1) if rev else range(bh)
    xs = range(bw - 1, -1, -1) if rev else range(bw)
    dx, dy, peak = (1, bw, 0) if rev else (-1, -bw, 0)
    for y in ys:
        row, has_y = y * bw, (y + 1 < bh if rev else y > 0)
        for x in xs:
            cur = dist[row + x]
            if not cur:
                continue
            if not rev and (x == 0 or y == 0 or x == bw - 1 or y == bh - 1):
                cur = 3
            has_l, has_r = (x + 1 < bw if rev else x > 0), (x > 0 if rev else x + 1 < bw)
            if has_l and dist[row + x + dx] + 3 < cur:
                cur = dist[row + x + dx] + 3
            if has_y:
                nb = row + dy + x
                if dist[nb] + 3 < cur:
                    cur = dist[nb] + 3
                if has_l and dist[nb + dx] + 4 < cur:
                    cur = dist[nb + dx] + 4
                if has_r and dist[nb - dx] + 4 < cur:
                    cur = dist[nb - dx] + 4
            dist[row + x] = cur
            if cur > peak:
                peak = cur
    return peak


def chamfer_dist(mask: bytearray, bw: int, bh: int) -> tuple[array, float]:
    """Compute 3-4 Chamfer distance transform inside a tight binary mask."""
    dist = array("H", [30000 if v else 0 for v in mask])
    _chamfer_pass(dist, bw, bh, False)
    return dist, _chamfer_pass(dist, bw, bh, True) / 3.0


def _pca_stats(pixels: list[tuple[int, int]]) -> tuple[float, float]:
    n = len(pixels)
    cx, cy = sum(x for x, _ in pixels) / n, sum(y for _, y in pixels) / n
    sxx = sum((x - cx) ** 2 for x, _ in pixels) / n
    syy = sum((y - cy) ** 2 for _, y in pixels) / n
    sxy = sum((x - cx) * (y - cy) for x, y in pixels) / n
    angle = 0.5 * math.atan2(2.0 * sxy, sxx - syy)
    lam2 = max(0.25, 0.5 * (sxx + syy - math.hypot(sxx - syy, 2.0 * sxy)))
    return angle, math.sqrt(lam2)


def _flood_component(smap: array, seen: bytearray, gw: int, gh: int,
                     sx: int, sy: int) -> tuple[int, list[tuple[int, int]]]:
    sid, q, pts = smap[sy * gw + sx], deque([(sx, sy)]), []
    seen[sy * gw + sx] = 1
    while q:
        x, y = q.popleft()
        pts.append((x, y))
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            idx = ny * gw + nx
            if 0 <= nx < gw and 0 <= ny < gh and not seen[idx] and smap[idx] == sid:
                seen[idx] = 1
                q.append((nx, ny))
    return sid, pts


def _pick_tatami_angle(cid: int, area: int, major: float,
                       primary_cid: int, max_area: dict[int, int]) -> float:
    if cid == primary_cid and area >= max_area[cid] * 0.25:
        return math.radians(-52.0)
    if cid != primary_cid and area == max_area[cid]:
        return 0.0
    return min(_TATAMI_ANGLES, key=lambda a: abs(math.sin(a - major)))


def _classify(area: int, bw: int, bh: int, max_d: float,
              minor_std: float, satin_max_hw: float) -> str:
    if max_d > satin_max_hw or area > 4200:
        return "tatami"
    if max(bw, bh) <= 24 or area <= 180:
        return "satin_straight"
    if minor_std > max_d * 0.68 and max(bw, bh) > 32:
        return "satin_curved"
    if area / max(1, bw * bh) < 0.48 and max(bw, bh) > 40 and max_d <= satin_max_hw * 0.85:
        return "satin_curved"
    return "satin_straight"


def _build_mask(pts: list[tuple[int, int]]) -> tuple[tuple[int, int, int, int], bytearray]:
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts) + 1
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts) + 1
    bw = x1 - x0
    mask = bytearray(bw * (y1 - y0))
    for px, py in pts:
        mask[(py - y0) * bw + (px - x0)] = 1
    return (x0, y0, x1, y1), mask


def extract_regions(doc: SvgDocument, work_scale: float = 1.0,
                    satin_max_hw: float = 13.5, min_area: int = 8
                    ) -> tuple[int, int, array, list[Region]]:
    """Split flattened SVG into classified connected regions ready for stitching."""
    gw, gh, smap, cmap = rasterize_document(doc, work_scale)
    seen, raw, max_area = bytearray(gw * gh), [], {}
    for y in range(gh):
        row = y * gw
        for x in range(gw):
            if seen[row + x] or smap[row + x] < 0:
                continue
            sid, pts = _flood_component(smap, seen, gw, gh, x, y)
            if len(pts) < min_area:
                continue
            cid, (bbox, mask) = int(cmap[row + x]), _build_mask(pts)
            _, max_d = chamfer_dist(mask, bbox[2] - bbox[0], bbox[3] - bbox[1])
            major, mstd = _pca_stats(pts)
            raw.append((sid, cid, bbox, mask, len(pts), max_d, major, mstd))
            max_area[cid] = max(max_area.get(cid, 0), len(pts))
    if not raw:
        return gw, gh, cmap, []
    primary = max(max_area, key=lambda c: (sum(doc.palette[c]) > 90, max_area[c]))
    regions: list[Region] = []
    for rid, (sid, cid, bbox, mask, area, max_d, major, mstd) in enumerate(raw):
        mode = _classify(area, bbox[2] - bbox[0], bbox[3] - bbox[1],
                         max_d, mstd, satin_max_hw)
        ang = (major + math.pi * 0.5) if mode.startswith("satin") else _pick_tatami_angle(
            cid, area, major, primary, max_area)
        regions.append(Region(rid, sid, cid, doc.palette[cid], bbox, area, mask,
                              max_d, major, mstd, mode, ang))
    return gw, gh, cmap, regions
