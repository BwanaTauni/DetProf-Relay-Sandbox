"""Deterministic nearest-endpoint routing and safe concealed travel checks."""
from __future__ import annotations
import math
from src.embroidery.planner import StitchPlan
from src.embroidery.satin import KIND_SATIN, Stitch

BG_JUMP_PX = 2.2 / 0.145  # W39: переход длиннее 2.2 мм (при 0.145 мм/px) — кандидат на TRIM
BG_SAMPLE_PX = 0.75       # W39: шаг проверки отрезка перехода, px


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
    samples = max(2, math.ceil(distance * 2))
    for index in range(samples + 1):
        t = index / samples
        x, y = start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t
        if not (_inside(a, x, y) or _inside(b, x, y)):
            return False
    return True


def _covered(regions, x: float, y: float) -> bool:
    """True, if the point lies inside at least one non-background component."""
    return any(not r.is_background and _inside(r, x, y) for r in regions)


def crosses_background(regions, start: tuple[float, float], end: tuple[float, float]) -> bool:
    """W39: переход выходит за маски областей (над фоном или между разрозненными частями)."""
    distance = math.hypot(end[0] - start[0], end[1] - start[1])
    samples = max(2, math.ceil(distance / BG_SAMPLE_PX))
    for index in range(1, samples):
        t = index / samples
        x = start[0] + (end[0] - start[0]) * t
        y = start[1] + (end[1] - start[1]) * t
        if not _covered(regions, x, y):
            return True
    return False


def split_background_jumps(plan: StitchPlan, items: list[Stitch]) -> list[Stitch]:
    """W39: после перехода над фоном следующий блок получает отдельный id, и энкодер ставит TRIM."""
    regions = plan.regions
    out: list[Stitch] = []
    previous: Stitch | None = None
    emitted = 0
    virtual = -1
    for stitch in items:
        same_block = previous is not None and previous.region_id == stitch.region_id
        if not same_block:
            emitted = stitch.region_id
        elif (previous.color_id == stitch.color_id
              and math.hypot(stitch.x0 - previous.x1, stitch.y0 - previous.y1) > BG_JUMP_PX
              and crosses_background(regions, (previous.x1, previous.y1), (stitch.x0, stitch.y0))):
            emitted = virtual
            virtual -= 1
        out.append(stitch._replace(region_id=emitted))
        previous = stitch
    return out


def order_for_dst(plan: StitchPlan, minimize_stops: bool,
                  stitches: tuple[Stitch, ...]) -> list[Stitch]:
    """Keep tatami before satin and route each color group by nearest endpoint."""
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
    return split_background_jumps(plan, ordered)
