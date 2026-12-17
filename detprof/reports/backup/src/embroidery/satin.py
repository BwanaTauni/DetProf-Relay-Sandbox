"""Straight and auto-turning curved satin column stitch generators."""
from __future__ import annotations

import math
from array import array
from typing import NamedTuple

from src.embroidery.regions import Region, chamfer_dist

KIND_TATAMI = 0
KIND_SATIN = 1
KIND_UNDERLAY = 2


class Stitch(NamedTuple):
    """Single embroidery thread segment in SVG/working pixel coordinates."""
    x0: float
    y0: float
    x1: float
    y1: float
    color_id: int
    kind: int
    width: float
    region_id: int


def _inside(mask: bytearray, bw: int, bh: int, x: float, y: float) -> bool:
    ix, iy = int(x), int(y)
    return 0 <= ix < bw and 0 <= iy < bh and mask[iy * bw + ix] != 0


def _refine_edge(mask: bytearray, bw: int, bh: int, ox: float, oy: float,
                 dx: float, dy: float, lo: float, hi: float) -> float:
    for _ in range(4):
        mid = 0.5 * (lo + hi)
        if _inside(mask, bw, bh, ox + mid * dx, oy + mid * dy):
            lo = mid
        else:
            hi = mid
    return lo


def generate_straight_satin(reg: Region, pitch: float, pull_comp: float,
                            width: float) -> list[Stitch]:
    """Generate parallel satin stitches across the short axis of a region."""
    bw, bh, mask = reg.bw, reg.bh, reg.mask
    x0, y0 = float(reg.bbox[0]), float(reg.bbox[1])
    vx, vy = math.cos(reg.stitch_angle), math.sin(reg.stitch_angle)
    ux, uy = -vy, vx
    corners = ((0.0, 0.0), (bw, 0.0), (0.0, bh), (bw, bh))
    us = [cx * ux + cy * uy for cx, cy in corners]
    vs = [cx * vx + cy * vy for cx, cy in corners]
    u_min, u_max = min(us), max(us)
    v_min, v_max = min(vs) - 1.0, max(vs) + 1.0
    step_v = 0.5
    stitches: list[Stitch] = []
    u = u_min + 0.5 * pitch
    while u <= u_max:
        ox, oy = u * ux, u * uy
        in_seg, start_v, v = False, 0.0, v_min
        while v <= v_max:
            hit = _inside(mask, bw, bh, ox + v * vx, oy + v * vy)
            if hit and not in_seg:
                start_v = _refine_edge(mask, bw, bh, ox, oy, vx, vy, v, v - step_v)
                in_seg = True
            elif not hit and in_seg:
                end_v = _refine_edge(mask, bw, bh, ox, oy, vx, vy, v - step_v, v)
                in_seg = False
                if end_v - start_v >= 1.1:
                    sa, sb = start_v - pull_comp, end_v + pull_comp
                    sw = min(width, max(0.65, (sb - sa) * 0.72))
                    stitches.append(Stitch(x0 + ox + sa * vx, y0 + oy + sa * vy,
                                           x0 + ox + sb * vx, y0 + oy + sb * vy,
                                           reg.color_id, KIND_SATIN, sw, reg.rid))
            v += step_v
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
            cnt = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            if cnt < 2 or cnt > 6:
                continue
            trans = ((p2 == 0 and p3) + (p3 == 0 and p4) + (p4 == 0 and p5)
                     + (p5 == 0 and p6) + (p6 == 0 and p7) + (p7 == 0 and p8)
                     + (p8 == 0 and p9) + (p9 == 0 and p2))
            if trans != 1:
                continue
            if phase == 0 and (p2 * p4 * p6 == 0) and (p4 * p6 * p8 == 0):
                drop.append(idx)
            elif phase == 1 and (p2 * p4 * p8 == 0) and (p2 * p6 * p8 == 0):
                drop.append(idx)
    for idx in drop:
        grid[idx] = 0
    return bool(drop)


def _skeletonize(mask: bytearray, bw: int, bh: int) -> set[tuple[int, int]]:
    pw, ph = bw + 2, bh + 2
    grid = bytearray(pw * ph)
    for y in range(bh):
        grid[(y + 1) * pw + 1:(y + 1) * pw + 1 + bw] = mask[y * bw:(y + 1) * bw]
    for _ in range(40):
        a = _thin_step(grid, pw, ph, 0)
        b = _thin_step(grid, pw, ph, 1)
        if not a and not b:
            break
    return {(x - 1, y - 1) for y in range(1, ph - 1)
            for x in range(1, pw - 1) if grid[y * pw + x]}


