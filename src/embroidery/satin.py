"""Straight and auto-turning curved satin column stitch generators."""
from __future__ import annotations
import math
from array import array
from typing import NamedTuple
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale, Region, chamfer_dist
_MIN_SEG_MM = 1.1 * LEGACY_MM_PER_PX      # W2B: minimum satin segment (legacy 1.1 cells)
_MIN_WIDTH_MM = 0.65 * LEGACY_MM_PER_PX   # W2B: satin width floor (legacy 0.65 cells)
KIND_TATAMI = 0
KIND_SATIN = 1
KIND_UNDERLAY = 2
_CORNER_COS = math.cos(math.radians(40.0))  # W15: поворот свыше 40 градусов — угол
_ORTHO_PAIRS = (((0, -1), (1, 0)), ((1, 0), (0, 1)), ((0, 1), (-1, 0)), ((-1, 0), (0, -1)))
class Stitch(NamedTuple):
    """Single embroidery thread segment in SVG/working pixel coordinates."""
    x0: float; y0: float; x1: float; y1: float
    color_id: int; kind: int; width: float; region_id: int
def _inside(mask: bytearray, bw: int, bh: int, x: float, y: float) -> bool:
    ix, iy = int(x), int(y)
    return 0 <= ix < bw and 0 <= iy < bh and mask[iy * bw + ix] != 0
def _refine_edge(mask: bytearray, bw: int, bh: int, ox: float, oy: float,
                 dx: float, dy: float, lo: float, hi: float) -> float:
    for _ in range(4):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if _inside(mask, bw, bh, ox + mid * dx, oy + mid * dy) else (lo, mid)
    return lo
def _flatten_small_satin(reg: Region, pull_comp: float,
                         width: float, scale: PhysicalScale) -> tuple[float, float]:
    """Reduce loft on details smaller than twelve square millimeters.

    ``pull_comp``/``width`` are in grid cells; the caps are the legacy cell values
    re-expressed in mm and converted through ``scale`` (W2B)."""
    if reg.area * scale.mm_per_px ** 2 < 12.0:
        return (min(width, scale.cells(0.85 * LEGACY_MM_PER_PX)),
                min(pull_comp, scale.cells(0.15 * LEGACY_MM_PER_PX)))
    return width, pull_comp
def generate_straight_satin(reg: Region, pitch: float, pull_comp: float,
                            width: float, *, scale: PhysicalScale) -> list[Stitch]:
    """Generate parallel satin stitches across the short axis of a region."""
    width, pull_comp = _flatten_small_satin(reg, pull_comp, width, scale)
    bw, bh, mask = reg.bw, reg.bh, reg.mask
    x0, y0 = float(reg.bbox[0]), float(reg.bbox[1])
    vx, vy = math.cos(reg.stitch_angle), math.sin(reg.stitch_angle)
    ux, uy = -vy, vx
    corners = ((0.0, 0.0), (bw, 0.0), (0.0, bh), (bw, bh))
    us = [cx * ux + cy * uy for cx, cy in corners]
    vs = [cx * vx + cy * vy for cx, cy in corners]
    u, u_max, v_min, v_max = min(us) + 0.5 * pitch, max(us), min(vs) - 1.0, max(vs) + 1.0
    stitches: list[Stitch] = []
    while u <= u_max:
        ox, oy, in_seg, start_v, v = u * ux, u * uy, False, 0.0, v_min
        while v <= v_max:
            hit = _inside(mask, bw, bh, ox + v * vx, oy + v * vy)
            if hit and not in_seg:
                start_v, in_seg = _refine_edge(mask, bw, bh, ox, oy, vx, vy, v, v - 0.5), True
            elif not hit and in_seg:
                end_v, in_seg = _refine_edge(mask, bw, bh, ox, oy, vx, vy, v - 0.5, v), False
                if end_v - start_v >= scale.cells(_MIN_SEG_MM):
                    sa, sb = start_v - pull_comp, end_v + pull_comp
                    sw = min(width, max(scale.cells(_MIN_WIDTH_MM), (sb - sa) * 0.72))
                    stitches.append(Stitch(x0 + ox + sa * vx, y0 + oy + sa * vy,
                                           x0 + ox + sb * vx, y0 + oy + sb * vy,
                                           reg.color_id, KIND_SATIN, sw, reg.rid))
            v += 0.5
        u += pitch
    return stitches
