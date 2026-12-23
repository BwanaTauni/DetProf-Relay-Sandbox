"""Region rasterization, connected components, distance transform, and stitch classification."""
from __future__ import annotations

import math
from array import array; from collections import deque
from dataclasses import dataclass, replace
from src.embroidery.svg_io import Point, RGB, SvgDocument

FIT_MARGIN = 0.125  # W11/W12: поле холста 10–15 %

_PRIMARY_ANG = math.radians(-52.0)
_TATAMI_ANGLES = tuple(math.radians(d) for d in (-52.0, -26.0, 0.0, 28.0, 56.0))
_ALT_ANGLES = tuple(a for a in _TATAMI_ANGLES if abs(a - _PRIMARY_ANG) > 0.2)
Outlines = tuple[tuple[tuple[Point, ...], ...], ...]
@dataclass(frozen=True)
class Region:
    """Single connected visible flat-color region with tight binary mask."""
    rid: int; shape_id: int; color_id: int; rgb: RGB
    bbox: tuple[int, int, int, int]; area: int; mask: bytearray
    max_dist: float; major_angle: float; minor_std: float
    mode: str; stitch_angle: float
    outline: tuple[tuple[Point, ...], ...] = ()
    is_background: bool = False
    @property
    def bw(self) -> int: return self.bbox[2] - self.bbox[0]
    @property
    def bh(self) -> int: return self.bbox[3] - self.bbox[1]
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
            buckets[ys].append((x0 + (ys + 0.5 - y0) * slope, slope, float(ye), winding))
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
                smap[row_off + x], cmap[row_off + x] = sid, cid
        return
    acc = start_x = 0
    for xval, _, _, w in active:
        prev = acc
        acc += w
        if prev == 0 and acc != 0:
            start_x = max(0, int(math.ceil(xval - 0.5)))
        elif prev != 0 and acc == 0:
            for x in range(start_x, min(gw, int(math.ceil(xval - 0.5)))):
                smap[row_off + x], cmap[row_off + x] = sid, cid
def _downsample_maps(src_s: array, src_c: array, sw: int, sh: int,
                     gw: int, gh: int) -> tuple[array, array]:
    smap, cmap = array("h", [-1] * (gw*gh)), array("b", [-1] * (gw*gh))
    for y in range(gh):
        ya, yb = y*sh//gh, max(y*sh//gh+1, (y+1)*sh//gh)
        for x in range(gw):
            xa, xb = x*sw//gw, max(x*sw//gw+1, (x+1)*sw//gw)
            counts = {}
            for yy in range(ya, min(sh, yb)):
                for xx in range(xa, min(sw, xb)):
                    i=yy*sw+xx; key=(src_s[i],src_c[i])
                    if key[0]>=0: counts[key]=counts.get(key,0)+1
            if counts:
                sid,cid=max(counts,key=counts.get); i=y*gw+x; smap[i],cmap[i]=sid,cid
    return smap,cmap
def _rescue_lost_shapes(doc: SvgDocument, smap: array, cmap: array, gw: int, gh: int) -> int:
    """W10: фигура без единого пикселя сетки рисуется по своему контуру, деталь не теряется."""
    fx, fy = gw / max(doc.width, 1e-9), gh / max(doc.height, 1e-9)
    present, rescued = set(smap), 0
    for shape in doc.shapes:
        if shape.is_background or shape.index in present:
            continue
        for ring in shape.polygons:
            n = len(ring)
            for i in range(n):
                (ax, ay), (bx, by) = ring[i], ring[(i + 1) % n]
                ax, ay, bx, by = ax * fx, ay * fy, bx * fx, by * fy
                steps = int(math.hypot(bx - ax, by - ay) * 2) + 1
                for k in range(steps + 1):
                    t = k / steps
                    px, py = int(ax + (bx - ax) * t), int(ay + (by - ay) * t)
                    if 0 <= px < gw and 0 <= py < gh and smap[py * gw + px] == -1:
                        smap[py * gw + px], cmap[py * gw + px] = shape.index, shape.color_id
                        rescued += 1
    return rescued