def _trace_branches(pts: set[tuple[int, int]], min_spur: int
                    ) -> list[list[tuple[float, float]]]:
    nbrs = {p: [(p[0] + dx, p[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and (p[0] + dx, p[1] + dy) in pts] for p in pts}
    nodes = [p for p, ns in nbrs.items() if len(ns) != 2]
    used: set[frozenset[tuple[int, int]]] = set()
    chains: list[list[tuple[float, float]]] = []
    for start in nodes + [p for p in pts if len(nbrs[p]) == 2]:
        for nxt in nbrs[start]:
            edge = frozenset((start, nxt))
            if edge in used:
                continue
            path = [start, nxt]
            used.add(edge)
            cur = nxt
            while len(nbrs[cur]) == 2:
                cand = [q for q in nbrs[cur] if frozenset((cur, q)) not in used]
                if not cand:
                    break
                used.add(frozenset((cur, cand[0])))
                cur = cand[0]
                path.append(cur)
                if cur == start:
                    break
            chains.append([(p[0] + 0.5, p[1] + 0.5) for p in path])
    kept = [c for c in chains if len(c) >= min_spur]
    return kept if kept else chains


def _resample_smooth(chain: list[tuple[float, float]], pitch: float
                     ) -> list[tuple[float, float]]:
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


def _cast_ray(mask: bytearray, bw: int, bh: int, ox: float, oy: float,
              nx: float, ny: float, limit: float) -> float:
    s, step = 0.0, 0.5
    while s <= limit:
        if not _inside(mask, bw, bh, ox + s * nx, oy + s * ny):
            return _refine_edge(mask, bw, bh, ox, oy, nx, ny, max(0.0, s - step), s)
        s += step
    return limit


def _extend_tips(pts: list[tuple[float, float]], mask: bytearray, bw: int, bh: int,
                 pitch: float) -> list[tuple[float, float]]:
    if len(pts) < 2:
        return pts
    out = list(pts)
    for ei, pi, pre in ((0, 1, True), (-1, -2, False)):
        dx, dy = out[ei][0] - out[pi][0], out[ei][1] - out[pi][1]
        ln = math.hypot(dx, dy)
        if ln < 1e-4:
            continue
        dx, dy = dx / ln, dy / ln
        extra, s = [], pitch
        while s <= 6.0 and _inside(mask, bw, bh, out[ei][0] + s * dx, out[ei][1] + s * dy):
            extra.append((out[ei][0] + s * dx, out[ei][1] + s * dy))
            s += pitch
        if extra:
            out = list(reversed(extra)) + out if pre else out + extra
    return out


def _emit_curved(chain: list[tuple[float, float]], reg: Region, dist: array,
                 pitch: float, pull_comp: float, width: float) -> list[Stitch]:
    bw, bh, mask = reg.bw, reg.bh, reg.mask
    x0, y0 = float(reg.bbox[0]), float(reg.bbox[1])
    pts = _extend_tips(_resample_smooth(chain, pitch), mask, bw, bh, pitch)
    n, out = len(pts), []
    for i, (cx, cy) in enumerate(pts):
        a, b = pts[max(0, i - 2)], pts[min(n - 1, i + 2)]
        tx, ty = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(tx, ty)
        if ln < 1e-4:
            continue
        nx, ny = -ty / ln, tx / ln
        ix, iy = max(0, min(bw - 1, int(cx))), max(0, min(bh - 1, int(cy)))
        lim = max(2.0, (dist[iy * bw + ix] / 3.0) * 1.65 + 1.8)
        da = _cast_ray(mask, bw, bh, cx, cy, nx, ny, lim)
        db = _cast_ray(mask, bw, bh, cx, cy, -nx, -ny, lim)
        if da + db < 1.1:
            continue
        sa, sb = da + pull_comp, db + pull_comp
        sw = min(width, max(0.65, (sa + sb) * 0.72))
        out.append(Stitch(x0 + cx - sb * nx, y0 + cy - sb * ny,
                          x0 + cx + sa * nx, y0 + cy + sa * ny,
                          reg.color_id, KIND_SATIN, sw, reg.rid))
    return out


def generate_curved_satin(reg: Region, pitch: float, pull_comp: float,
                          width: float) -> list[Stitch]:
    """Generate auto-turning satin stitches perpendicular to thinned medial axis."""
    skel = _skeletonize(reg.mask, reg.bw, reg.bh)
    if len(skel) < 4:
        return generate_straight_satin(reg, pitch, pull_comp, width)
    dist, _ = chamfer_dist(reg.mask, reg.bw, reg.bh)
    chains = _trace_branches(skel, max(3, int(reg.max_dist * 0.55)))
    out = [s for ch in chains for s in _emit_curved(ch, reg, dist, pitch, pull_comp, width)]
    return out if len(out) >= 3 else generate_straight_satin(reg, pitch, pull_comp, width)