def _thin_step(grid: bytearray, pw: int, ph: int, phase: int) -> bool:
    drop: list[int] = []
    for y in range(1, ph - 1):
        row = y * pw
        for x in range(1, pw - 1):
            idx = row + x
            if not grid[idx]:
                continue
            p2, p3, p4 = grid[idx - pw], grid[idx - pw + 1], grid[idx + 1]
            p5, p6, p7 = grid[idx + pw + 1], grid[idx + pw], grid[idx + pw - 1]
            p8, p9 = grid[idx - 1], grid[idx - pw - 1]
            if not (2 <= p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9 <= 6):
                continue
            if ((p2 == 0 and p3) + (p3 == 0 and p4) + (p4 == 0 and p5) + (p5 == 0 and p6)
                    + (p6 == 0 and p7) + (p7 == 0 and p8) + (p8 == 0 and p9)
                    + (p9 == 0 and p2)) != 1:
                continue
            ok = (p2 * p4 * p6 == 0 and p4 * p6 * p8 == 0) if phase == 0 else (
                p2 * p4 * p8 == 0 and p2 * p6 * p8 == 0)
            if ok:
                drop.append(idx)
    for idx in drop:
        grid[idx] = 0
    return bool(drop)
def _prune_corners(pts: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """Remove redundant 4-connected L-staircase pixels while preserving 8-connectivity."""
    for p in sorted(pts):
        x, y = p
        if not any((x + a[0], y + a[1]) in pts and (x + b[0], y + b[1]) in pts
                   for a, b in _ORTHO_PAIRS):
            continue
        ns = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
              if (dx or dy) and (x + dx, y + dy) in pts}
        if len(ns) < 2: continue
        stack = [next(iter(ns))]; seen = set(stack)
        while stack:
            cx, cy = stack.pop()
            near = {q for q in ns - seen if abs(q[0] - cx) <= 1 and abs(q[1] - cy) <= 1}
            seen |= near; stack.extend(near)
        if len(seen) == len(ns): pts.remove(p)
    return pts
