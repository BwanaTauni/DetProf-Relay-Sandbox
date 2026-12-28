"""Deterministic nearest-endpoint routing and safe concealed travel checks."""
from __future__ import annotations
import math
from itertools import groupby
import numpy as np
from src.embroidery.planner import StitchPlan
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale
from src.embroidery.satin import KIND_SATIN, Stitch

BG_JUMP_MM = 2.2          # W39/W2B: переход длиннее 2.2 мм — кандидат на TRIM (физический порог)
BG_SAMPLE_PX = 0.75       # W39: шаг проверки отрезка перехода, px (клеточный шаг выборки)


def _cell_index(cell: int, origin: int, frac: float, size: int) -> int:
    """Индекс клетки точки в регионе: прежнее отсечение отрицательных смещений к нулю.

    `cell` — целая часть координаты, `frac` — дробная часть (0 у целой точки).
    Смещение -1 читает первую колонку/строку региона, но только если точка не
    стоит ровно на границе клетки: при frac == 0 смещение -1 остаётся вне."""
    d = cell - origin
    if d < 0:
        if d != -1 or frac <= 0.0:
            return -1
        d = 0
    return d if d < size else -1


class Coverage:
    """W50: карта покрытия «точка над рисунком» — один раз на план, а не обход регионов.

    Сетка хранит объединение масок нефоновых регионов; прежняя проверка читала
    каждую маску отдельно (миллионы обращений на экспорт). Правило прежней
    проверки (точка слева от региона читает его первую колонку) сохранено полями
    by_col/by_row, поэтому ответ совпадает с прежним до последнего бита.
    """

    __slots__ = ("width", "height", "grid", "by_col", "by_row", "regions")

    def __init__(self, regions, width: int | None = None, height: int | None = None):
        self.regions = list(regions)
        if width is None:
            width = max((r.bbox[2] for r in self.regions), default=0)
        if height is None:
            height = max((r.bbox[3] for r in self.regions), default=0)
        self.width = max(0, int(width))
        self.height = max(0, int(height))
        grid = np.zeros((max(1, self.height), max(1, self.width)), dtype=np.uint8)
        by_col: dict[int, list] = {}
        by_row: dict[int, list] = {}
        for region in self.regions:
            if region.is_background or region.bw <= 0 or region.bh <= 0:
                continue
            x0, y0, x1, y1 = region.bbox
            mask = np.frombuffer(bytes(region.mask), dtype=np.uint8).reshape(region.bh, region.bw)
            grid[y0:y1, x0:x1] |= mask
            by_col.setdefault(x0, []).append(region)
            by_row.setdefault(y0, []).append(region)
        self.grid = grid.tobytes()
        self.by_col = by_col
        self.by_row = by_row

    def covers(self, x: float, y: float) -> bool:
        """True, если точка лежит над рисунком (как прежняя проверка по регионам)."""
        gx, gy = int(x), int(y)
        if not (0 <= gx < self.width and 0 <= gy < self.height):
            return any(not r.is_background and _inside(r, x, y) for r in self.regions)
        if self.grid[gy * self.width + gx]:
            return True
        fx, fy = x - gx, y - gy
        if fx > 0.0:
            for region in self.by_col.get(gx + 1, ()):
                iy = _cell_index(gy, region.bbox[1], fy, region.bh)
                if iy >= 0 and region.mask[iy * region.bw]:
                    return True
        if fy > 0.0:
            for region in self.by_row.get(gy + 1, ()):
                ix = _cell_index(gx, region.bbox[0], fx, region.bw)
                if ix >= 0 and region.mask[ix]:
                    return True
        return False


def _reverse(block: list[Stitch]) -> list[Stitch]:
    """Reverse a sewn block without changing stitch identity or width."""
    return [s._replace(x0=s.x1, y0=s.y1, x1=s.x0, y1=s.y0)
            for s in reversed(block)]