def rasterize_document(doc: SvgDocument, work_scale: float = 1.0
                       ) -> tuple[int, int, array, array]:
    """Supersample SVG fills at 1200px minimum, then retain dominant subpixel paint."""
    gw=max(16,int(math.ceil(doc.width*work_scale)))
    gh=max(16,int(math.ceil(doc.height*work_scale)))
    scale=max(work_scale,1200/max(1.0,min(doc.width,doc.height)))
    sw=max(16,int(math.ceil(doc.width*scale))); sh=max(16,int(math.ceil(doc.height*scale)))
    smap,cmap=array("h",[-1]*(sw*sh)),array("b",[-1]*(sw*sh))
    for shape in doc.shapes:
        polys=tuple(tuple((x*scale,y*scale) for x,y in r) for r in shape.polygons)
        buckets,active=_scanline_edges(polys,sw,sh),[]
        for y in range(sh):
            if buckets[y]: active.extend(buckets[y])
            _fill_row(smap,cmap,y*sw,sw,active,shape.fill_rule=="nonzero",
                      shape.index,shape.color_id)
            if active: active=[(x+s,s,ye,w) for x,s,ye,w in active if ye>y]
    if sw!=gw or sh!=gh: smap,cmap=_downsample_maps(smap,cmap,sw,sh,gw,gh)
    _rescue_lost_shapes(doc,smap,cmap,gw,gh)
    return gw,gh,smap,cmap
def _chamfer_pass(dist: array, bw: int, bh: int, rev: bool) -> int:
    ys, xs = (range(bh - 1, -1, -1), range(bw - 1, -1, -1)) if rev else (range(bh), range(bw))
    dx, dy, peak = (1, bw, 0) if rev else (-1, -bw, 0)
    for y in ys:
        row, has_y = y * bw, (y + 1 < bh if rev else y > 0)
        for x in xs:
            cur = dist[row + x]
            if not cur:
                continue
            if not rev and (x == 0 or y == 0 or x == bw - 1 or y == bh - 1):
                cur = 3
            hl, hr = (x + 1 < bw if rev else x > 0), (x > 0 if rev else x + 1 < bw)
            if hl and dist[row + x + dx] + 3 < cur:
                cur = dist[row + x + dx] + 3
            if has_y:
                nb = row + dy + x
                if dist[nb] + 3 < cur: cur = dist[nb] + 3
                if hl and dist[nb + dx] + 4 < cur: cur = dist[nb + dx] + 4
                if hr and dist[nb - dx] + 4 < cur: cur = dist[nb - dx] + 4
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
def _flood_component(smap: array, cmap: array, seen: bytearray, gw: int, gh: int,
                     sx: int, sy: int) -> tuple[int, list[tuple[int, int]]]:
    start=sy*gw+sx; sid,cid=smap[start],cmap[start];q,pts=deque([(sx,sy)]),[]
    seen[start]=1
    while q:
        x,y=q.popleft();pts.append((x,y))
        for nx,ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
            idx=ny*gw+nx
            if (0<=nx<gw and 0<=ny<gh and not seen[idx] and
                    smap[idx]==sid and cmap[idx]==cid):
                seen[idx]=1;q.append((nx,ny))
    return sid,pts
def _multi_span(mask: bytearray, outer: int, inner: int, s_out: int, s_in: int) -> int:
    count = 0
    for i in range(outer):
        base, spans, prev = i * s_out, 0, 0
        for j in range(inner):
            v = mask[base + j * s_in]
            if v and not prev:
                spans += 1
            prev = v
        count += spans >= 2
    return count
def _is_concave_c(mask: bytearray, bw: int, bh: int) -> bool:
    """Detect concave C/U-shaped blobs with multi-span cuts along both axes."""
    return (_multi_span(mask, bh, bw, bw, 1) >= bh * 0.20
            and _multi_span(mask, bw, bh, 1, bw) >= bw * 0.15)
def _pick_tatami_angle(cid: int, area: int, major: float,
                       primary_cid: int, max_area: dict[int, int]) -> float:
    if cid == primary_cid and area >= max_area[cid] * 0.25:
        return _PRIMARY_ANG
    if cid != primary_cid and area == max_area[cid]:
        return 0.0
    cands = _ALT_ANGLES if cid == primary_cid else _TATAMI_ANGLES
    return min(cands, key=lambda a: abs(math.sin(a - major)))