def _skeletonize(mask: bytearray, bw: int, bh: int) -> set[tuple[int, int]]:
    pw, ph, grid = bw + 2, bh + 2, bytearray((bw + 2) * (bh + 2))
    for y in range(bh):
        grid[(y + 1) * pw + 1:(y + 1) * pw + 1 + bw] = mask[y * bw:(y + 1) * bw]
    # W2C: the iteration cap must cover the thickest band at this resolution
    # (one layer per side per iteration); the loop still stops at convergence.
    for _ in range(max(40, min(bw, bh) // 2 + 2)):
        if not (_thin_step(grid, pw, ph, 0) | _thin_step(grid, pw, ph, 1)):
            break
    return _prune_corners({(x - 1, y - 1) for y in range(1, ph - 1)
                           for x in range(1, pw - 1) if grid[y * pw + x]})
def _trace_branches(pts: set[tuple[int, int]], min_spur: int
                    ) -> list[list[tuple[float, float]]]:
    nbrs = {p: [(p[0] + dx, p[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and (p[0] + dx, p[1] + dy) in pts] for p in pts}
    order = [p for p, ns in nbrs.items() if len(ns) != 2] + [p for p in pts if len(nbrs[p]) == 2]
    used: set[frozenset[tuple[int, int]]] = set()
    chains: list[tuple[list[tuple[int, int]], bool]] = []
    for start in order:
        for nxt in nbrs[start]:
            if frozenset((start, nxt)) in used:
                continue
            path, cur = [start, nxt], nxt
            used.add(frozenset((start, nxt)))
            while len(nbrs[cur]) == 2:
                cand = [q for q in nbrs[cur] if frozenset((cur, q)) not in used]
                if not cand: break
                used.add(frozenset((cur, cand[0]))); cur = cand[0]; path.append(cur)
                if cur == start: break
            chains.append((path, len(nbrs[path[0]]) == 1 or len(nbrs[path[-1]]) == 1))
    kept = [c for c, sp in chains if not sp or len(c) >= min_spur] or [c for c, _ in chains]
    return [[(p[0] + 0.5, p[1] + 0.5) for p in ch] for ch in kept]
def _resample_smooth(chain: list[tuple[float, float]], pitch: float) -> list[tuple[float, float]]:
    if len(chain) < 2:
        return chain
    pts = list(chain)
    for _ in range(4):
        pts = [pts[0]] + [(0.25 * pts[i - 1][0] + 0.5 * pts[i][0] + 0.25 * pts[i + 1][0],
                           0.25 * pts[i - 1][1] + 0.5 * pts[i][1] + 0.25 * pts[i + 1][1])
                          for i in range(1, len(pts) - 1)] + [pts[-1]]
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    if cum[-1] < pitch:
        return [pts[0], pts[-1]]
    out, d, seg = [], 0.0, 0
    while d <= cum[-1]:
        while seg + 1 < len(cum) - 1 and cum[seg + 1] < d:
            seg += 1
        t = (d - cum[seg]) / max(1e-6, cum[seg + 1] - cum[seg])
        out.append((pts[seg][0] + t * (pts[seg + 1][0] - pts[seg][0]),
                    pts[seg][1] + t * (pts[seg + 1][1] - pts[seg][1])))
        d += pitch
    return out
def _extend_tips(pts: list[tuple[float, float]], mask: bytearray, bw: int, bh: int,
                 pitch: float, scale: PhysicalScale) -> list[tuple[float, float]]:
    if len(pts) < 2:
        return pts
    out = list(pts)
    tip_reach = scale.cells(6.0 * LEGACY_MM_PER_PX)   # W2C: physical (legacy 6 cells)
    for ei, pi, pre in ((0, 1, True), (-1, -2, False)):
        dx, dy = out[ei][0] - out[pi][0], out[ei][1] - out[pi][1]
        ln = math.hypot(dx, dy)
        if ln < 1e-4:
            continue
        dx, dy, extra, s = dx / ln, dy / ln, [], pitch
        while s <= tip_reach and _inside(mask, bw, bh, out[ei][0] + s * dx, out[ei][1] + s * dy):
            extra.append((out[ei][0] + s * dx, out[ei][1] + s * dy))
            s += pitch
        out = (list(reversed(extra)) + out if pre else out + extra) if extra else out
    return out
def _cast_ray(mask: bytearray, bw: int, bh: int, ox: float, oy: float,
              nx: float, ny: float, limit: float) -> float:
    s = 0.0
    while s <= limit:
        if not _inside(mask, bw, bh, ox + s * nx, oy + s * ny):
            return _refine_edge(mask, bw, bh, ox, oy, nx, ny, max(0.0, s - 0.5), s)
        s += 0.5
    return limit
def _shorten_inner(ax: float, ay: float, bx: float, by: float, span: float, pitch: float,
                   la: tuple[float, float] | None, lb: tuple[float, float] | None,
                   prev: bool, scale: PhysicalScale) -> tuple[float, float, float, float,
                                        tuple[float, float], tuple[float, float], bool]:
    if prev or span < scale.cells(3.2 * LEGACY_MM_PER_PX) or la is None or lb is None:
        return ax, ay, bx, by, (ax, ay), (bx, by), False
    ga, gb = math.hypot(ax - la[0], ay - la[1]), math.hypot(bx - lb[0], by - lb[1])
    lim = pitch * 0.62
    if ga < lim and gb >= lim:
        k = 0.54 if ga < lim * 0.5 else 0.66
        return bx + (ax - bx) * k, by + (ay - by) * k, bx, by, la, (bx, by), True
    if gb < lim and ga >= lim:
        k = 0.54 if gb < lim * 0.5 else 0.66
        return ax, ay, ax + (bx - ax) * k, ay + (by - ay) * k, (ax, ay), lb, True
    return ax, ay, bx, by, (ax, ay), (bx, by), False
def _emit_curved(chain: list[tuple[float, float]], reg: Region, dist: array,
                 pitch: float, pull_comp: float, width: float,
                 scale: PhysicalScale) -> list[Stitch]:
    bw, bh, mask, x0, y0 = reg.bw, reg.bh, reg.mask, float(reg.bbox[0]), float(reg.bbox[1])
    pts = _extend_tips(_resample_smooth(chain, pitch), mask, bw, bh, pitch, scale)
    n, out, prev_short = len(pts), [], False
    la: tuple[float, float] | None = None
    lb: tuple[float, float] | None = None
    pn: tuple[float, float] | None = None
    for i, (cx, cy) in enumerate(pts):
        tx = pts[min(n - 1, i + 2)][0] - pts[max(0, i - 2)][0]
        ty = pts[min(n - 1, i + 2)][1] - pts[max(0, i - 2)][1]
        ln = math.hypot(tx, ty)
        if ln < 1e-4:
            continue
        nx, ny = -ty / ln, tx / ln
        corner = pn is not None and nx * pn[0] + ny * pn[1] < _CORNER_COS
        pn = (nx, ny)
        if corner:  # W15: разрыв цепочки на углу, укорочение через угол не переносим
            la, lb, prev_short = None, None, False
        ix, iy = max(0, min(bw - 1, int(cx))), max(0, min(bh - 1, int(cy)))
        lim = max(scale.cells(2.2 * LEGACY_MM_PER_PX), (dist[iy * bw + ix] / 3.0) * 1.7 + 2.0)
        da = _cast_ray(mask, bw, bh, cx, cy, nx, ny, lim)
        db = _cast_ray(mask, bw, bh, cx, cy, -nx, -ny, lim)
        if da + db >= scale.cells(_MIN_SEG_MM):
            sa, sb = da + pull_comp, db + pull_comp
            ax, ay, bx, by, la, lb, prev_short = _shorten_inner(
                x0 + cx - sb * nx, y0 + cy - sb * ny, x0 + cx + sa * nx, y0 + cy + sa * ny,
                sa + sb, pitch, la, lb, prev_short, scale)
            sw = min(width, max(scale.cells(_MIN_WIDTH_MM), math.hypot(bx - ax, by - ay) * 0.72))
            if corner:
                sw = min(sw, scale.cells(_MIN_WIDTH_MM))  # W15: сужение на углу
            out.append(Stitch(ax, ay, bx, by, reg.color_id, KIND_SATIN, sw, reg.rid))
    return out
def generate_curved_satin(reg: Region, pitch: float, pull_comp: float,
                          width: float, *, scale: PhysicalScale) -> list[Stitch]:
    """Generate auto-turning satin stitches perpendicular to thinned medial axis."""
    width, pull_comp = _flatten_small_satin(reg, pull_comp, width, scale)
    skel = _skeletonize(reg.mask, reg.bw, reg.bh)
    if len(skel) < 4:
        return generate_straight_satin(reg, pitch, pull_comp, width, scale=scale)
    dist, _ = chamfer_dist(reg.mask, reg.bw, reg.bh)
    chains = _trace_branches(skel, max(3, int(reg.max_dist * 0.55)))
    out = [s for ch in chains
           for s in _emit_curved(ch, reg, dist, pitch, pull_comp, width, scale)]
    return out if len(out) >= 3 else generate_straight_satin(reg, pitch, pull_comp, width, scale=scale)
