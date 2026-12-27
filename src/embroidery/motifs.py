"""Programmable motif fills, triple-bean outlines, and small satin dots."""
from __future__ import annotations

import math
import numpy as np
from src.embroidery.regions import PhysicalScale, Region
from src.embroidery.satin import KIND_SATIN, KIND_TATAMI, Stitch

MOTIFS = ("diamonds", "basketweave", "wave", "circles", "cross")


def motif_quality_scale(width_mm: float, height_mm: float,
                        quality: str = "high") -> float:
    """Cap fast motif plans at 240 px on the long side, increasing stitch spacing."""
    if quality not in ("fast", "high"):
        raise ValueError("quality must be 'fast' or 'high'")
    if not math.isfinite(width_mm + height_mm) or min(width_mm, height_mm) <= 0:
        raise ValueError("design dimensions must be positive and finite")
    return min(1.0, 24.0 / max(width_mm, height_mm)) if quality == "fast" else 1.0


def _inside(reg: Region, x: float, y: float) -> bool:
    ix, iy = int(x), int(y)
    return 0 <= ix < reg.bw and 0 <= iy < reg.bh and reg.mask[iy * reg.bw + ix] != 0


def _clip_stroke(reg: Region, a: tuple[float, float], b: tuple[float, float],
                 out: list[Stitch], width: float, kind: int) -> None:
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = max(1, min(240, int(math.ceil(math.hypot(dx, dy) * 2.0))))
    prev = None
    for i in range(n + 1):
        t = i / n
        p = (a[0] + dx * t, a[1] + dy * t)
        if _inside(reg, *p):
            if prev is not None and p != prev:
                x0, y0 = reg.bbox[0], reg.bbox[1]
                out.append(Stitch(x0 + prev[0], y0 + prev[1], x0 + p[0], y0 + p[1],
                                  reg.color_id, kind, width, reg.rid))
            prev = p
        else:
            prev = None


def _shape_path(name: str, cx: float, cy: float, cell: float) -> list[list[tuple[float, float]]]:
    """Trace one expanded motif tile so adjacent thread paths interlace."""
    r = cell * 0.52
    if name == "diamonds":
        return [[(cx, cy-r), (cx+r, cy), (cx, cy+r), (cx-r, cy), (cx, cy-r)]]
    if name == "cross":
        return [[(cx-r, cy-r), (cx+r, cy+r)], [(cx-r, cy+r), (cx+r, cy-r)]]
    if name == "circles":
        return [[(cx + r * math.cos(i * math.tau / 16),
                  cy + r * math.sin(i * math.tau / 16)) for i in range(17)]]
    if name == "basketweave":
        paths = [[(cx-r, cy), (cx+r, cy)]]
        if int(cx / cell + cy / cell) % 2 == 0:
            paths.append([(cx, cy-r), (cx, cy+r)])
        return paths
    return []


def _grid_fill(reg: Region, name: str, cell: float, width: float,
               out: list[Stitch]) -> None:
    """Lay overlapping tiles; every pass contributes to the raised fill itself."""
    step = cell * 0.64
    y = cell * 0.5
    while y < reg.bh + cell * 0.5:
        x = cell * 0.5
        while x < reg.bw + cell * 0.5:
            for path in _shape_path(name, x, y, cell):
                for a, b in zip(path, path[1:]):
                    _clip_stroke(reg, a, b, out, width, KIND_TATAMI)
            x += step
        y += step


def _wave_fill(reg: Region, cell: float, width: float, out: list[Stitch]) -> None:
    y = cell * 0.5
    while y < reg.bh:
        pts = []
        for i in range(max(2, int(reg.bw / 1.5)) + 1):
            x = min(reg.bw, i * 1.5)
            pts.append((x, y + cell * 0.34 * math.sin(x * math.tau / cell)))
        for a, b in zip(pts, pts[1:]):
            _clip_stroke(reg, a, b, out, width, KIND_TATAMI)
        y += cell * 0.52


def generate_motif_stitches(reg: Region, motif: str, pitch: float = 8.0,
                            width: float = 1.0, *,
                            scale: PhysicalScale) -> list[Stitch]:
    """Build only the overlapping raised motif path; tatami is underlay only."""
    if motif not in MOTIFS:
        raise ValueError(f"unknown motif {motif!r}; choose one of {MOTIFS}")
    relief: list[Stitch] = []
    cell, relief_width = max(6.0, pitch), width * 3.5
    if motif == "wave":
        _wave_fill(reg, cell, relief_width, relief)
    else:
        _grid_fill(reg, motif, cell, relief_width, relief)
    # W31: на микро-областях (<12 мм²) edge run разрушает штриховку — подавлен
    if motif in MOTIFS and reg.area * scale.mm_per_px ** 2 >= 12.0:  # W18/W19: edge run без дыр у границы
        for ring in _trace_rings(reg):
            pts = ring[::2] + ring[:1]
            for a, b in zip(pts, pts[1:]):
                if a != b:
                    relief.append(Stitch(a[0], a[1], b[0], b[1], reg.color_id, KIND_TATAMI,
                                         relief_width, reg.rid))
    return relief