def _classify(mask: bytearray, area: int, bw: int, bh: int, max_d: float,
              minor_std: float, satin_max_hw: float) -> str:
    if max_d > satin_max_hw or area > 4200:
        return "tatami"
    fill = area / max(1, bw * bh)
    if area > 600 and max_d > 9.5 and fill < 0.72 and _is_concave_c(mask, bw, bh):
        return "tatami"
    if max(bw, bh) <= 24 or area <= 180:
        return "satin_straight"
    if minor_std > max_d * 0.68 and max(bw, bh) > 32:
        return "satin_curved"
    if fill < 0.48 and max(bw, bh) > 40 and max_d <= satin_max_hw * 0.85:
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
def _match_outline(rings: tuple[tuple[Point, ...], ...],
                   bbox: tuple[int, int, int, int]) -> tuple[tuple[Point, ...], ...]:
    x0,y0,x1,y1=bbox;selected=[];seen=set()
    for ring in rings:
        clean=tuple(dict.fromkeys(ring)); key=frozenset(clean)
        if len(clean)<3 or key in seen: continue
        xs,ys=[p[0] for p in clean],[p[1] for p in clean]
        contained=min(xs)>=x0-1 and max(xs)<=x1+1 and min(ys)>=y0-1 and max(ys)<=y1+1
        if contained: selected.append(clean);seen.add(key)
    return tuple(selected)
def extract_regions_from_maps(gw: int, gh: int, smap: array, cmap: array,
                              palette: tuple[RGB, ...], satin_max_hw: float = 13.5,
                              min_area: int = 4, shape_outlines: Outlines = (),
                              background_ids: tuple[int, ...] = ()
                              ) -> list[Region]:
    """Extract and classify 4-connected regions from pre-built shape and color maps."""
    seen, raw, max_area = bytearray(gw * gh), [], {}
    for y in range(gh):
        row = y * gw
        for x in range(gw):
            if seen[row + x] or smap[row + x] < 0 or cmap[row + x] < 0:
                continue
            sid, pts = _flood_component(smap, cmap, seen, gw, gh, x, y)
            if len(pts) < max(4,min_area): continue
            cid, (bbox, mask) = int(cmap[row + x]), _build_mask(pts)
            _, max_d = chamfer_dist(mask, bbox[2] - bbox[0], bbox[3] - bbox[1])
            major, mstd = _pca_stats(pts)
            rings = shape_outlines[sid] if sid < len(shape_outlines) else ()
            outline = _match_outline(rings, bbox)
            raw.append((sid, cid, bbox, mask, len(pts), max_d, major, mstd, outline))
            max_area[cid] = max(max_area.get(cid, 0), len(pts))
    if not raw:
        return []
    primary = max(max_area, key=lambda c: (sum(palette[c]) > 90, max_area[c]))
    return [Region(rid, sid, cid, palette[cid], bb, area, mask, md, maj, ms, mode,
                   maj + math.pi * 0.5 if mode[0] == "s"
                   else _pick_tatami_angle(cid, area, maj, primary, max_area),
                   outline, sid in background_ids)
            for rid, (sid, cid, bb, mask, area, md, maj, ms, outline) in enumerate(raw)
            for mode in (_classify(mask, area, bb[2] - bb[0], bb[3] - bb[1],
                                   md, ms, satin_max_hw),)]
def point_in_region(region: Region, x: float, y: float) -> bool:
    edges=((a,b) for ring in region.outline for a,b in zip(ring,ring[1:]+ring[:1]))
    return sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]
               for a,b in edges)%2==1
def fit_document(doc: SvgDocument, margin: float = FIT_MARGIN) -> SvgDocument:
    """W11: центрирование и Fit-to-Canvas по истинному векторному bbox (фон не трогаем)."""
    from src.embroidery.plan_helpers import fit_transform
    pts = [p for s in doc.shapes if not s.is_background for r in s.polygons for p in r]
    if not pts:
        return doc
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    k, dx, dy = fit_transform(min(xs), min(ys), max(xs), max(ys), doc.width, doc.height, margin)
    def move(ring):
        return tuple((x * k + dx, y * k + dy) for x, y in ring)
    shapes = tuple(s if s.is_background else replace(s, polygons=tuple(move(r) for r in s.polygons))
                   for s in doc.shapes)
    return replace(doc, shapes=shapes)


def extract_regions(doc: SvgDocument, work_scale: float = 1.0,
                    satin_max_hw: float = 13.5, min_area: int = 4
                    ) -> tuple[int, int, array, list[Region]]:
    """Split flattened SVG into classified connected regions ready for stitching."""
    doc = fit_document(doc)
    gw, gh, smap, cmap = rasterize_document(doc, work_scale)
    outlines = tuple(s.polygons for s in doc.shapes)
    backgrounds = tuple(s.index for s in doc.shapes if s.is_background)
    regions = extract_regions_from_maps(gw, gh, smap, cmap, doc.palette,
                                        satin_max_hw, min_area, outlines, backgrounds)
    return gw, gh, cmap, regions