def _closest_blocks(blocks: dict[int, list[Stitch]]) -> list[Stitch]:
    """Greedily connect the closest region endpoint, reversing blocks when useful."""
    remaining = sorted(blocks.items())
    result: list[Stitch] = []
    current: tuple[float, float] | None = None
    while remaining:
        if current is None:
            _, block = remaining.pop(0)
            chosen = block
        else:
            candidates = []
            for index, (rid, block) in enumerate(remaining):
                for reverse, point in ((False, (block[0].x0, block[0].y0)),
                                       (True, (block[-1].x1, block[-1].y1))):
                    dist = math.hypot(point[0] - current[0], point[1] - current[1])
                    candidates.append((dist, rid, reverse, index))
            _, _, reverse, index = min(candidates)
            _, block = remaining.pop(index)
            chosen = _reverse(block) if reverse else block
        result.extend(chosen)
        current = chosen[-1].x1, chosen[-1].y1
    return result


def split_dst_delta(dx: int, dy: int, limit: int = 121) -> list[tuple[int, int]]:
    """Split any machine displacement into legal, proportionate DST units."""
    count=max(1,math.ceil(max(abs(dx),abs(dy))/limit)); result=[]; px=py=0
    for index in range(1,count+1):
        nx,ny=round(dx*index/count),round(dy*index/count)
        result.append((nx-px,ny-py)); px,py=nx,ny
    return result


def _inside(region, x: float, y: float) -> bool:
    """Test a world-coordinate point against a component mask."""
    x0, y0, _, _ = region.bbox
    ix, iy = int(x - x0), int(y - y0)
    return 0 <= ix < region.bw and 0 <= iy < region.bh and region.mask[iy * region.bw + ix]


def _strict_inside(region, x: float, y: float) -> bool:
    """Containment for sewing, without the legacy negative-fraction extension."""
    x0, y0, _, _ = region.bbox
    ix, iy = math.floor(x - x0), math.floor(y - y0)
    return 0 <= ix < region.bw and 0 <= iy < region.bh and region.mask[iy * region.bw + ix]


def _grid_crossings(start: float, end: float) -> list[float]:
    """Interior parameter values at which a path crosses a cell boundary."""
    if start == end:
        return []
    low, high = sorted((start, end))
    return [(line - start) / (end - start)
            for line in range(math.floor(low) + 1, math.ceil(high))]


def can_hidden_travel(plan: StitchPlan, rid_a: int | None, rid_b: int,
                      start: tuple[float, float], end: tuple[float, float],
                      max_distance: float) -> bool:
    """Allow a short concealed same-color sew only within the two masks."""
    regions = {r.rid: r for r in plan.regions}
    a, b = regions.get(rid_a), regions.get(rid_b)
    if a is None or b is None or a.color_id != b.color_id:
        return False
    distance = math.hypot(end[0] - start[0], end[1] - start[1])
    if distance > max_distance:
        return False
    # Check every traversed cell, not a periodic sample that can skip a narrow corner gap.
    if not all(_strict_inside(a, *point) or _strict_inside(b, *point) for point in (start, end)):
        return False
    cuts = sorted([0.0, 1.0] + _grid_crossings(start[0], end[0])
                  + _grid_crossings(start[1], end[1]))
    for left, right in zip(cuts, cuts[1:]):
        if left == right:
            continue
        t = (left + right) * 0.5
        x, y = start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t
        if not (_strict_inside(a, x, y) or _strict_inside(b, x, y)):
            return False
    return True


def _covered(regions, x: float, y: float) -> bool:
    """True, if the point lies inside at least one non-background component."""
    return any(not r.is_background and _inside(r, x, y) for r in regions)


def crosses_background(regions, start: tuple[float, float], end: tuple[float, float],
                      coverage: Coverage | None = None) -> bool:
    """W39: переход выходит за маски областей (над фоном или между разрозненными частями)."""
    distance = math.hypot(end[0] - start[0], end[1] - start[1])
    samples = max(2, math.ceil(distance / BG_SAMPLE_PX))
    cover = coverage if coverage is not None else Coverage(regions)
    for index in range(1, samples):
        t = index / samples
        x = start[0] + (end[0] - start[0]) * t
        y = start[1] + (end[1] - start[1]) * t
        if not cover.covers(x, y):
            return True
    return False