def _boundary_edges(reg: Region) -> dict[tuple[int, int], list[tuple[int, int]]]:
    """W51: граница маски региона — расчёт на numpy вместо обхода всех клеток.

    Порядок рёбер прежний: клетки по строкам, внутри клетки верх, право, низ,
    лево. Благодаря этому обход колец и строчки выходят те же самые."""
    bw, bh = reg.bw, reg.bh
    if bw <= 0 or bh <= 0:
        return {}
    m = np.frombuffer(reg.mask, dtype=np.uint8).reshape(bh, bw) != 0
    up = np.zeros_like(m)
    up[1:] = m[:-1]
    down = np.zeros_like(m)
    down[:-1] = m[1:]
    left = np.zeros_like(m)
    left[:, 1:] = m[:, :-1]
    right = np.zeros_like(m)
    right[:, :-1] = m[:, 1:]
    ids = np.arange(bh * bw, dtype=np.int64).reshape(bh, bw)
    chunks = []
    for order, kind in enumerate((m & ~up, m & ~right, m & ~down, m & ~left)):
        ys, xs = np.nonzero(kind)
        if len(ys):
            chunks.append(ids[ys, xs] * 4 + order)
    edges: dict[tuple[int, int], list[tuple[int, int]]] = {}
    if not chunks:
        return edges
    keys = np.concatenate(chunks)
    keys.sort()
    for key in keys.tolist():
        idx, order = divmod(key, 4)
        y, x = divmod(idx, bw)
        if order == 0:
            a, b = (x, y), (x + 1, y)
        elif order == 1:
            a, b = (x + 1, y), (x + 1, y + 1)
        elif order == 2:
            a, b = (x + 1, y + 1), (x, y + 1)
        else:
            a, b = (x, y + 1), (x, y)
        edges.setdefault(a, []).append(b)
    return edges


def _trace_rings(reg: Region) -> list[list[tuple[float, float]]]:
    edges, rings = _boundary_edges(reg), []
    while edges:
        start = next(iter(edges)); cur = start; ring = [start]
        for _ in range(reg.area * 8 + 8):
            choices = edges.get(cur)
            if not choices: break
            nxt = choices.pop()
            if not choices: del edges[cur]
            cur = nxt
            if cur == start: break
            ring.append(cur)
        if len(ring) >= 4:
            ox, oy = reg.bbox[0], reg.bbox[1]
            rings.append([(x + ox, y + oy) for x, y in ring])
    return rings


def generate_bean_outline(reg: Region, pitch: float = 3.0,
                          width: float = 0.8) -> list[Stitch]:
    """Sew each pixel-mask boundary as a triple-bean running outline."""
    out: list[Stitch] = []
    for ring in _trace_rings(reg):
        dense = []
        for a, b in zip(ring, ring[1:] + ring[:1]):
            n = max(1, int(math.ceil(math.dist(a, b) / max(0.5, pitch))))
            dense.extend((a[0] + (b[0]-a[0])*i/n, a[1] + (b[1]-a[1])*i/n)
                         for i in range(n))
        for a, b in zip(dense, dense[1:] + dense[:1]):
            for p, q in ((a,b),(b,a),(a,b)):
                out.append(Stitch(*p, *q, reg.color_id, KIND_SATIN, width, reg.rid))
    return out


def generate_satin_dot(reg: Region, width: float = 1.2,
                       rays: int = 12) -> list[Stitch]:
    """Create a small radial satin eyelet or knot inside a compact region."""
    pts = [(i % reg.bw, i // reg.bw) for i, v in enumerate(reg.mask) if v]
    if not pts:
        return []
    cx = sum(p[0] for p in pts) / len(pts) + 0.5
    cy = sum(p[1] for p in pts) / len(pts) + 0.5
    out = []
    for i in range(max(4, rays)):
        ang = math.pi * i / max(4, rays)
        dx, dy, a, b = math.cos(ang), math.sin(ang), 0.0, 0.0
        while a < max(reg.bw, reg.bh):
            if not _inside(reg, cx + a*dx, cy + a*dy): break
            a += 0.5
        while b < max(reg.bw, reg.bh):
            if not _inside(reg, cx - b*dx, cy - b*dy): break
            b += 0.5
        if a + b >= 1.0:
            ox, oy = reg.bbox[0], reg.bbox[1]
            gap = min(1.0, width * 0.55)
            if b > gap:
                out.append(Stitch(ox+cx-b*dx, oy+cy-b*dy, ox+cx-gap*dx,
                                  oy+cy-gap*dy, reg.color_id, KIND_SATIN, width, reg.rid))
            if a > gap:
                out.append(Stitch(ox+cx+gap*dx, oy+cy+gap*dy, ox+cx+a*dx,
                                  oy+cy+a*dy, reg.color_id, KIND_SATIN, width, reg.rid))
    radius = min(1.0, width * 0.6)
    for i in range(8):
        a, b = math.tau * i / 8, math.tau * (i + 1) / 8
        p = (cx + radius * math.cos(a), cy + radius * math.sin(a))
        q = (cx + radius * math.cos(b), cy + radius * math.sin(b))
        if _inside(reg, *p) and _inside(reg, *q):
            out.append(Stitch(reg.bbox[0]+p[0], reg.bbox[1]+p[1],
                              reg.bbox[0]+q[0], reg.bbox[1]+q[1],
                              reg.color_id, KIND_SATIN, width, reg.rid))
    return out