def split_background_jumps(plan: StitchPlan, items: list[Stitch],
                           scale: PhysicalScale, *,
                           region_origins: dict[int, int] | None = None) -> list[Stitch]:
    """W39: после перехода над фоном следующий блок получает отдельный id, и энкодер ставит TRIM.

    The 2.2 mm threshold converts through the plan ``scale`` (W2B).
    Optional region_origins records virtual block IDs for mask lookup only."""
    regions = plan.regions
    cover = Coverage(regions, plan.width, plan.height)
    out: list[Stitch] = []
    previous: Stitch | None = None
    emitted = 0
    virtual = -1
    for stitch in items:
        same_block = previous is not None and previous.region_id == stitch.region_id
        if not same_block:
            emitted = stitch.region_id
        elif (previous.color_id == stitch.color_id
              and math.hypot(stitch.x0 - previous.x1, stitch.y0 - previous.y1) > scale.cells(BG_JUMP_MM)
              and crosses_background(regions, (previous.x1, previous.y1), (stitch.x0, stitch.y0),
                                    cover)):
            emitted = virtual
            if region_origins is not None:
                region_origins[virtual] = stitch.region_id
            virtual -= 1
        out.append(stitch._replace(region_id=emitted))
        previous = stitch
    return out


def _is_solid_rectangle(region) -> bool:
    """Rectangular occupied mask, allowing empty padding but not holes."""
    if region.mode != "satin_straight" or region.is_background or not region.bw or not region.bh:
        return False
    grid = np.frombuffer(bytes(region.mask), dtype=np.uint8).reshape(region.bh, region.bw)
    rows = np.flatnonzero(grid.any(axis=1))
    cols = np.flatnonzero(grid.any(axis=0))
    return bool(len(rows) and len(cols) and np.count_nonzero(grid) ==
                (rows[-1] - rows[0] + 1) * (cols[-1] - cols[0] + 1))


def _bar_axis(stitch: Stitch) -> int | None:
    """Return transverse coordinate axis for an ordinary axis-aligned satin bar."""
    if stitch.kind != KIND_SATIN:
        return None
    dx, dy = stitch.x1 - stitch.x0, stitch.y1 - stitch.y0
    if abs(dx) < 1e-6 and abs(dy) > 1e-6:
        return 0
    if abs(dy) < 1e-6 and abs(dx) > 1e-6:
        return 1
    return None


def _alternate_bars(bars: list[Stitch], scale: PhysicalScale, axis: int) -> list[Stitch]:
    """Orient consecutive whole rectangular bars; never break split bars or fans."""
    positions = [(s.x0 + s.x1) / 2 if axis == 0 else (s.y0 + s.y1) / 2 for s in bars]
    steps = [b - a for a, b in zip(positions, positions[1:])]
    if not (all(d > 1e-6 for d in steps) or all(d < -1e-6 for d in steps)):
        return bars  # repeated scan line (machine splitting) or unordered detail
    out = list(bars)
    for i in range(1, len(bars)):
        a, b = out[i - 1], out[i]
        far = math.hypot(a.x1 - b.x0, a.y1 - b.y0)
        near = math.hypot(a.x1 - b.x1, a.y1 - b.y1)
        if far > scale.cells(BG_JUMP_MM) and near <= scale.cells(1.5):
            out[i] = b._replace(x0=b.x1, y0=b.y1, x1=b.x0, y1=b.y0)
    return out


def _route_rectangular_satin(plan: StitchPlan, items: list[Stitch],
                             scale: PhysicalScale) -> list[Stitch]:
    """Shorten wrong-side jumps in simple columns without changing A or block order."""
    rects = {r.rid for r in plan.regions if _is_solid_rectangle(r)}
    out: list[Stitch] = []
    for (rid, _), group in groupby(items, key=lambda s: (s.region_id, s.color_id)):
        if rid not in rects:
            out.extend(group)
            continue
        for axis, run in groupby(group, key=_bar_axis):
            bars = list(run)
            out.extend(bars if axis is None else _alternate_bars(bars, scale, axis))
    return out


def order_for_dst(plan: StitchPlan, minimize_stops: bool,
                  stitches: tuple[Stitch, ...],
                  scale: PhysicalScale | None = None, *,
                  region_origins: dict[int, int] | None = None) -> list[Stitch]:
    """Keep tatami before satin and route each color group by nearest endpoint.

    ``scale`` defaults to the plan's own scale (legacy assumed for scale-less plans).
    The optional map preserves source-mask identity without changing routed block IDs."""
    if scale is None:
        scale = (plan.scale if isinstance(getattr(plan, "scale", None), PhysicalScale)
                 else PhysicalScale(LEGACY_MM_PER_PX))
    if not minimize_stops:
        return list(stitches)
    satin_regions = {r.rid: r.mode.startswith("satin") for r in plan.regions}
    groups: dict[tuple[bool, int], dict[int, list[Stitch]]] = {}
    for stitch in stitches:
        satin = satin_regions.get(stitch.region_id, False) or stitch.kind == KIND_SATIN
        key = satin, stitch.color_id
        groups.setdefault(key, {}).setdefault(stitch.region_id, []).append(stitch)
    ordered = [stitch for key in sorted(groups)
               for stitch in _closest_blocks(groups[key])]
    return split_background_jumps(plan, _route_rectangular_satin(plan, ordered, scale), scale,
                                  region_origins=region_origins)


def _notch_pin(shell, origin):
    """Rotate the standard lock (5, 5, sqrt(20) grid units) toward the fabric."""
    from shapely.geometry import LineString, Point
    x, y = origin
    limit = shell.distance(Point(origin))
    choices = []
    for u, v in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        for k in (1, -1):
            a = (4*u-3*k*v, 4*v+3*k*u)
            z = (4*u+2*k*v, 4*v-2*k*u)
            p, q = (x+a[0], y+a[1]), (x+z[0], y+z[1])
            if not shell.contains_properly(LineString([p, q])):
                continue
            path = LineString([origin, p, q, origin])
            if shell.buffer(limit+1e-7).covers(path):
                steps = (a, (z[0]-a[0], z[1]-a[1]), (-z[0], -z[1]))
                choices.append((path.difference(shell).length, steps))
    return min(choices, default=None)


def notch_guard(plan, scale):
    """Same-row gap in an open notch. Keep tangencies, seams and uncertain cases unchanged."""
    from shapely.geometry import LineString, Point, Polygon
    from src.embroidery.satin import KIND_TATAMI
    regions = {r.rid: r for r in plan.regions if not r.is_background}
    shells = {}

    def geometry(r):
        if r.rid not in shells:
            def grid(ring):
                return [((x-plan.width/2)*scale, (plan.height/2-y)*scale) for x, y in ring]
            if len(r.outline) != 1 or any(len(h) < 3 for h in (*r.outline, *r.hole_outlines)):
                return None
            poly = Polygon(grid(r.outline[0]), [grid(h) for h in r.hole_outlines])
            shells[r.rid] = poly if poly.is_valid else None
        return shells[r.rid]

    def guard(rid, prev, st, a, b):
        if prev.kind != KIND_TATAMI or st.kind != KIND_TATAMI or prev.color_id != st.color_id:
            return None
        r = regions.get(rid)
        if not r or r.mode != "tatami" or r.is_stroke or r.holes or r.hole_outlines:
            return None
        dx, dy = st.x0-prev.x1, st.y0-prev.y1
        for s in (prev, st):
            u, v = s.x1-s.x0, s.y1-s.y0
            if dx*u+dy*v <= 0 or abs(dx*v-dy*u) > 1e-8:
                return None
        shell = geometry(r)
        line = LineString([a, b])
        if shell is None or not shell.disjoint(line):
            return None
        depth = max(shell.distance(Point(p)) for p in (a, b))
        if shell.buffer(depth+math.sqrt(.5)).covers(line):
            return None
        for other in regions.values():
            if other is not r:
                layer = geometry(other)
                if layer is None or layer.intersects(line):
                    return None
        left, right = _notch_pin(shell, a), _notch_pin(shell, b)
        if left and right and left[0]+right[0] < line.length:
            return {a: left[1], b: right[1]}
        return None
    return guard
